"""Smoothly changes properties over time."""

from pyengine.core import Color, Signal, UDim2, Vector2, Vector3

EASINGS = {
    "linear": lambda t: t,
    "smooth": lambda t: t * t * (3 - 2 * t),
    "in": lambda t: t * t,
    "out": lambda t: 1 - (1 - t) * (1 - t),
}


def _mix(a, b, t):
    if isinstance(a, Color):
        return Color(*(round(x + (y - x) * t) for x, y in zip(a, b)))
    if isinstance(a, (Vector2, Vector3, UDim2)):
        return type(a)(*(x + (y - x) * t for x, y in zip(a, b)))
    if type(a) is int:
        return round(a + (b - a) * t)
    return a + (b - a) * t


class Tween:
    def __init__(self, target, seconds, easing, goals):
        if easing not in EASINGS:
            raise ValueError(f"easing must be one of {', '.join(EASINGS)}")
        self.target, self.seconds = target, max(0.0, float(seconds))
        self.ease, self.elapsed, self.done = EASINGS[easing], 0.0, False
        self.completed = Signal()
        self.goals = {}
        for name, value in goals.items():
            prop = target.properties().get(name)
            if prop is None or not isinstance(getattr(target, name),
                                              (int, float, Color, Vector2, Vector3, UDim2)):
                raise ValueError(f"{name!r} cannot be tweened")
            self.goals[name] = (getattr(target, name), prop.check(value))

    def advance(self, dt):
        """Move on by dt seconds. True when finished."""
        self.elapsed += dt
        if self.target._destroyed:
            self.done = True
        else:
            t = 1.0 if self.elapsed >= self.seconds - 1e-9 else self.elapsed / self.seconds
            for name, (start, goal) in self.goals.items():
                setattr(self.target, name, _mix(start, goal, self.ease(t)))
            self.done = t >= 1.0
        return self.done

    def cancel(self):
        self.done = True

    def __await__(self):
        if not self.done:
            yield self
