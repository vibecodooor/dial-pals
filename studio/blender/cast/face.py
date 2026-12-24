"""Posable eyes, lids and mouth line. Everything is returned in head space."""

import numpy as np

from .geometry import affine, apply, mix, rot, smoothstep, trace_front, unit, vec
from .groom import STRAND


def tube(path, radius, sides=8, flat=1.0):
    """Closed tube along a polyline; radius may vary per point."""
    d = unit(np.gradient(path, axis=0))
    up = np.tile(vec(0, -1, 0), (len(path), 1))
    x = unit(np.cross(d, up))
    y = np.cross(x, d)
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    r = np.broadcast_to(radius, (len(path),))[:, None, None]
    ring = np.cos(a)[None, :, None] * x[:, None] + np.sin(a)[None, :, None] * y[:, None] * flat
    verts = (path[:, None] + ring * r).reshape(-1, 3).astype(np.float32)
    n = len(path)
    i, j = np.meshgrid(np.arange(n - 1), np.arange(sides), indexing="ij")
    k = (j + 1) % sides
    quads = np.stack([i * sides + j, i * sides + k, (i + 1) * sides + k, (i + 1) * sides + j], -1).reshape(-1, 4)
    return verts, quads


def sheet(points):
    """Quad mesh from a (rows, cols, 3) grid."""
    n, m = points.shape[:2]
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing="ij")
    quads = np.stack([i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j], -1).reshape(-1, 4)
    return points.reshape(-1, 3).astype(np.float32), quads


def combine(*meshes):
    verts, quads, base = [], [], 0
    for v, q in meshes:
        verts.append(v)
        quads.append(q + base)
        base += len(v)
    return np.concatenate(verts), np.concatenate(quads)


