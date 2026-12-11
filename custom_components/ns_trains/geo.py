"""Distances on the map. Pure functions on (lat, lng) points; the Netherlands is small enough for a flat projection."""

from __future__ import annotations

from collections.abc import Sequence
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_M = 6_371_000
Point = tuple[float, float]


def distance_m(a: Point, b: Point) -> float:
    """Great-circle distance between two points in meters."""
    lat1, lng1, lat2, lng2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(sqrt(h))


def _flat(point: Point, origin: Point) -> tuple[float, float]:
    """The point in meters east and north of an origin close by."""
    return (
        radians(point[1] - origin[1]) * EARTH_RADIUS_M * cos(radians(origin[0])),
        radians(point[0] - origin[0]) * EARTH_RADIUS_M,
    )


def nearest_on_path(point: Point, path: Sequence[Point]) -> tuple[float, int, float]:
    """Where a point is closest to a line through points.

    Returns the distance in meters, the index of the segment (from `path[i]` to `path[i + 1]`) and how far along that
    segment, from 0 to 1.
    """
    if len(path) < 2:
        raise ValueError("a path needs at least two points")
    best = (float("inf"), 0, 0.0)
    for index in range(len(path) - 1):
        ax, ay = _flat(path[index], point)
        bx, by = _flat(path[index + 1], point)
        dx, dy = bx - ax, by - ay
        length_squared = dx * dx + dy * dy
        # The point is the origin of this flat projection: its fraction along the segment follows from the projection
        fraction = 0.0 if length_squared == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_squared))
        distance = sqrt((ax + fraction * dx) ** 2 + (ay + fraction * dy) ** 2)
        if distance < best[0]:
            best = (distance, index, fraction)
    return best


def point_along(path: Sequence[Point], index: int, fraction: float) -> Point:
    """The point at a fraction of a segment of a path."""
    (lat1, lng1), (lat2, lng2) = path[index], path[index + 1]
    return (lat1 + (lat2 - lat1) * fraction, lng1 + (lng2 - lng1) * fraction)
