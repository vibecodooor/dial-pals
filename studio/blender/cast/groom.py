"""Rest-pose hair. Every part is combed once; posing only moves the finished strands."""

import numpy as np
from mathutils.kdtree import KDTree

from .geometry import gradient, scatter, unit

STRAND = 7


def _nearest(parents, points):
    tree = KDTree(len(parents))
    for i, p in enumerate(parents):
        tree.insert(p, i)
    tree.balance()
    return np.fromiter((tree.find(p)[1] for p in points), dtype=np.int64, count=len(points))


def _clump(strands, roots, parents, strength, power):
    """Pull strands towards the nearest parent strand, more so at the tip."""
    owner = _nearest(roots[:parents], roots)
    t = np.linspace(0, 1, STRAND, dtype=np.float32) ** power
    w = strength[:, None] * t[None, :]
    spread = (roots - roots[owner])[:, None, :] * (1.0 - 0.85 * t)[None, :, None]
    return strands + (strands[owner] + spread - strands) * w[..., None], owner


def comb(surface, mesh, style, count, seed, locks=0.05):
    """Grow `count` strands on a mesh.

    `style(p, n)` returns per-root fields: length, comb (direction), lift (degrees at the
    root), settle (degrees at the tip), color, clump (0..1), wild (direction noise),
    keep (0..1 density) and thick (radius factor). `locks` is the size of one tuft.
    """
    rng = np.random.default_rng(seed)
    points, quads = mesh
    roots = scatter(points, quads, count, rng)
    normals = gradient(surface, roots)
    s = style(roots, normals)
    n = len(roots)

    def field(name, default):
        value = np.asarray(s.get(name, default), dtype=np.float32)
        return np.broadcast_to(value, (n,)).astype(np.float32)

    keep = (rng.random(n) < field("keep", 1.0)) & (field("length", 0.05) > 1e-3)
    length = field("length", 0.05) * rng.uniform(0.72, 1.12, n)
    noise = rng.normal(size=(n, 3)) * field("wild", 0.12)[:, None]
    along = s["comb"] + noise
    along = unit(along - normals * (along * normals).sum(1, keepdims=True))
    lift = np.radians(field("lift", 45.0) + rng.normal(size=n) * 5)
    settle = np.radians(field("settle", 12.0))

    strands = np.empty((n, STRAND, 3), np.float32)
    strands[:, 0] = roots
    step = length / (STRAND - 1)
    for k in range(1, STRAND):
        t = (k - 0.5) / (STRAND - 1)
        a = lift + (settle - lift) * t
        d = along * np.cos(a)[:, None] + normals * np.sin(a)[:, None]
        strands[:, k] = strands[:, k - 1] + d * step[:, None]

    area = 0.5 * np.linalg.norm(
        np.cross(points[quads[:, 2]] - points[quads[:, 0]], points[quads[:, 3]] - points[quads[:, 1]]), axis=1
    ).sum()
    strength = field("clump", 0.6) * rng.uniform(0.35, 1.0, n).astype(np.float32)
    big = int(np.clip(area / locks**2, 8, n // 4))
    small = int(np.clip(area / (locks * 0.42) ** 2, 16, n // 2))
    strands, _ = _clump(strands, roots, small, strength * 0.55, 1.0)
    strands, owner = _clump(strands, roots, big, strength * 0.8, 1.5)

    tone = 1.0 + 0.05 * rng.normal(size=n) + 0.06 * rng.normal(size=big)[owner]
    color = np.clip(s["color"] * tone[:, None], 0.0, 1.0).astype(np.float32)
    thick = field("thick", 1.0)
    return dict(points=strands[keep], color=color[keep], thick=thick[keep])


def merge(*grooms):
    return {k: np.concatenate([g[k] for g in grooms]) for k in grooms[0]}


def thin(groom, share):
    """First `share` of the strands: the order is random, so any prefix is an even sample."""
    n = int(len(groom["points"]) * share)
    return {k: v[:n] for k, v in groom.items()}