def ball(center=(0, 0, 0), radii=(1, 1, 1), n=48):
    a = np.linspace(0, np.pi, n // 2 + 1)
    b = np.linspace(0, 2 * np.pi, n + 1)
    a, b = np.meshgrid(a, b, indexing="ij")
    p = np.stack([np.sin(a) * np.cos(b), np.sin(a) * np.sin(b), np.cos(a)], -1)
    v, q = sheet(p * vec(*radii) + vec(*center))
    return v, q[:, ::-1]


class Eye:
    """An ellipsoid eyeball with two lids that swing around the line between the eye corners."""

    def __init__(self, side, center, radii, outward, up, open_top, open_low, fur, lash, sink=0.16):
        self.side = side
        linear = rot("z", outward * side) @ rot("x", -up)
        self.matrix = affine(linear @ np.diag(vec(*radii)), center)
        self.outward = outward
        self.top, self.low = open_top, open_low
        self.fur, self.lash, self.sink = fur, lash, sink
        self.open_matrix = self.matrix

    def _at(self, lam, eps, r):
        lam, eps = np.radians(lam), np.radians(eps)
        d = np.stack([np.sin(lam) * self.side, -np.cos(lam) * np.cos(eps), np.cos(lam) * np.sin(eps)], -1)
        return apply(self.matrix, (d * np.asarray(r)[..., None]).reshape(-1, 3)).reshape(d.shape)

    def close(self, lid):
        """A closed eye sinks in, so that the lids lie flat in the face."""
        self.shut = max(lid, 0) ** 2
        self.shade = float(smoothstep(0.1, 0.6, lid))
        self.matrix = self.open_matrix @ affine(np.diag(vec(1, 1 - self.sink * self.shut, 1)))

    def edges(self, lid, lift, arc, tilt):
        """Lid edge angles as functions of the angle from the eye centre to the outer corner."""
        meet = mix(-36.0, 38.0, (arc + 1) / 2)
        top = mix(self.top, meet, lid) if lid >= 0 else self.top - 14 * lid
        low = mix(self.low, meet, 1 - (1 - max(lid, 0) ** 3) * (1 - lift))
        slope = 16 * tilt * (1 - max(lid, 0))

        def upper(lam):
            return np.maximum(top - slope * np.sin(np.radians(lam)), low + 0 * lam)

        return upper, lambda lam: low + 0 * lam

    def gaze(self, x, y, toe):
        yaw = 30 * x - toe * self.outward * self.side
        return rot("z", yaw) @ rot("x", -24 * y) @ vec(0, -1, 0)

    def glints(self, lights, to_world, gaze):
        """Place the catchlights as an animator would: fixed in the picture, near the visible iris.

        `lights` lists picture offsets (right, up) in eye radii, inner and outer angle, strength.
        """
        linear = (to_world @ self.matrix)[:3, :3]
        inverse = np.linalg.inv(linear)
        radius = float(np.linalg.norm(linear[:, 2]))
        viewer = unit(inverse @ vec(0, -1, 0))
        middle = unit(0.55 * gaze + 0.45 * vec(0, -1, 0))
        middle = unit(middle + 0.45 * (1 - max(float(middle @ viewer), 0)) * viewer)
        spots = []
        for right, up, inner, outer, power in lights:
            shift = inverse @ vec(right * radius, 0, up * radius)
            shift = shift - middle * (shift @ middle)
            spots.append((unit(middle + shift), inner, outer, power))
        return spots

    def lids(self, edges, count, seed):
        """Lid skin, upper lash line, lower lash line and short lid fur for the given edges."""
        lam = np.linspace(-86, 86, 45)
        skins, lashes, hairs, colors = [], [], [], []
        rng = np.random.default_rng(seed)
        for edge, sign in zip(edges, (1, -1)):
            off = np.array([0, 0, 1.5, 4, 8, 14, 22, 32, 44, 58, 74, 92, 112, 130.0])
            r = np.array([0.99, 1.03, 1.06, 1.075] + [1.08] * 10)
            grid = np.stack([self._at(lam, edge(lam) + sign * o, np.full_like(lam, k)) for o, k in zip(off, r)])
            v, q = sheet(grid)
            skins.append((v, q if sign * self.side > 0 else q[:, ::-1]))

            fine = np.linspace(-84, 84, 61)
            width = self.lash["upper" if sign > 0 else "lower"] * (1 + self.lash.get("close", 0.8) * self.shut)
            taper = np.cos(np.radians(fine)) ** 0.7 * (1 + 0.45 * np.sin(np.radians(fine)))
            lashes.append(tube(self._at(fine, edge(fine), np.full_like(fine, 1.055)), width * taper))

            n = count
            l0 = rng.uniform(-72, 72, n)
            o0 = rng.uniform(0.5, 95, n)
            rim = np.clip(o0 / 62, 0, 1) ** 2 - 0.9 * np.clip((np.abs(l0) - 45) / 27, 0, 1)
            size = rng.uniform(0.75, 1.15, n) * self.fur["length"] * (1 + 0.9 * rim)
            t = np.linspace(0, 1, STRAND)[None, :]
            sweep = l0 * 0.026 + rng.normal(size=n) * 0.12
            o = o0[:, None] + size[:, None] * 50 * t
            l = l0[:, None] + size[:, None] * 34 * sweep[:, None] * t
            rise = 1.075 + size[:, None] * 0.42 * np.sin(t * 2.2) * np.clip(o0 / 14, 0.25, 1)[:, None]
            hairs.append(self._at(l, edge(l0)[:, None] + sign * o, rise))
            colors.append(self.fur["color"](l0, o0, sign, self.shade) * (1 + 0.05 * rng.normal(size=n))[:, None])

        for at, turn, size in self.lash["flicks"]:
            t = np.linspace(0, 1, 9)
            path = self._at(at + turn * t, edges[0](np.full(9, float(at))) + size * 60 * t**1.3, 1.055 + size * 0.9 * t)
            lashes.append(tube(path, self.lash["upper"] * 0.9 * (1 - t) ** 0.7 + 1e-4))
        fur = dict(
            points=np.concatenate(hairs).astype(np.float32),
            color=np.concatenate(colors).astype(np.float32),
            thick=np.full(2 * count, 0.9, np.float32),
        )
        return combine(*skins), combine(lashes[0], *lashes[2:]), lashes[1], fur


class Mouth:
    """A mouth line on the front of the head that really opens: the face above and below it part."""

    oval = 0.0  # how far the upper lip arches when the mouth forms an O

    def __init__(self, surface, half_width, line, gap, soft=0.16):
        self.w, self.line, self.gap, self.soft = half_width, line, gap, soft
        self.u = np.sin(np.linspace(-np.pi / 2, np.pi / 2, 61)).astype(np.float32)
        x = self.u * half_width
        self.rest = trace_front(surface, x, line(self.u).astype(np.float32))

    def below(self, p):
        """True for face points that belong to the lower jaw."""
        return p[:, 2] < self.line(np.clip(p[:, 0] / self.w, -1, 1))

    def part(self, p, below, amount, wide):
        """Offset that opens the mouth; `below` tells which lip each point follows."""
        w = self.w * (1 + 0.18 * wide)
        u = p[:, 0] / w
        lip = np.sqrt(np.clip(1 - u * u, 0, 1))
        q = np.abs(p[:, 2] - self.line(np.clip(u, -1, 1)))
        front = 1 - smoothstep(-0.36, -0.18, p[:, 1])
        broad = np.exp(-((p[:, 0] / self.soft) ** 2))
        shape = mix(lip, broad, smoothstep(0.0, 0.10, q))
        down = shape * front * np.exp(-np.maximum(q - 0.02, 0) / 0.13)  # the chin squeezes, it does not hang
        up = shape * front * np.exp(-q / 0.05)
        narrow = max(-wide, 0) * self.oval
        out = np.zeros_like(p)
        out[:, 2] = np.where(below, -down * self.gap * amount, up * self.gap * (0.14 + narrow) * amount)
        curve = self.line(np.clip(u, -1, 1)) - self.line(np.zeros(1))
        out[:, 2] -= 2.2 * narrow * curve * front * np.exp(-q / 0.05) * (np.abs(u) < 1.6)
        out[:, 1] = np.where(below, down * self.gap * 0.22 * amount, 0)
        return out

    def split(self, points, quads):
        """Cut the skin along the line. Returns points, quads and the lip each point follows."""
        low = self.below(points)
        near = (np.abs(points[:, 0]) < self.w * 1.02) & (points[:, 1] < -0.2)
        mixed = (low[quads].any(1) & ~low[quads].all(1)) & near[quads].all(1)
        keep, cut = quads[~mixed], quads[mixed]
        sides, verts, faces = [low], [points], [keep]
        base = len(points)
        for lower in (False, True):
            used, index = np.unique(cut, return_inverse=True)
            v = points[used].copy()
            wrong = low[used] != lower
            v[wrong, 2] = self.line(np.clip(v[wrong, 0] / self.w, -1, 1))
            verts.append(v)
            sides.append(np.full(len(v), lower))
            faces.append(index.reshape(-1, 4) + base)
            base += len(v)
        return np.concatenate(verts), np.concatenate(faces), np.concatenate(sides)

    def build(self, warp, amount, line_width):
        """Lips and mouth cavity after the face warp. `warp(p, below)` moves rest points."""
        upper = warp(self.rest, np.zeros(len(self.rest), bool))
        lower = warp(self.rest, np.ones(len(self.rest), bool))
        taper = np.clip(1 - np.abs(self.u) ** 6, 0.25, 1)
        lips = combine(tube(upper, line_width * taper, flat=0.8), tube(lower, line_width * taper * mix(1, 0.75, amount), flat=0.8))
        t = np.linspace(0, 1, 17)[:, None, None]
        height = np.linalg.norm(upper - lower, axis=1)[None, :, None]
        bag = upper[None] * (1 - t) + lower[None] * t
        bag = bag + np.sin(np.pi * t) ** 0.5 * height * 1.3 * vec(0, 1, 0)
        c = len(self.u) // 2
        return lips, sheet(bag), upper[c], lower[c]
