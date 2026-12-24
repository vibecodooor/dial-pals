"""Signed distance shapes, meshing and small vector helpers. Arrays are (N, 3) float32."""

import numpy as np
import openvdb


def vec(*xyz):
    """A vector from three numbers, or a list of vectors from several triples."""
    return np.array(xyz, dtype=np.float32)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mix(a, b, w):
    """Blend a to b. A list of weights also works on single vectors and lists of vectors."""
    w = np.asarray(w)
    if w.ndim == 1 and any(np.shape(v)[-1:] == (3,) for v in (a, b)):
        w = w[:, None]
    return a * (1.0 - w) + b * w


def rot(axis, degrees):
    a = np.radians(degrees)
    c, s = np.cos(a), np.sin(a)
    m = {
        "x": [[1, 0, 0], [0, c, -s], [0, s, c]],
        "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
        "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]],
    }[axis]
    return np.array(m, dtype=np.float32)


def affine(linear=None, move=(0, 0, 0)):
    m = np.eye(4, dtype=np.float32)
    if linear is not None:
        m[:3, :3] = linear
    m[:3, 3] = move
    return m


def apply(m, p):
    return (p @ m[:3, :3].T + m[:3, 3]).astype(np.float32)


def both(p):
    """Mirror x so that symmetric shapes are written once."""
    return np.concatenate([np.abs(p[:, :1]), p[:, 1:]], 1)


def sided(p, x, y, z):
    """A direction whose x part points away from the middle of the body."""
    return np.sign(p[:, :1]) * vec(x, 0, 0) + vec(0, y, z)


# --- shapes -----------------------------------------------------------------


def ellipsoid(p, center, radii, linear=None):
    q = p - vec(*center)
    if linear is not None:
        q = q @ linear
    r = vec(*radii)
    k0 = np.linalg.norm(q / r, axis=-1)
    k1 = np.linalg.norm(q / (r * r), axis=-1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-6)


def capsule(p, a, b, ra, rb):
    a, b = vec(*a), vec(*b)
    ab = b - a
    h = np.clip(((p - a) @ ab) / float(ab @ ab), 0.0, 1.0)
    return np.linalg.norm(p - a - h[..., None] * ab, axis=-1) - (ra + (rb - ra) * h)


def join(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def carve(a, b, k):
    return -join(-a, b, k)


def gradient(f, p, e=0.004):
    d = np.zeros_like(p)
    for i in range(3):
        o = np.zeros(3, dtype=np.float32)
        o[i] = e
        d[:, i] = f(p + o) - f(p - o)
    return unit(d)


def mesh_from(f, low, high, h):
    """Polygonise f <= 0 inside a box. Returns vertices on the surface and quads."""
    low, high = vec(*low), vec(*high)
    n = np.ceil((high - low) / h).astype(int) + 1
    axes = [low[i] + h * np.arange(n[i], dtype=np.float32) for i in range(3)]
    field = np.empty(n, dtype=np.float32)
    yz = np.stack(np.meshgrid(axes[1], axes[2], indexing="ij"), -1).reshape(-1, 2)
    for i, x in enumerate(axes[0]):
        p = np.concatenate([np.full((len(yz), 1), x, np.float32), yz], 1)
        field[i] = f(p).reshape(n[1], n[2])
    grid = openvdb.FloatGrid(float(field.max()))
    grid.copyFromArray(field)
    points, quads = grid.convertToQuads(0.0)
    points = np.asarray(points, np.float32) * h + low
    for _ in range(2):
        points = points - gradient(f, points) * f(points)[:, None]
    return points.astype(np.float32), np.asarray(quads, np.int64)[:, ::-1]


def trace_front(f, x, z, start=-1.4, steps=48):
    """First hit of f along +y for every (x, z)."""
    p = np.stack([x, np.full_like(x, start), z], -1).astype(np.float32)
    for _ in range(steps):
        p[:, 1] += f(p) * 0.9
    return p


def scatter(points, quads, count, rng):
    """Area-uniform points on a quad mesh."""
    tris = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
    a, b, c = (points[tris[:, i]] for i in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    pick = rng.choice(len(tris), count, p=area / area.sum())
    u, v = rng.random((2, count)).astype(np.float32)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return (a[pick] + (b - a)[pick] * u[:, None] + (c - a)[pick] * v[:, None]).astype(np.float32)


# --- colour -----------------------------------------------------------------


def rgb(hexcode):
    """sRGB hex to linear RGB."""
    c = np.array([int(hexcode[i : i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def blob(p, center, radii, soft=0.12, linear=None):
    """1 inside an ellipsoid, 0 outside, with a soft edge measured in radii."""
    q = p - vec(*center)
    if linear is not None:
        q = q @ linear
    d = np.linalg.norm(q / vec(*radii), axis=-1)
    return 1.0 - smoothstep(1.0 - soft, 1.0 + soft, d)
