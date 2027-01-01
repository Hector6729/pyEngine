"""Finds a way around Parts across level ground: A* over a grid."""

import heapq
import math

from pyengine.core import Controller, Part, Vector3

from .math3d import rotation_axes

LIMIT = 20000  # squares looked at before giving up
STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _blocked(root, height, radius):
    """(x0, x1, y0, y1) of every part that is in the way at this height."""
    boxes = []
    for part in root.descendants():
        if not isinstance(part, Part) or not part.can_collide:
            continue
        if any(isinstance(c, Controller) for c in part.children):
            continue  # characters are not walls
        axes = rotation_axes(part.rotation)
        half = [sum(abs(axis[i]) * size / 2 for axis, size in zip(axes, part.size))
                for i in range(3)]
        x, y, z = part.position
        if z + half[2] > height - 0.25 and z - half[2] < height + 1.5:
            boxes.append((x - half[0] - radius, x + half[0] + radius,
                          y - half[1] - radius, y + half[1] + radius))
    return boxes


def find_path(root, start, goal, radius=1.0, cell=1.0, margin=30.0):
    """Points leading from start to goal at start's height, or [] if there is no way."""
    cell = max(0.25, float(cell))
    boxes = _blocked(root, start.z, radius)

    def point(square):
        return start.x + square[0] * cell, start.y + square[1] * cell

    def free(x, y):
        return not any(a < x < b and c < y < d for a, b, c, d in boxes)

    end = (round((goal.x - start.x) / cell), round((goal.y - start.y) / cell))
    if not free(goal.x, goal.y):
        return []
    reach = int(margin / cell)
    low = [min(0, e) - reach for e in end]
    high = [max(0, e) + reach for e in end]
    queue, came, cost = [(0.0, (0, 0))], {(0, 0): None}, {(0, 0): 0.0}
    looked = 0
    while queue and looked < LIMIT:
        square = heapq.heappop(queue)[1]
        looked += 1
        if square == end:
            break
        for dx, dz in STEPS:
            nxt = square[0] + dx, square[1] + dz
            if not (low[0] <= nxt[0] <= high[0] and low[1] <= nxt[1] <= high[1]):
                continue
            if nxt != end and not free(*point(nxt)):
                continue
            if dx and dz and not (free(*point((square[0] + dx, square[1])))
                                  and free(*point((square[0], square[1] + dz)))):
                continue  # no squeezing past a corner
            total = cost[square] + math.hypot(dx, dz)
            if total < cost.get(nxt, math.inf):
                cost[nxt], came[nxt] = total, square
                guess = total + math.dist(nxt, end)
                heapq.heappush(queue, (guess, nxt))
    if end not in came:
        return []
    squares = []
    square = end
    while square is not None:
        squares.append(square)
        square = came[square]
    squares.reverse()
    # Keep only the squares where the direction changes.
    turns = [b for a, b, c in zip(squares, squares[1:], squares[2:])
             if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1])]
    found = [Vector3(point(s)[0], point(s)[1], start.z) for s in turns]
    return found + [Vector3(goal.x, goal.y, start.z)]
