"""Anatomical surfaces for the isolated Signroom hand, driven by the existing rig."""
from dataclasses import dataclass, replace
from itertools import combinations

import cv2
import numpy as np
from scipy.interpolate import CubicHermiteSpline, PchipInterpolator

from .rig import BASES, DIGITS, FINGER_WIDTHS, hand_basis, hand_joints, unit
from .surface import ANGLES, LIGHT, RADIAL, Canvas, raster_size, surface

SKIN = np.array([184., 183., 182.])
NAIL = np.array([209., 207., 205.])
FILL = unit([.53, -.22, .82])
HALF = unit(LIGHT + [0, 0, 1.])

# Wrist and palm cross sections. The last three rows close around the
# finger insertions, whose longitudinal position varies across the palm.
PALM = np.array([
    # y, center x, breadth, palmar depth, dorsal depth
    [-26, 0, .08, .08, .08], [-25, 0, 10.8, 6.9, 6.5],
    [-22, .3, 14.5, 9.2, 8.6], [-12, .2, 15.6, 9.6, 8.9],
    [0, 0, 14.6, 9.4, 8.9], [9, -2.5, 18.4, 10.4, 9.2],
    [22, -5.2, 26.3, 11.9, 9.7], [36, -4, 30.9, 11.1, 10.6],
    [51, -1.5, 34.7, 10.6, 11.1], [64, .1, 35.9, 10.6, 9.9],
    [72, -.3, 34.8, 9.4, 8.4], [78, -2.8, 29.6, 7.2, 6.4],
    [83, -5.7, 19.7, 4.3, 3.8], [86, -5.9, 8.9, 2.1, 1.9],
    [87, -5.9, .08, .08, .08],
])
PALM_LOFT = PchipInterpolator(PALM[:, 0], PALM[:, 1:], axis=0)
PALM_V2 = PALM.copy()
# Wider across the metacarpals, with the extra volume tapering into the
# wrist and the web line. The transverse center shifts toward the little finger.
PALM_V2[:, 1] += [0, 0, 0, 0, .1, .6, 1.0, 1.5, 1.5, 1.35, 1.1, .8, .4, 0, 0]
PALM_V2[:, 2] *= [1, 1, .97, .95, .98, 1.07, 1.13, 1.16, 1.16, 1.13, 1.08, 1.025, 1, 1, 1]
PALM_V2[:, 3:] *= np.array([1, .95, .97, .98, 1, 1.05, 1.09, 1.11, 1.10,
                           1.10, 1.08, 1.01, 1, 1, 1])[:, None]
PALM_V2_LOFT = PchipInterpolator(PALM_V2[:, 0], PALM_V2[:, 1:], axis=0)
NORMALIZED_STATIONS = np.unique(np.round(np.r_[np.linspace(-.38, 3., 34),
                                               [-.38, 0, .24, .75, 1, 1.14, 1.8, 2, 2.22, 2.46,
                                                2.7, 2.87, 3]], 5))
WIDTH_STATIONS = (-.38, 0., .25, .72, 1., 1.35, 1.74, 2., 2.4, 2.72, 3.)


@dataclass
class DigitSurface:
    vertices: np.ndarray
    normals: np.ndarray
    color: np.ndarray
    centers: np.ndarray
    widths: np.ndarray
    depths: np.ndarray
    stations: np.ndarray
    lateral: np.ndarray
    dorsal: np.ndarray
    tangent: np.ndarray


def bell(x):
    return np.exp(-np.square(x))


def mesh_normals(vertices, radial):
    """Calculate normals from both mesh tangents, including sculpted relief."""
    around = np.roll(vertices, -1, axis=1)-np.roll(vertices, 1, axis=1)
    along = np.gradient(vertices, axis=0)
    normal = np.cross(around, along)
    length = np.linalg.norm(normal, axis=2, keepdims=True)
    normal = np.divide(normal, length, out=radial.copy(), where=length > 1e-8)
    sign = np.where(np.sum(normal*radial, axis=2, keepdims=True) < 0, -1., 1.)
    return normal*sign


