"""Smooth rig-driven surfaces and an orthographic depth buffer for the 2D artwork."""
import cv2
import numpy as np
from PySide6.QtGui import QImage

from .rig import unit

LIGHT = unit([-.59, -.69, .82])
ANGLES = np.linspace(0, 2 * np.pi, 32, endpoint=False)
RADIAL = np.column_stack((np.cos(ANGLES), np.sin(ANGLES)))


def raster_size(size):
    # Retain at least the output resolution and bound the buffers for large stills.
    return max(size, min(size*2, 2560))


def surface(centers, across, normal, widths, depths, *, squareness=1.):
    """An elliptical sweep with matching cross-sections for adjoining surfaces."""
    axes = np.sign(RADIAL) * np.abs(RADIAL) ** squareness
    widths = np.asarray(widths)[:, None, None]
    depths = np.asarray(depths)[:, None, None]
    slope = np.sign(RADIAL) * np.abs(RADIAL) ** (2-squareness)
    normals = (slope[None, :, :1] / widths * across[:, None] +
               slope[None, :, 1:] / depths * normal[:, None])
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    vertices = (centers[:, None] + axes[None, :, :1] * widths * across[:, None] +
                axes[None, :, 1:] * depths * normal[:, None])
    return vertices, normals


def sweep(points, widths, depths, guide, *, wrist_axes=None):
    """Build cross-sections normal to a softened centerline."""
    tangents = np.gradient(points, axis=0)
    tangents /= np.linalg.norm(tangents, axis=1, keepdims=True)
    # Project a transported frame into each tangent plane. This also works
    # when a curling finger turns more than 180 degrees in its flexion plane.
    cross_sections = []
    across = guide
    for tangent in tangents:
        across_projected = across - np.dot(across, tangent) * tangent
        if np.linalg.norm(across_projected) < .001:
            across_projected = np.cross(tangent, np.eye(3)[np.argmin(abs(tangent))])
        across = unit(across_projected)
        cross_sections.append(across)
    across = np.array(cross_sections)
    normal = np.cross(across, tangents)
    if wrist_axes is not None:
        hand_across, hand_normal = wrist_axes
        # Roll only the last part of the forearm into the wrist orientation.
        # Ellipse axes are bidirectional. Choose the closest equivalent frame.
        if np.dot(hand_across, across[-1]) < 0:
            hand_across = -hand_across
        if np.dot(hand_normal, normal[-1]) < 0:
            hand_normal = -hand_normal
        for ring, weight in ((-3, .19), (-2, .52)):
            a = unit((1-weight)*across[ring] + weight*hand_across)
            n = (1-weight)*normal[ring] + weight*hand_normal
            across[ring], normal[ring] = a, unit(n-np.dot(n, a)*a)
        across[-1], normal[-1] = hand_across, hand_normal
    return surface(points, across, normal, widths, depths)


def softened(points, widths, depths, *, trim=.23):
    """Round bends without shortening the articulated skeleton or moving its endpoints."""
    values = np.column_stack((points, widths, depths))
    curve = [values[0]]
    for a, b, c in zip(values, values[1:], values[2:]):
        start, end = b + (a-b)*trim, b + (c-b)*trim
        curve.extend((1-t)**2 * start + 2*t*(1-t)*b + t*t*end for t in (0, .33, .67, 1))
    curve.append(values[-1])
    curve = np.array(curve)
    return curve[:, :3], curve[:, 3], curve[:, 4]


