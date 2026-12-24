"""Bending limbs along curves. A limb rests along -z from its root; a torso along +z."""

import numpy as np

from .geometry import unit, vec


def ray(raise_deg, forward_deg, side):
    """Direction of a limb: 0/0 hangs down, raise 90 points sideways, forward 90 to the front."""
    r, f = np.radians(raise_deg), np.radians(forward_deg)
    return unit(vec(np.sin(r) * side, -np.sin(f) * np.cos(r), -np.cos(r) * np.cos(f)))


def arc(root, first, last, length, share=1.0, samples=24):
    """Curve that leaves `root` along `first` and ends along `last`. `share` keeps only the first part."""
    length = length * share
    t = (np.arange(samples) + 0.5) / samples * share
    w = np.clip((t - 0.25) / 0.45, 0, 1)
    w = (w * w * (3 - 2 * w))[:, None]
    steps = unit(first * (1 - w) + last * w) * (length / samples)
    return np.concatenate([root[None], root + np.cumsum(steps, 0)]).astype(np.float32)


def elbow(root, goal, upper, lower, pole):
    """Joint of a two-bone limb that bends towards `pole`. Both bones grow if the goal is too far away."""
    way = goal - root
    far = float(np.linalg.norm(way))
    grow = max(1.0, far / (0.97 * (upper + lower)))
    a, b = upper * grow, lower * grow
    along = np.clip((a * a - b * b + far * far) / (2 * far), -a, a)
    u = way / far
    side = unit(pole - u * (pole @ u))
    return (root + u * along + side * np.sqrt(max(a * a - along * along, 0))).astype(np.float32)


def rounded(points, radius, samples=32):
    """Even samples along a polyline whose corners are rounded."""
    points = [np.asarray(p, np.float32) for p in points]
    path = [points[0]]
    for before, corner, after in zip(points, points[1:], points[2:]):
        a, b = before - corner, after - corner
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        p, q = corner + a * min(radius / la, 0.48), corner + b * min(radius / lb, 0.48)
        t = np.linspace(0, 1, 12)[:, None]
        path += list((1 - t) ** 2 * p + 2 * t * (1 - t) * corner + t * t * q)
    path = np.array(path + [points[-1]], np.float32)
    way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    even = np.linspace(0, way[-1], samples)
    return np.stack([np.interp(even, way, path[:, i]) for i in range(3)], 1).astype(np.float32)


def bending(curve):
    """How sharply a curve turns at each sample, 1 at a right-angled elbow."""
    d = unit(np.gradient(curve, axis=0))
    turn = np.degrees(np.arccos(np.clip((d[1:] * d[:-1]).sum(1), -1, 1)))
    turn = np.convolve(np.pad(turn, (1, 0)), np.ones(9), "same")
    return np.clip(turn / 90, 0, 1).astype(np.float32)


class Bend:
    """Carries rest points along a curve. `across` is where the rest +x axis should point.

    Points beyond the end of the curve keep their shape and follow its last frame, scaled by
    `tip` along the limb. That keeps a hand solid however far the arm reaches. `twist` in
    degrees may be a list along the curve, `girth` scales the thickness along the curve.
    """

    def __init__(self, curve, across, rest_root, rest_axis, rest_length, twist=0.0, girth=None, tip=1.0):
        d = unit(np.gradient(curve, axis=0))
        x = np.empty_like(d)
        prev = across
        for i in range(len(d)):
            prev = unit(prev - d[i] * (prev @ d[i]))
            x[i] = prev
        y = np.cross(d, x) * (1.0 if rest_axis[2] > 0 else -1.0)
        if np.any(twist):
            twist = np.linspace(0, 1, len(d)) * twist if np.ndim(twist) == 0 else np.asarray(twist)
            a = np.radians(twist)[:, None]
            x, y = x * np.cos(a) + y * np.sin(a), y * np.cos(a) - x * np.sin(a)
        self.curve, self.d, self.x, self.y = (v.astype(np.float32) for v in (curve, d, x, y))
        self.root, self.axis, self.length = vec(*rest_root), vec(*rest_axis), rest_length
        self.girth = np.ones(len(d), np.float32) if girth is None else np.asarray(girth, np.float32)
        self.tip = tip

    def _at(self, s):
        n = len(self.curve) - 1
        f = np.clip(s, 0, 1) * n
        i = np.minimum(f.astype(int), n - 1)
        w = (f - i)[:, None]
        return [a[i] * (1 - w) + a[i + 1] * w for a in (self.curve, self.x, self.y, self.d, self.girth[:, None])]

    def __call__(self, p):
        shape = p.shape
        q = p.reshape(-1, 3) - self.root
        along = q @ self.axis
        s = along / self.length
        c, x, y, d, g = self._at(s)
        over = along - np.clip(s, 0, 1) * self.length
        over = np.where(over > 0, over * self.tip, over)
        out = c + (x * q[:, :1] + y * q[:, 1:2]) * g + d * over[:, None]
        return out.reshape(shape).astype(np.float32)

    def frame(self, s):
        """4x4 matrix at curve position s; its z axis points back along the limb."""
        c, x, y, d = (a[0] for a in self._at(np.array([s], np.float32))[:4])
        m = np.eye(4, dtype=np.float32)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, d * float(np.sign(self.axis[2])), c
        return m