class HandCanvas(Canvas):
    @staticmethod
    def lighting(normals, base, fabric):
        key = np.maximum(normals @ LIGHT, 0.)
        fill = np.maximum(normals @ FILL, 0.)
        lobe = np.maximum(normals @ HALF, 0.)**14
        gain = .655 + .38*key + .12*fill
        return np.minimum(255., np.asarray(base)*gain[..., None]+(6.*lobe)[..., None])

    def shade_contact(self):
        super().shade_contact()
        # Soften the illumination at shallow palm, web and digit junctions.
        # The depth buffer and the contours of crossing fingers stay intact.
        x, y, w, h = cv2.boundingRect(self.skin_parts)
        if not w or not h:
            return
        parts = self.skin_parts[y:y+h, x:x+w]
        rgb = self.pixels[y:y+h, x:x+w, :3]
        depth = np.maximum(self.depth[y:y+h, x:x+w], -10000.)
        reach = max(1, round(1.15*self.scale))
        border = reach*2+1
        palm = (parts == 1) | (parts == 2)
        near_palm = cv2.dilate(palm.astype(np.uint8), np.ones((border, border), np.uint8)) != 0
        near_finger = cv2.dilate((parts >= 3).astype(np.uint8), np.ones((border, border), np.uint8)) != 0
        seam = near_palm & near_finger & (parts != 0)
        if not seam.any():
            return
        # A bilateral depth weight protects visible nail edges and overlaps.
        ys, xs = np.nonzero(seam)
        total = rgb[ys, xs].astype(np.float32)
        weights = np.ones(len(ys), dtype=np.float32)
        for dy, dx in ((-reach, 0), (reach, 0), (0, -reach), (0, reach)):
            iy, ix = np.clip(ys+dy, 0, h-1), np.clip(xs+dx, 0, w-1)
            weight = .53*bell((depth[ys, xs]-depth[iy, ix])/3.4)*(parts[iy, ix] != 0)
            total += rgb[iy, ix]*weight[:, None]
            weights += weight
        rgb[ys, xs] = total/weights[:, None]


def palm_mesh(local_joints, *, v2=False):
    y = np.unique(np.r_[np.linspace(-26, 87, 82 if v2 else 54), PALM[:, 0]])[:, None]
    loft = PALM_V2_LOFT if v2 else PALM_LOFT
    center, breadth, front, back = loft(y[:, 0]).T[:, :, None]
    cos, sin = RADIAL.T
    x = center + breadth*np.sign(cos)*np.abs(cos)**.86
    x -= 3.6*bell((y-21)/13)*np.maximum(-cos, 0.)**3
    crown = np.clip((y-48)/34, 0, 1)**2
    # The distal edge rises to the middle knuckle and recedes toward the
    # little finger. The transverse arch wraps around the metacarpals.
    if v2:
        # A shallow ulnar flare follows the fifth metacarpal into the web.
        # Curve the distal edge back around that root instead of ending the
        # shell abruptly where the little finger bends.
        ulnar_edge = np.maximum(cos, 0.)**3
        x += (1.5*bell((y-51)/17)-3.5*bell((y-68)/11))*ulnar_edge
        ulnar_flex = max(0., unit(local_joints[4, 1]-local_joints[4, 0])[2])
        arch = [-6, -1.5, 1, -3, -8.5+1.5*ulnar_flex, -14]
    else:
        arch = [-6, -1.5, 1, -3, -11, -15]
    y = y + crown*np.interp(x, [-38, -23, -6, 13, 30, 42], arch)
    dorsal = np.maximum(-sin, 0.)**1.25
    palmar = np.maximum(sin, 0.)**1.1
    thenar = (5.3 if v2 else 5.6)*bell((x+19)/13)*bell((y-30)/20)
    hypothenar = (4.1*bell((x-24-.08*(y-31))/12)*bell((y-37)/22) if v2
                  else 3.0*bell((x-23)/13)*bell((y-35)/22))
    hollow = 1.35*bell((x-2)/16)*bell((y-41)/20)
    metacarpals = np.zeros_like(x)
    for base, chain in zip(BASES[1:], local_joints[1:]):
        flex = np.clip(unit(chain[1]-chain[0])[2], 0, 1)
        metacarpals += (1.5+1.65*flex)*bell((x-base[0])/7.5)*bell((y-base[1]+3)/8.0)
        metacarpals += .65*bell((x-base[0]*np.clip(y/65, .2, 1))/3.2)*bell((y-46)/20)
        if v2:
            metacarpals += .62*bell((x-base[0])/5.1)*bell((y-base[1]+1.5)/5.2)
    # Soft creases cut into the pad geometry and darken the same surface.
    midline = 51 + .135*x + .011*(x-3)**2
    heartline = 65 - .135*x - .009*(x+2)**2
    lifeline = -8 - .018*(y-47)**2
    crease = (.75*bell((y-midline)/.84)*bell((x-2)/24) +
              .62*bell((y-heartline)/.82)*bell((x-11)/21) +
              .92*bell((x-lifeline)/1.05)*bell((y-37)/17) +
              .37*bell((y-4+.10*x)/.85)*bell(x/12))*palmar
    if v2:
        crease *= 1.15
        crease += .24*bell((y-9+.008*(x+2)**2)/1.07)*bell(x/15)*palmar
    z = np.where(sin > 0, front, back)*np.sign(sin)*np.abs(sin)**.94
    z += palmar*(thenar+hypothenar-hollow)-dorsal*metacarpals-crease
    vertices = np.stack((x, y, z), axis=-1)
    radial = np.broadcast_to(np.column_stack((cos, np.zeros(len(cos)), sin)), vertices.shape)
    tone = SKIN - (10.*crease)[..., None]
    return vertices, mesh_normals(vertices, radial), tone