class Canvas:
    def __init__(self, size, extent, origin=(0, 0)):
        self.size = size
        self.scale = size / extent
        self.origin = np.asarray(origin)
        self.depth = np.full((size, size), -np.inf, dtype=np.float32)
        self.pixels = np.zeros((size, size, 4), dtype=np.uint8)
        self.skin_parts = np.zeros((size, size), dtype=np.uint8)
        self.garment = None

    def occlude(self, polygon, depth):
        """Extend the torso cutaway behind the visible hem without adding color."""
        points = np.rint((polygon-self.origin)*self.scale).astype(np.int32)
        mask = np.zeros((self.size, self.size), dtype=np.uint8)
        cv2.fillConvexPoly(mask, points, 1)
        y, x = np.nonzero(mask)
        z = depth((x+.5)/self.scale+self.origin[0], (y+.5)/self.scale+self.origin[1])
        self.depth[y, x] = np.maximum(self.depth[y, x], z)

    def carry_garment_shading(self):
        # The mesh sleeve shares the torso artwork's lighting where they
        # meet. Retain the distinct light on the free sleeve and the cuff.
        shirt = ((self.pixels[..., 3] > 245) & (self.pixels[..., 0] < 90)).astype(np.uint8)
        distance = cv2.distanceTransform(shirt, cv2.DIST_L2, 3)
        self.garment = self.pixels[..., :3].copy(), .82*np.clip(distance/(15*self.scale), 0, 1)

    def rings(self, vertices, normals, color, layer=0., *, fabric=False, skin_part=0):
        color = self.lighting(normals, color, fabric)
        projected = vertices.copy()
        projected[..., :2] = (projected[..., :2] - self.origin) * self.scale
        projected[..., 2] += layer
        across = projected.shape[1]
        for ring in range(len(vertices)-1):
            for j in range(across):
                k = (j+1) % across
                a, b, c, d = (ring, j), (ring, k), (ring+1, j), (ring+1, k)
                # Facing changes along a ring. Keep triangles along silhouettes
                # so the front/back transition stays closed at oblique angles.
                if max(normals[a][2], normals[b][2], normals[c][2], normals[d][2]) < -.27:
                    continue
                self.triangle(projected[a], projected[b], projected[c], color[a], color[b], color[c], fabric, skin_part)
                self.triangle(projected[b], projected[d], projected[c], color[b], color[d], color[c], fabric, skin_part)

    @staticmethod
    def lighting(normals, base, fabric):
        diffuse = np.maximum(0, normals @ LIGHT)
        gain = .91+.17*diffuse if fabric else .80+.35*diffuse
        return np.asarray(base) * gain[..., None]

    def triangle(self, a, b, c, ca, cb, cc, fabric, skin_part):
        x0, y0 = np.maximum(0, np.floor(np.minimum(np.minimum(a, b), c)[:2]).astype(int))
        x1, y1 = np.minimum(self.size, np.ceil(np.maximum(np.maximum(a, b), c)[:2]).astype(int) + 1)
        if x1 <= x0 or y1 <= y0:
            return
        e, f = b - a, c - a
        det = e[0]*f[1] - e[1]*f[0]
        if abs(det) < .02:
            return
        x = np.arange(x0, x1, dtype=np.float32)[None, :] + .5 - a[0]
        y = np.arange(y0, y1, dtype=np.float32)[:, None] + .5 - a[1]
        u = (x*f[1] - y*f[0]) / det
        v = (y*e[0] - x*e[1]) / det
        z = a[2] + u*e[2] + v*f[2]
        region = self.depth[y0:y1, x0:x1]
        inside = (u >= -.0001) & (v >= -.0001) & (u+v <= 1.0001) & (z > region)
        if not inside.any():
            return
        region[inside] = z[inside]
        patch = self.pixels[y0:y1, x0:x1]
        rgb = ca + u[inside, None]*(cb-ca) + v[inside, None]*(cc-ca)
        if fabric and self.garment is not None:
            underlay, strength = self.garment
            w = strength[y0:y1, x0:x1][inside, None]
            rgb = rgb*(1-w) + underlay[y0:y1, x0:x1][inside]*w
        patch[inside, :3] = np.clip(rgb, 0, 255)
        patch[inside, 3] = 255
        self.skin_parts[y0:y1, x0:x1][inside] = skin_part

    def artwork(self, image, depth):
        """Composite antialiased 2D artwork behind or in front of a surface."""
        premult = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(self.size, self.size, 4)
        alpha = premult[..., 3]
        y, x = np.nonzero(alpha)
        z = depth((x+.5) / self.scale + self.origin[0], (y+.5) / self.scale + self.origin[1])
        visible = z >= self.depth[y, x]
        x, y, z = x[visible], y[visible], z[visible]
        a = alpha[y, x, None].astype(np.float32) / 255
        dst = self.pixels[y, x].astype(np.float32)
        old = (dst[:, 3:] / 255) * (1-a)
        total = a + old
        self.pixels[y, x, :3] = (premult[y, x, :3] + dst[:, :3]*old) / total
        self.pixels[y, x, 3] = total[:, 0] * 255
        opaque = a[:, 0] > .48
        self.depth[y[opaque], x[opaque]] = z[opaque]
        self.skin_parts[y[opaque], x[opaque]] = 0

    def mark(self, points, color, width, opacity, layer):
        """Paint a surface crease only where its own surface is visible."""
        points = np.asarray(points).copy()
        points[:, :2] = (points[:, :2]-self.origin) * self.scale
        points[:, 2] += layer
        radius = width * self.scale / 2
        pad = radius+1
        left, top = np.maximum(0, np.floor(points[:, :2].min(axis=0)-pad).astype(int))
        right, bottom = np.minimum(self.size, np.ceil(points[:, :2].max(axis=0)+pad).astype(int))
        if right <= left or bottom <= top:
            return
        coverage = np.zeros((bottom-top, right-left), dtype=np.uint8)
        for a, b in zip(points, points[1:]):
            x0, y0 = np.maximum(0, np.floor(np.minimum(a, b)[:2]-pad).astype(int))
            x1, y1 = np.minimum(self.size, np.ceil(np.maximum(a, b)[:2]+pad).astype(int))
            if x1 <= x0 or y1 <= y0:
                continue
            d = b-a
            x = np.arange(x0, x1)[None, :]+.5-a[0]
            y = np.arange(y0, y1)[:, None]+.5-a[1]
            t = np.clip((x*d[0]+y*d[1])/max(.01, np.dot(d[:2], d[:2])), 0, 1)
            distance = np.hypot(x-t*d[0], y-t*d[1])
            depth = self.depth[y0:y1, x0:x1]
            visible = np.isfinite(depth) & (abs(a[2]+t*d[2]-depth) < 3.2)
            strength = np.clip(radius+.5-distance, 0, 1) * visible
            patch = coverage[y0-top:y1-top, x0-left:x1-left]
            np.maximum(patch, (strength*255).astype(np.uint8), out=patch)
        y, x = np.nonzero(coverage)
        a = coverage[y, x, None] * (opacity/255)
        y, x = y+top, x+left
        self.pixels[y, x, :3] = self.pixels[y, x, :3]*(1-a) + np.asarray(color)*a

    def shade_contact(self):
        """Darken skin next to a nearer digit while leaving continuous skin joins intact."""
        box = cv2.boundingRect(self.skin_parts)
        x, y, w, h = box
        if not w or not h:
            return
        parts = self.skin_parts[y:y+h, x:x+w]
        depth = np.maximum(self.depth[y:y+h, x:x+w], -10000)
        shade = np.zeros_like(depth)
        spacing = max(1, round(2.8*self.scale))
        diagonal = max(1, round(.71*spacing))
        padded = np.pad(depth, spacing, constant_values=-10000)
        labels = np.pad(parts, spacing)
        offsets = ((0, spacing), (0, -spacing), (spacing, 0), (-spacing, 0),
                   (diagonal, diagonal), (diagonal, -diagonal),
                   (-diagonal, diagonal), (-diagonal, -diagonal))
        for dx, dy in offsets:
            row, col = spacing+dy, spacing+dx
            neighbor = labels[row:row+h, col:col+w]
            separated = (neighbor >= 3) & (neighbor != parts)
            step = padded[row:row+h, col:col+w] - depth
            shade += separated * np.clip((step-2.5)/11, 0, 1)
        # Part IDs are zero on the shirt and background; use no shadow there.
        shade = np.minimum(shade * .053, .20)
        shade = cv2.GaussianBlur(shade, (0, 0), max(.5, .52*self.scale)) * (parts > 0)
        colors = self.pixels[y:y+h, x:x+w, :3]
        colors[:] = colors * (1-shade[..., None])

    def image(self, size):
        self.shade_contact()
        image = QImage(self.pixels.data, self.size, self.size, self.size * 4, QImage.Format.Format_RGBA8888)
        if self.size == size:
            return image.copy()
        # Average covered samples in premultiplied color space so edges stay
        # clean when a transparent frame is displayed on different backgrounds.
        premult = image.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
        samples = np.frombuffer(premult.constBits(), np.uint8).reshape(self.size, self.size, 4)
        pixels = cv2.resize(samples, (size, size), interpolation=cv2.INTER_AREA)
        return QImage(pixels.data, size, size, size*4, premult.format()).copy()
