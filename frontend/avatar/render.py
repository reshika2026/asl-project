"""Orthographic character illustration driven by the original Signroom rig."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtSvg import QSvgRenderer

from . import appearance as skin
from .rig import FINGER_WIDTHS, ORIGIN, body_basis, hand_basis, hand_joints, pose_joints, unit
from .surface import Canvas, raster_size, softened, surface, sweep

WRIST = (14.5, 9.5)
PALM_STATIONS = (
    # Distance from wrist, lateral center, width, thickness, palm-side volume.
    (0, 0, 14.5, 9.5, 0), (8, -1, 16, 10, 0),
    (20, -5, 26, 12, 1.8), (35, -5, 32, 14, 1.6),
    (51, -2, 36, 13, 1), (64, 0, 36, 11, .5),
    (75, -2, 29, 8, 0), (83, -6, 13, 4, 0), (84, -6, .1, .1, 0),
)
HEM_UNDERLAP = np.array([[-106, 337, 0], [104, 337, 0], [102, 365, 0], [-105, 365, 0]])


def point(p):
    return QPointF(float(p[0]), float(p[1]))


def stroke(p, start, control, end, color, width):
    path = QPainterPath(point(start))
    path.quadTo(point(control), point(end))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(path)


def artwork(canvas, draw, depth):
    image = QImage(canvas.size, canvas.size, QImage.Format.Format_RGBA8888_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(canvas.scale, canvas.scale)
        p.translate(point(-canvas.origin))
        draw(p)
    finally:
        p.end()
    canvas.artwork(image, depth)


def draw_face(p, f):
    for x, side in [(-29, "right"), (29, "left")]:
        spread = 15 - max(0, np.sign(x) * f["yaw"]) * .07
        brow = -25 - 9 * f["brow"] + .7 * np.sign(x) * f["yaw"] / 20
        stroke(p, (x-spread, brow+3), (x, brow-5), (x+spread, brow+2), "#4d454a", 3.2)
        lid = -5
        opening = 5.2 * (1 - f[f"blink_{side}"])
        cx = x + f["yaw"] * .10
        eye = QPainterPath(QPointF(x-spread, lid+1))
        eye.cubicTo(x-spread*.55, lid-opening*1.7, x+spread*.5, lid-opening*1.2, x+spread, lid)
        eye.quadTo(x, lid+opening*1.12, x-spread, lid+1)
        if opening > .8:
            p.fillPath(eye, QColor("#e9dfd8"))
            p.save()
            p.setClipPath(eye)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#716466"))
            p.drawEllipse(QPointF(cx, lid-.5), 5.0, 5.1)
            p.setBrush(QColor("#38343c"))
            p.drawEllipse(QPointF(cx, lid-.6), 2.6, 3.1)
            p.setBrush(QColor("#f9ede2"))
            p.drawEllipse(QPointF(cx-1.4, lid-2.3), 1.2, 1.15)
            p.restore()
        path = QPainterPath(QPointF(x-spread, lid+1))
        path.cubicTo(x-spread*.55, lid-opening*1.7, x+spread*.5, lid-opening*1.2, x+spread, lid)
        p.setPen(QPen(QColor("#625255"), 1.65, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        if opening > 1:
            stroke(p, (x-spread+1, lid+2), (x, lid+opening*1.25), (x+spread-2, lid+1), "#ad9494", .8)
    stroke(p, (1, 2), (-7, 19), (-6, 24), "#ab9795", 1.6)
    stroke(p, (-10, 26), (-4, 30), (2, 28), "#8b7678", 1.4)
    stroke(p, (5, 27), (10, 29), (13, 25), "#9f8789", 1.15)
    stroke(p, (-3, 22), (1, 23), (5, 22), "#ddd0c7", 1.8)
    smile = f["smile"] * 8 + 2.3
    opened = f["mouth"] * 16
    mouth = QPainterPath(QPointF(-19, 49-smile))
    mouth.cubicTo(-10, 48, -4, 43, 0, 46)
    mouth.cubicTo(5, 43, 11, 48, 20, 49-smile)
    mouth.quadTo(0, 63 + opened*1.5, -19, 49-smile)
    p.fillPath(mouth, QColor("#a18486"))
    stroke(p, (-18, 49-smile), (1, 54+opened), (19, 49-smile), "#735c63", 1.55+opened*.43)
    stroke(p, (-8, 56+opened*.45), (0, 59+opened*.65), (8, 55+opened*.45), "#c2a6a4", 1.3)


class Renderer:
    def __init__(self):
        self.torso = QSvgRenderer(skin.TORSO.encode())
        self.head = QSvgRenderer(skin.HEAD.encode())

    def draw_head(self, p, center, pose):
        f = pose.face
        p.translate(point(center))
        p.rotate(f["roll"] + pose.body[2] * .22)
        p.scale(.92 * (1-min(abs(f["yaw"]), 65)/200), .92)
        self.head.render(p, QRectF(-94, -123, 188, 239))
        p.translate(f["yaw"] * .42, f["pitch"] * .37)
        draw_face(p, f)

    def draw_body(self, p, center, transform):
        p.translate(point(center))
        p.setTransform(QTransform(transform[0, 0], transform[1, 0],
                                  transform[0, 1], transform[1, 1], 0, 0), True)
        self.torso.render(p, QRectF(-175, -112, 350, 505))

    @staticmethod
    def draw_hand(canvas, arm, side, wrist):
        basis = hand_basis(arm, side)
        across, forward, normal = basis.T
        station = np.array(PALM_STATIONS)
        offsets = station[:, [1, 0, 4]]
        palm = wrist + offsets @ basis.T
        directions = np.broadcast_to(across, palm.shape), np.broadcast_to(normal, palm.shape)
        widths, depths = station[:, 2], station[:, 3]
        vertices, normals = surface(palm, *directions, widths, depths, squareness=.74)
        # Exact match with the forearm ellipse at the wrist.
        rim, rim_normals = surface(palm[:1], directions[0][:1], directions[1][:1], widths[:1], depths[:1])
        vertices[0], normals[0] = rim[0], rim_normals[0]
        left = side == "left"
        canvas.rings(vertices, normals, skin.SKIN, arm.layer, skin_part=1+left)
        for digit, joints in enumerate(hand_joints(arm, side, wrist)):
            Renderer.draw_digit(canvas, joints, digit, basis, wrist, arm.layer, 3+digit+5*left)
        Renderer.palm_marks(canvas, wrist, basis, station, arm.layer)

    @staticmethod
    def palm_marks(canvas, wrist, basis, station, layer):
        facing = basis[2, 2]
        if abs(facing) < .19:
            return
        if facing > 0:
            marks = [
                ((-17, 61), (1, 54), (23, 61), 1.55, .32),
                ((-18, 56), (-5, 44), (-7, 28), 1.45, .32),
                ((1, 46), (12, 45), (23, 51), 1.1, .22),
                ((-9, 14), (0, 12), (8, 14), 1.05, .16),
            ]
            tone = (128, 117, 116)
        else:
            marks = [
                ((-11, 23), (-9, 47), (-17, 65), 2, .23),
                ((1, 27), (3, 53), (0, 70), 1.9, .22),
                ((8, 25), (13, 46), (19, 62), 1.6, .16),
            ]
            tone = (219, 211, 206)
        for a, b, c, width, opacity in marks:
            t = np.linspace(0, 1, 11)[:, None]
            xy = (1-t)**2*np.asarray(a) + 2*t*(1-t)*np.asarray(b) + t*t*np.asarray(c)
            x, y = xy.T
            offset, breadth, thickness, volume = [
                np.interp(y, station[:, 0], station[:, column]) for column in range(1, 5)
            ]
            radial = np.clip(abs((x-offset)/breadth), 0, 1)**(2/.74)
            z = volume + np.sign(facing)*thickness*(1-radial)**(.74/2)
            canvas.mark(wrist+np.column_stack((x, y, z)) @ basis.T, tone, width,
                        opacity * min(1., 1.6*abs(facing)), layer)

    @staticmethod
    def draw_digit(canvas, joints, digit, basis, wrist, layer, skin_part):
        across, forward, palm_normal = basis.T
        width = np.asarray(FINGER_WIDTHS[digit])
        last = unit(joints[-1] - joints[-2])
        first = unit(joints[1] - joints[0])
        start = joints[0] - first * 8
        root_width, root_depth = width[0]*.85, width[0]*.76
        if digit == 0:
            # Begin the thumb inside the thenar pad so the visible root
            # emerges from the palm. Leave all articulated points in place.
            start = wrist + forward*10 - across*11
            root_width, root_depth = width[0]*.51, width[0]*.47
        tip = joints[-1]
        # Flatten the distal pad and ease both sides into the rounded end.
        distal = joints[-2] + (tip-joints[-2])*.44
        center = np.vstack((start, joints[:3]))
        points, w, d = softened(center, np.r_[root_width, width[:3]],
                                np.r_[root_depth, width[:3]*.86], trim=.31)
        points = np.vstack((points, distal, tip-last*2, tip+last*1.3, tip+last*3.7))
        w = np.r_[w, width[3]*1.09, width[3], width[3]*.72, .08]
        d = np.r_[d, width[3]*.9, width[3]*.87, width[3]*.63, .08]
        nominal = np.cross(first, palm_normal)
        if np.linalg.norm(nominal) < .23:
            nominal = across
        verts, normals = sweep(points, w, d, nominal)
        colors = np.broadcast_to(skin.SKIN, verts.shape).astype(float).copy()
        # Transport the dorsal side from the proximal finger to the distal
        # surface. The nail then goes behind a flexed fingertip in a fist.
        dorsal_index = np.argmax(normals[0] @ -palm_normal)
        nail = np.zeros(normals.shape[1])
        nail[(dorsal_index+np.arange(-3, 4)) % len(nail)] = [.12, .48, .82, 1, .82, .48, .12]
        for i, weight in ((-5, .19), (-4, .91), (-3, .77), (-2, .12)):
            colors[i] += (np.asarray(skin.NAIL)-skin.SKIN)*nail[:, None]*weight
        canvas.rings(verts, normals, colors, layer, skin_part=skin_part)
        fold = dorsal_index if palm_normal[2] < 0 else (dorsal_index+len(nail)//2) % len(nail)
        for ring, width, opacity in ((6, 1.05, .26), (9, .8, .19)):
            if normals[ring, fold, 2] > .37:
                rim = (fold+np.arange(-2, 3)) % len(nail)
                canvas.mark(verts[ring, rim], (124, 116, 116), width, opacity, layer)

    @staticmethod
    def draw_arm(canvas, pose, side, joints):
        arm = pose.arms[side]
        shoulder, elbow, wrist = joints
        upper, lower = unit(elbow-shoulder), unit(wrist-elbow)
        across, _, normal = hand_basis(arm, side).T
        # One sweep runs from shoulder to wrist; the shirt cuff is a
        # material change on that surface. The elbow has no part boundary.
        points = np.vstack((shoulder-upper*24, shoulder+upper*4, shoulder+upper*42,
                            shoulder+upper*65, shoulder+upper*67, shoulder+upper*108,
                            elbow, elbow+lower*36, wrist-lower*30, wrist-lower*12, wrist))
        widths = [3, 31, 32, 29, 28, 23, 21, 24, 17.6, 15.2, WRIST[0]]
        depths = [3, 28, 28, 25, 24, 21, 19, 19, 13, 10.6, WRIST[1]]
        # Leave the cuff stations in place for a crisp hem and round the elbow.
        end, ew, ed = softened(points[4:9], widths[4:9], depths[4:9], trim=.26)
        end = np.vstack((points[:4], end, points[9:]))
        ew, ed = np.r_[widths[:4], ew, widths[9:]], np.r_[depths[:4], ed, depths[9:]]
        guide = np.cross(upper, [0, 0, 1])
        if np.linalg.norm(guide) < .05:
            guide = across
        verts, norms = sweep(end, ew, ed, guide, wrist_axes=(across, normal))
        verts[:3, :, 2] -= np.array([24, 12, 4])[:, None]
        fabric = np.asarray(skin.CLOTH) + (6 if side == "right" else -1)
        canvas.rings(verts[:4], norms[:4], fabric, arm.layer, fabric=True)
        canvas.rings(verts[3:5], norms[3:5], fabric-3, arm.layer, fabric=True)
        canvas.rings(verts[4:], norms[4:], skin.SKIN, arm.layer, skin_part=1+(side == "left"))

    def image(self, pose, size=768, *, origin=(0, 0), extent=768):
        canvas = Canvas(raster_size(size), extent, origin)
        if pose is None:
            return canvas.image(size)
        center = np.asarray(ORIGIN) + pose.shift
        basis = body_basis(pose)
        head = center + basis @ [0, -151, 24]
        # The artwork remains 2D, with a depth plane for turning the torso
        # beneath the articulated parts. The head can still be occluded.
        def torso_depth(x, y):
            return center[2]+16 + basis[2, 0]*(x-center[0]) + basis[2, 1]*(y-center[1])

        artwork(canvas, lambda p: self.draw_body(p, center, basis), torso_depth)
        canvas.carry_garment_shading()
        # Hidden geometry immediately under the upper-body cutout stays
        # behind the shirt. A hand in front of the torso still wins the depth test.
        hem = (center + HEM_UNDERLAP @ basis.T)[:, :2]
        canvas.occlude(hem, torso_depth)
        for side, arm in pose.arms.items():
            joints = pose_joints(pose, side)
            self.draw_arm(canvas, pose, side, joints)
            self.draw_hand(canvas, arm, side, joints[-1])
        artwork(canvas, lambda p: self.draw_head(p, head, pose),
                lambda x, y: head[2] + 42 - .004*(x-head[0])**2 - .0014*(y-head[1])**2)
        return canvas.image(size)

    def hand_image(self, arm, size=480, *, side="right", incoming=None):
        wrist = np.zeros(3)
        across, forward, normal = hand_basis(arm, side).T
        # Track the actual wrist, keeping camera zoom and left/right constant.
        canvas = Canvas(raster_size(size), 365, (-182.5, -182.5))
        axis = forward if incoming is None else unit(incoming)
        guide = across - axis * np.dot(across, axis)
        if np.linalg.norm(guide) < .24:
            guide = np.cross(axis, np.eye(3)[np.argmin(abs(axis))])
        points = np.array([-axis*77, -axis*75, -axis*44, -axis*12, wrist])
        verts, norms = sweep(points, [1, 19, 19, 16, WRIST[0]], [1, 14, 13, 11, WRIST[1]], guide,
                             wrist_axes=(across, normal))
        canvas.rings(verts, norms, skin.SKIN, arm.layer, skin_part=1+(side == "left"))
        self.draw_hand(canvas, arm, side, wrist)
        return canvas.image(size)
