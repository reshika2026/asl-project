"""QPainter projection of a layered grey mannequin onto a transparent QImage."""
from functools import partial

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtSvg import QSvgRenderer

from . import appearance as skin
from .rig import ORIGIN, RADII, body_basis, hand_basis, hand_joints, pose_joints

PALM = [(-16, -11), (15, -11), (21, 7), (31, 28), (39, 49), (39, 64),
        (29, 70), (13, 79), (-6, 84), (-25, 77), (-35, 64), (-40, 47),
        (-43, 29), (-36, 15), (-26, 5)]


def point(p):
    return QPointF(float(p[0]), float(p[1]))


def silhouette(points):
    """Round a projected convex hull. The volume still reads when edge-on."""
    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def half(ordered):
        hull = []
        for p in ordered:
            while len(hull) > 1 and cross(hull[-2], hull[-1], p) <= 0:
                hull.pop()
            hull.append(p)
        return hull[:-1]

    values = sorted(set(tuple(p[:2]) for p in points))
    hull = np.array(half(values) + half(reversed(values)))
    path = QPainterPath()
    for index, corner in enumerate(hull):
        start = .71 * corner + .29 * hull[index - 1]
        end = .71 * corner + .29 * hull[(index + 1) % len(hull)]
        if index == 0:
            path.moveTo(point(start))
        else:
            path.lineTo(point(start))
        path.quadTo(point(corner), point(end))
    path.closeSubpath()
    return path


def tube(a, b, r1, r2):
    angles = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    ring = np.column_stack((np.cos(angles), np.sin(angles)))
    return silhouette(np.vstack((a[:2] + r1 * ring, b[:2] + r2 * ring)))


def material(painter, path, *, palm=False, edge=1.1):
    box = path.boundingRect()
    gradient = QLinearGradient(box.topLeft(), QPointF(box.right(), box.top() + box.height() * .4))
    gradient.setColorAt(0, QColor("#92999e"))
    gradient.setColorAt(.29, QColor("#c9ced0"))
    gradient.setColorAt(.59, skin.MID if not palm else QColor("#bdc1c4"))
    gradient.setColorAt(1, skin.DARK)
    painter.setPen(QPen(skin.EDGE, edge))
    painter.setBrush(gradient)
    painter.drawPath(path)


def curve(painter, points, color, width):
    painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath(point(points[0]))
    if len(points) == 3:
        path.quadTo(point(points[1]), point(points[2]))
    else:
        path.lineTo(point(points[1]))
    painter.drawPath(path)


