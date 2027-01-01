"""
shape_align.py - Find how a body moved between two versions, from the faces and edges that did not change.

Needs only numpy. fc_shape_diff.py gives it the features of each shape: [(key, weight, point)]. Two features with the
same key can be the same face or edge. The point is its centre.
"""

import itertools
import math
from collections import defaultdict

import numpy as np

TOLERANCE = 2e-3  # mm
MAX_FEATURES = 24  # the rarest ones, which have the fewest wrong partners
MAX_TRIES = 150


def _groups(features):
    groups = defaultdict(list)
    for key, _, point in features:
        groups[key].append(point)
    return {key: np.array(points, float) for key, points in groups.items()}


def _rigid_motion(old, new):
    """The rotation and translation that move the old points to the new ones. Never a mirror."""
    old_centre, new_centre = old.mean(0), new.mean(0)
    u, _, v = np.linalg.svd((old - old_centre).T @ (new - new_centre))
    sign = np.sign(np.linalg.det(v.T @ u.T)) or 1
    rotation = v.T @ np.diag([1, 1, sign]) @ u.T
    return rotation, new_centre - rotation @ old_centre


def _turn(start, end):
    """The smallest rotation from one direction to another."""
    cross, dot = np.cross(start, end), float(start @ end)
    if dot < -0.99999:
        axis = np.cross(start, [1, 0, 0] if abs(start[0]) < 0.9 else [0, 1, 0])
        axis = axis / np.linalg.norm(axis)
        return 2 * np.outer(axis, axis) - np.eye(3)
    k = np.array([[0, -cross[2], cross[1]], [cross[2], 0, -cross[0]], [-cross[1], cross[0], 0]])
    return np.eye(3) + k + k @ k / (1 + dot)


def _angle(rotation):
    return math.acos(max(-1.0, min(1.0, (np.trace(rotation) - 1) / 2)))


def _candidates(points, new):
    """Motions that bring three features of the old shape to three features of the new one."""
    found = False
    for triple in itertools.combinations(points, 3):
        old = np.array([p for _, p in triple])
        if np.linalg.norm(np.cross(old[1] - old[0], old[2] - old[0])) < 1:
            continue  # almost on one line
        for partner in itertools.product(*(new[key] for key, _ in triple)):
            partner = np.array(partner)
            if all(
                abs(np.linalg.norm(old[i] - old[j]) - np.linalg.norm(partner[i] - partner[j])) < TOLERANCE
                for i, j in ((0, 1), (0, 2), (1, 2))
            ):
                found = True
                yield _rigid_motion(old, partner)
    if found:
        return
    # A turned part: all centres are on its axis
    for (key_a, a), (key_b, b) in itertools.combinations(points, 2):
        length = np.linalg.norm(b - a)
        if length < 0.5:
            continue
        for new_a, new_b in itertools.product(new[key_a], new[key_b]):
            new_length = np.linalg.norm(new_b - new_a)
            if abs(new_length - length) < TOLERANCE:
                rotation = _turn((b - a) / length, (new_b - new_a) / new_length)
                yield rotation, new_a - rotation @ a


def same(old_features, new_features, motion=None):
    """True if each face and edge of one version, after the motion, is in the other version, too."""
    if sorted(key for key, _, _ in old_features) != sorted(key for key, _, _ in new_features):
        return False
    rotation, translation = motion or (np.eye(3), np.zeros(3))
    old, new = _groups(old_features), _groups(new_features)
    for key, points in old.items():
        distance = np.linalg.norm((points @ rotation.T + translation)[:, None] - new[key][None], axis=2)
        if distance.min(1).max() > TOLERANCE or distance.min(0).max() > TOLERANCE:
            return False
    return True


def align(old_features, new_features, centre):
    """(rotation, translation) from the old to the new position, or None if the body did not move.

    The motion that matches the largest part of the surface wins. If two are equal, the smaller one wins. None is also
    the answer if too little of the body stayed the same to find a motion.
    """
    old, new = _groups(old_features), _groups(new_features)
    weights = {key: weight for key, weight, _ in old_features}
    common = [key for key in old if key in new]
    total = sum(weight for _, weight, _ in old_features)

    def score(rotation, translation):
        result = 0.0
        for key in common:
            moved = old[key] @ rotation.T + translation
            distance = np.linalg.norm(moved[:, None] - new[key][None], axis=2).min(1)
            result += weights[key] * int((distance < 5 * TOLERANCE).sum())
        return result

    in_place = score(np.eye(3), np.zeros(3))
    if not common or in_place > 0.999 * total:
        return None
    rare = sorted(common, key=lambda key: (len(old[key]) * len(new[key]), -weights[key]))
    points = [(key, point) for key in rare for point in old[key][:4]][:MAX_FEATURES]
    centre = np.array(centre, float)
    best, best_rank = None, None
    for rotation, translation in itertools.islice(_candidates(points, new), MAX_TRIES):
        distance = float(np.linalg.norm(rotation @ centre + translation - centre))
        value = score(rotation, translation)
        rank = (round(value / total, 4), -round(_angle(rotation), 3), -round(distance, 4))
        if best is None or rank > best_rank:
            best, best_rank = (rotation, translation, value), rank
    if best is None or best[2] < 0.05 * total or best[2] < min(in_place + 0.01 * total, 0.999 * total):
        return None
    return best[:2]


def describe(motion, centre):
    """Text such as "moved 20 mm, rotated 90° about Z"."""
    rotation, translation = motion
    centre = np.array(centre, float)
    distance, angle = np.linalg.norm(rotation @ centre + translation - centre), math.degrees(_angle(rotation))
    parts = []
    if distance > 0.005:
        parts.append(f"moved {distance:.3g} mm")
    if angle > 0.01:
        if angle > 179.9:
            axis = np.linalg.eigh((rotation + rotation.T) / 2)[1][:, 2]
        else:
            r = rotation
            axis = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
            axis = axis / np.linalg.norm(axis)
        name = next((n for n, value in zip("XYZ", axis, strict=True) if abs(value) > 0.9999), None)
        parts.append(f"rotated {angle:.3g}°" + (f" about {name}" if name else ""))
    return ", ".join(parts)