def digit_surface(joints, digit, palm_normal, across, forward, wrist, *, v2=False):
    """Sweep pads and a raised nail over a tangent-continuous phalanx curve."""
    phalanges = np.diff(joints, axis=0)
    length = np.linalg.norm(phalanges, axis=1)
    directions = phalanges/length[:, None]
    first, last = directions[[0, -1]]
    root = joints[0]-.38*length[0]*first
    if digit == 0:
        root = wrist+12*forward-14*across+2*palm_normal
    elif v2 and digit == 4:
        # A fixed, buried insertion in the fifth metacarpal. A root placed
        # on the backward extension of the first phalanx moves out of the
        # palm when the digit flexes or abducts.
        root = joints[0]-8.2*across-13.4*forward-1.4*palm_normal
    anchors = np.vstack((root, joints))
    if digit == 0:
        # The skin arches over the CMC saddle and joins farther inside the
        # palm than the underlying articulation point. Tips and the other
        # articulated joints still follow the recorded skeleton.
        anchors[1] += 2.5*across+1.2*palm_normal
    distances = np.r_[0., np.cumsum(np.linalg.norm(np.diff(anchors, axis=0), axis=1))]
    mount = unit(anchors[1]-root)
    proximal = unit(mount+first) if digit == 0 else first
    if v2 and digit == 4:
        proximal = unit(.78*first+.22*mount)
    tangents = np.vstack((mount, proximal, unit(first+directions[1]),
                          unit(directions[1]+last), last))
    tangents[2:4] *= .82
    curve = CubicHermiteSpline(distances, anchors, tangents)
    stations = NORMALIZED_STATIONS
    s = np.interp(stations, [-.38, 0, 1, 2, 3], distances)
    centers = curve(s)
    tangent = curve(s, 1)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    a, b, c, d = np.asarray(FINGER_WIDTHS[digit])
    profile = np.array([.76*a, .96*a, .93*a, 1.01*b, .98*b, .94*b, 1.02*c, .99*c, 1.11*d, 1.045*d, .96*d])
    if v2:
        profile *= [1., 1., 1., .981, 1., .983, .975, .985, .974, .987, 1.]
        if digit == 4:
            profile[0] = .62*a
    widths = PchipInterpolator(WIDTH_STATIONS, profile)(stations)
    depths = widths*PchipInterpolator([-.38, 0, .9, 1.65, 2.3, 2.78, 3],
                                      [.85, .84, .81, .80, .81, .85, .78])(stations)
    bend = np.clip(np.arccos(np.clip(np.sum(directions[:-1]*directions[1:], axis=1), -1, 1))/(np.pi/2), 0, 1.2)
    for level, angle in enumerate(bend, 1):
        widths *= 1 + .027*angle*bell((stations-level)/.19)
    cap = np.linspace(.19, np.pi/2, 8)
    centers = np.vstack((centers, joints[-1]+np.sin(cap)[:, None]*last*(.57*d)))
    tangent = np.vstack((tangent, np.broadcast_to(last, (len(cap), 3))))
    widths = np.r_[widths, widths[-1]*np.maximum(.012, np.cos(cap))]
    depths = np.r_[depths, depths[-1]*np.maximum(.012, np.cos(cap))]
    stations = np.r_[stations, 3+.24*np.sin(cap)]

    lateral = np.cross(first, palm_normal)
    if np.linalg.norm(lateral) < .1:
        lateral = across*np.sign(np.dot(np.cross(first, across), -palm_normal))
        if np.linalg.norm(lateral) < .1:
            lateral = across
    axes = []
    for heading in tangent:
        lateral = unit(lateral-np.dot(lateral, heading)*heading)
        axes.append(lateral)
    axes = np.asarray(axes)
    dorsal = np.cross(tangent, axes)
    cos, sin = RADIAL.T
    u = stations[:, None]
    widths_grid = widths[:, None]*(1+.055*np.maximum(-sin, 0))
    depths_grid = depths[:, None] * (1+.12*np.maximum(-sin, 0))
    relief = np.zeros((len(stations), len(ANGLES)))
    lines = np.zeros_like(relief)
    for level, angle in enumerate(bend, 1):
        pals = np.maximum(-sin, 0.)**3
        dors = np.maximum(sin, 0.)**2
        relief += (.34*angle*bell((u-level)/.15)*dors
                   - .45*angle*bell((u-level+.045)/.05)*pals)
        lines += (3+8*angle)*bell((u-level+.045)/.04)*pals
        lines += (2.5+3*angle)*bell((u-level-.11)/.032)*np.maximum(-sin, 0.)**2
        if v2:
            lines += (3.3+1.7*angle)*bell((u-level-.046-.045*cos**2)/.066)*dors
    # An arched nail plate with a rounded cuticle line and subdued free edge.
    nail_shape = (np.abs(cos)/.67)**4 + (np.abs(u-2.675)/.37)**4
    dorsal_mask = sin > 0
    nail = np.clip((1.05-nail_shape)/.25, 0, 1)*dorsal_mask
    cuticle = bell((nail_shape-1.02)/.18)*(u < 2.64)*dorsal_mask
    edge = bell((u-2.96)/.035)*nail
    relief += .35*nail-.10*cuticle
    radial = (cos[None, :, None]*axes[:, None]+sin[None, :, None]*dorsal[:, None])
    vertices = (centers[:, None]+(widths_grid*cos)[..., None]*axes[:, None]
                + (depths_grid*sin+relief)[..., None]*dorsal[:, None])
    colors = SKIN+(NAIL-SKIN)*nail[..., None]+(4*edge-4.4*cuticle-lines)[..., None]
    return DigitSurface(vertices, mesh_normals(vertices, radial), colors, centers, widths, depths,
                        stations, axes, dorsal, tangent)