class Renderer:
    def __init__(self):
        self.torso = QSvgRenderer(skin.TORSO.encode())
        self.head = QSvgRenderer(skin.HEAD.encode())

    def draw_head(self, p, center, pose):
        f = pose.face
        p.save()
        p.translate(point(center))
        p.rotate(f["roll"] + pose.body[2] * .35)
        p.scale(1 - min(abs(f["yaw"]), 70) / 220, 1)
        self.head.render(p, QRectF(-84, -106, 168, 210))
        p.translate(f["yaw"] * .48, f["pitch"] * .55)
        eyes = [(-32, "blink_right"), (32, "blink_left")]
        for x, blink in eyes:
            spread = 15 if x * f["yaw"] <= 0 else 12
            open_eye = 5.0 * (1 - f[blink])
            brow = -22 - 11 * f["brow"]
            curve(p, [(x-spread, brow + 4), (x, brow - 5), (x+spread, brow + 3)],
                  QColor("#696f75"), 3.1)
            eye = QPainterPath(QPointF(x-spread, -4))
            eye.quadTo(x, -5-open_eye * 1.9, x+spread, -4)
            eye.quadTo(x, -3+open_eye, x-spread, -4)
            p.setBrush(QColor("#e8eaeb"))
            p.setPen(QPen(QColor("#777d82"), 1.6))
            p.drawPath(eye)
            if open_eye > 1:
                p.setBrush(QColor("#696e73"))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QPointF(x + f["yaw"] * .07, -4), 3.4, min(open_eye, 3.3))
        curve(p, [(-3, 0), (-14, 26), (-4, 24)], QColor("#858b90"), 2)
        curve(p, [(1, 26), (6, 31), (13, 25)], QColor("#767d83"), 2)
        smile = f["smile"] * 9
        lip = QPainterPath(QPointF(-23, 48-smile))
        lip.quadTo(0, 43, 23, 48-smile)
        lip.quadTo(0, 52 + 26 * f["mouth"], -23, 48-smile)
        p.setPen(QPen(QColor("#80868a"), 1.5))
        p.setBrush(QColor("#777d81") if f["mouth"] > .1 else QColor("#a2a7ab"))
        p.drawPath(lip)
        p.restore()

    def hand_tasks(self, arm, side, wrist):
        transform = hand_basis(arm, side)
        facing = transform[2, 2]
        project = lambda x, y, z=0: wrist + transform @ [x, y, z]
        thickness = [(x, y, z) for x, y in PALM for z in (-7, 7)]
        wrist_volume = [(x, -14, z) for x in (-15, 15) for z in (-12, 12)]
        palm = silhouette([project(*xyz) for xyz in thickness + wrist_volume])
        tasks = [(project(0, 38)[2], partial(self.draw_palm, palm, project, facing))]
        for index, chain in enumerate(hand_joints(arm, side, wrist)):
            radii = RADII[index]
            # Order entire nearly coplanar fingers as volumes, and split
            # curled fingers so tips can pass in front of the palm.
            joins = [tube(a, b, r1, r2) for a, b, r1, r2 in
                     zip(chain, chain[1:], radii, radii[1:])]
            if np.ptp(chain[:, 2]) < 30:
                volume = joins[0].united(joins[1]).united(joins[2])
                tasks.append((np.mean(chain[:, 2]), partial(material, path=volume)))
                if abs(facing) > .45 and index > 0:
                    tasks.append((max(chain[:, 2]) + 2, partial(self.draw_joint_lines, chain, facing)))
            else:
                depths = (chain[:-1, 2] + chain[1:, 2]) / 2
                for depth, part in zip(depths, joins):
                    tasks.append((depth, partial(material, path=part, edge=.95)))
            terminal = chain[-1] - chain[-2]
            # Dorsal nail follows the distal segment. Curled fingertips can
            # reveal it even when the rest of the palm faces the viewer.
            axis = terminal / np.linalg.norm(terminal)
            dorsal = np.cross(np.cross(axis, -transform[:, 2]), axis)
            if facing > .35 and np.dot(axis, transform[:, 1]) < -.3:
                dorsal *= -1
            if dorsal[2] > .26 and np.linalg.norm(terminal[:2]) > 5:
                root = chain[-1] - terminal * .66
                tip = chain[-1] - terminal * .11
                nail = tube(root, tip, radii[-1] * .56, radii[-1] * .52)
                tasks.append((max(chain[-2:, 2]) + radii[-1],
                              partial(self.draw_nail, nail)))
        return [(depth + arm.layer, draw) for depth, draw in tasks]

    @staticmethod
    def draw_joint_lines(chain, facing, p):
        for joint, radius in ((1, 5.4), (2, 4.2)):
            tangent = chain[joint+1, :2] - chain[joint-1, :2]
            length = np.linalg.norm(tangent)
            if length < 6:
                continue
            axis = tangent / length
            cross = np.array([axis[1], -axis[0]]) * radius
            at = chain[joint, :2]
            curve(p, [at - cross, at + axis * (3 if facing > 0 else -3), at + cross],
                  QColor("#868d92"), .95)

    @staticmethod
    def draw_nail(path, p):
        p.setBrush(skin.NAIL)
        p.setPen(QPen(QColor("#a1a6aa"), .9))
        p.drawPath(path)

    @staticmethod
    def draw_palm(path, project, facing, p):
        material(p, path, palm=facing > .24)
        if facing > .33:
            curve(p, [project(-24, 53), project(-5, 43), project(18, 51)], QColor("#92989d"), 1.6)
            curve(p, [project(-15, 40), project(3, 25), project(-5, 12)], QColor("#93999d"), 1.7)
            curve(p, [project(10, 62), project(24, 58), project(29, 52)], QColor("#a0a6a9"), 1.2)
        elif facing < -.38:
            for x in (-16, 3, 18):
                curve(p, [project(x/3, 21), project(x*.73, 48), project(x, 64)],
                      QColor("#cbd0d2"), 1.65)

    def arm_tasks(self, pose, side):
        arm = pose.arms[side]
        shoulder, elbow, wrist = pose_joints(pose, side)
        # Intermediate widths define deltoid, upper arm and tapered forearm.
        a = shoulder * .79 + elbow * .21
        b = elbow * .73 + wrist * .27
        upper = tube(shoulder + [0, 8, 0], a, 32, 33).united(tube(a, elbow, 33, 23))
        lower = tube(elbow, b, 23, 25).united(tube(b, wrist, 25, 16))
        depth = (elbow[2] + wrist[2]) / 2 + arm.layer
        if wrist[2] - shoulder[2] > 81 and shoulder[2] < 28:
            tasks = [(depth - 60, partial(material, path=upper)),
                     (depth, partial(material, path=lower, edge=.8))]
        else:
            tasks = [(depth - 26, partial(material, path=upper.united(lower)))]
        for depth, drawing in self.hand_tasks(arm, side, wrist):
            tasks.append((depth, drawing))
        return tasks

    def draw_body(self, p, pose):
        p.save()
        p.translate(point(np.asarray(ORIGIN) + pose.shift))
        transform = body_basis(pose)
        p.setTransform(QTransform(transform[0, 0], transform[1, 0],
                                  transform[0, 1], transform[1, 1], 0, 0), True)
        self.torso.render(p, QRectF(-163, -105, 326, 485))
        p.restore()

    def draw(self, p, pose):
        center = np.asarray(ORIGIN) + pose.shift + body_basis(pose) @ [0, -149, 22]
        tasks = [(-10 + pose.shift[2], lambda qp: self.draw_body(qp, pose)),
                 (center[2], lambda qp: self.draw_head(qp, center, pose))]
        for side in pose.arms:
            tasks.extend(self.arm_tasks(pose, side))
        for _, drawing in sorted(tasks, key=lambda part: part[0]):
            drawing(p)

    def image(self, pose, size=768):
        image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size / 768, size / 768)
            if pose is not None:
                self.draw(painter, pose)
        finally:
            painter.end()
        return image

    def hand_image(self, arm, size=480):
        image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size / 300, size / 300)
            wrist = np.array([151., 217., 0.])
            base = tube(wrist + [3, 57, -5], wrist, 21, 16)
            material(painter, base)
            for _, draw in sorted(self.hand_tasks(arm, "right", wrist), key=lambda part: part[0]):
                draw(painter)
        finally:
            painter.end()
        return image