def contact_clearance(a, b):
    delta = b.centers[None, :, :]-a.centers[:, None, :]
    distance = np.linalg.norm(delta, axis=2)
    direction = delta/np.maximum(distance[..., None], .0001)

    def support(digit, rays):
        lateral = np.einsum("ijk,ik->ij", rays, digit.lateral)
        dorsal = np.einsum("ijk,ik->ij", rays, digit.dorsal)
        longitudinal = np.einsum("ijk,ik->ij", rays, digit.tangent)
        radius = np.hypot(lateral*digit.widths[:, None], dorsal*digit.depths[:, None])
        return radius, np.abs(longitudinal)

    ra, ta = support(a, direction)
    rb, tb = support(b, -direction.transpose(1, 0, 2))
    # The base webs are meant to join. At the distal caps the actual
    # surfaces taper, so permit ordinary pad contact at close vertices.
    eligible = ((a.stations[:, None] > -.01) & (b.stations[None, :] > -.01)
                & ((a.stations[:, None] > .27) | (b.stations[None, :] > .27))
                & (ta < .65) & (tb.T < .65))
    return np.where(eligible, ra+rb.T-distance, -np.inf), direction


def relax_contacts(digits, *, v2=False):
    """Compress a small amount of soft tissue at touching digit pads."""
    offsets = [np.zeros(mesh.vertices.shape[:2]) for mesh in digits]
    for a, b in combinations(range(len(digits)), 2):
        first, second = digits[a], digits[b]
        overlap, direction = contact_clearance(first, second)
        i, j = np.unravel_index(np.argmax(overlap), overlap.shape)
        amount = float(np.clip((overlap[i, j]-.7)*.53, 0, 1.6 if v2 else 1.2))
        if amount == 0:
            continue
        for k, mesh, station, ray in ((a, first, i, direction[i, j]), (b, second, j, -direction[i, j])):
            vectors = mesh.vertices-mesh.centers[:, None]
            facing = np.sum(vectors*ray, axis=2)/np.maximum(np.linalg.norm(vectors, axis=2), .001)
            spread = bell(np.linalg.norm(mesh.centers-mesh.centers[station], axis=1)/6)
            offsets[k] = np.maximum(offsets[k], amount*spread[:, None]*np.maximum(facing, 0.)**2)

    result = []
    for mesh, offset in zip(digits, offsets):
        vector = mesh.vertices-mesh.centers[:, None]
        length = np.linalg.norm(vector, axis=2, keepdims=True)
        if np.any(offset):
            vertices = mesh.vertices - vector/length*np.minimum(offset[..., None], (.21 if v2 else .18)*length)
            normals = mesh_normals(vertices, vector/length)
            result.append(replace(mesh, vertices=vertices, normals=normals,
                                  widths=mesh.widths-.45*offset.max(axis=1),
                                  depths=mesh.depths-.45*offset.max(axis=1)))
        else:
            result.append(mesh)
    return result


def hand_surfaces(arm, side, wrist, *, v2=False):
    frame = hand_basis(arm, side)
    across, forward, normal = frame.T
    chains = np.array(hand_joints(arm, side, wrist))
    digits = [digit_surface(chain, i, normal, across, forward, wrist, v2=v2) for i, chain in enumerate(chains)]
    return frame, chains, relax_contacts(digits, v2=v2)


def surface_contact_checks(digits):
    possible = {}
    near = {}
    for a, b in combinations(range(len(digits)), 2):
        overlap, _ = contact_clearance(digits[a], digits[b])
        peak = float(overlap.max())
        if peak > 2.8:
            possible[f"{DIGITS[a]}/{DIGITS[b]}"] = round(peak, 2)
        elif peak > -2:
            near[f"{DIGITS[a]}/{DIGITS[b]}"] = round(peak, 2)
    return possible, near


def web(canvas, first, second, forward, normal, layer, part, *, ulnar=False):
    """Close the proximal gap with a tapered, flexion-following skin saddle."""
    a, b = first[0], second[0]
    a1, b1 = first[1], second[1]
    reach = .19 if ulnar else .16
    span = np.linalg.norm((b+(b1-b)*reach)-(a+(a1-a)*reach))
    if span > 27:
        return
    lateral = unit(b-a)
    distal = .5*(a+b+reach*(a1-a+b1-b))
    centers = np.array([.5*(a+b)-forward*7, .5*(a+b)-forward*2, distal-forward*2,
                        distal+forward*.1, distal+forward*2.3])
    depth_axis = unit(normal-lateral*np.dot(normal, lateral))
    axes = np.broadcast_to(lateral, centers.shape), np.broadcast_to(depth_axis, centers.shape)
    width = [span*.52, span*.57, span*.43, span*.25, .08] if ulnar else [span*.5, span*.55, span*.39, span*.24, .08]
    depth = [5.8, 6.2, 4.8, 3.25, .08] if ulnar else [5.2, 5.6, 4.6, 3.25, .08]
    if ulnar:
        # Give the ring/little web a curved shoulder, with sampling along
        # the whole saddle so it flexes without an exposed faceted edge.
        along = np.linspace(0, 1, len(centers))
        sample = np.linspace(0, 1, 13)
        centers = PchipInterpolator(along, centers, axis=0)(sample)
        axes = np.broadcast_to(lateral, centers.shape), np.broadcast_to(depth_axis, centers.shape)
        width = PchipInterpolator(along, width)(sample)
        depth = PchipInterpolator(along, depth)(sample)
    vertices, normals = surface(centers, *axes, width, depth)
    canvas.rings(vertices, normals, SKIN, layer, skin_part=part)


def thenar_bridge(canvas, chain, across, forward, normal, wrist, layer, part, *, v2=False):
    """Continue the palmar muscle over the moving first thumb metacarpal."""
    base, knuckle = chain[:2]
    # Mount the near end well inside the wrist. The outer stations converge
    # into the thumb's own proximal surface as it abducts or opposes.
    centers = np.vstack((wrist-9*across+4*forward+2*normal,
                         wrist-16*across+13*forward+3.2*normal,
                         base+5*across+5*forward+2.3*normal,
                         .47*base+.53*knuckle+4.5*across,
                         .17*base+.83*knuckle+3*across,
                         knuckle))
    if v2:
        centers[1:4] += .6*across
    y = np.linspace(0, 1, len(centers))
    t = np.linspace(0, 1, 18)
    point = PchipInterpolator(y, centers, axis=0)(t)
    slope = np.gradient(point, axis=0)
    slope /= np.linalg.norm(slope, axis=1, keepdims=True)
    radial = np.cross(slope, normal)
    parallel = np.linalg.norm(radial, axis=1) < .04
    radial[parallel] = across-(slope[parallel]@across)[:, None]*slope[parallel]
    radial /= np.linalg.norm(radial, axis=1, keepdims=True)
    dorsal = np.cross(radial, slope)
    width = PchipInterpolator(y, [1, 11.7, 13.3, 10.7, 7.3, 1.])(t)
    depth = PchipInterpolator(y, [1, 8.5, 9.1, 7.2, 5.8, 1.])(t)
    verts, norms = surface(point, radial, dorsal, width, depth)
    canvas.rings(verts, norms, SKIN, layer, skin_part=part)


def anatomical_canvas(arm, side, size, *, origin, extent, wrist, v2=False):
    """Rasterize an isolated hand using the existing canvas and depth test."""
    frame, chains, digits = hand_surfaces(arm, side, wrist, v2=v2)
    across, forward, normal = frame.T
    local = (chains-wrist) @ frame
    canvas = HandCanvas(raster_size(size), extent, origin)
    part = 1 + (side == "left")
    verts, normals, color = palm_mesh(local, v2=v2)
    canvas.rings(verts@frame.T+wrist, normals@frame.T, color, arm.layer, skin_part=part)
    thenar_bridge(canvas, chains[0], across, forward, normal, wrist, arm.layer, part, v2=v2)
    for i, (a, b) in enumerate(zip(chains[1:-1], chains[2:])):
        web(canvas, a, b, forward, normal, arm.layer, part, ulnar=v2 and i == 2)
    for i, digit in enumerate(digits):
        canvas.rings(digit.vertices, digit.normals, digit.color, arm.layer,
                     skin_part=3+i+5*(side == "left"))
    return canvas
