"""The optional C parts. Build them with: python3 -m pyengine.native.build
Without them, or with PYENGINE_PURE=1, the Python versions are used."""

import ctypes
import os
from array import array
from pathlib import Path

SOURCE = Path(__file__).with_name("physics3d.c")
LIBRARY = Path(__file__).with_name("_physics3d.so")


def _view(kind, data):
    return (kind * len(data)).from_buffer(data)


def solve3d():
    """The C version of physics3d.solve, or None if it is not built."""
    if os.environ.get("PYENGINE_PURE") or not LIBRARY.is_file():
        return None
    if SOURCE.is_file() and SOURCE.stat().st_mtime > LIBRARY.stat().st_mtime:
        print("The C physics is out of date; run: python3 -m pyengine.native.build")
        return None
    try:
        library = ctypes.CDLL(str(LIBRARY))
    except OSError as error:  # for example, built on a different kind of computer
        print(f"The C physics could not be loaded: {error}")
        return None
    real, whole = ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int)
    library.solve.argtypes = [real, real, real, whole, whole, real, whole, ctypes.c_int, real,
                              ctypes.c_double, whole, ctypes.c_int]
    library.find_touching.argtypes = [real, real, whole, ctypes.c_int, whole, ctypes.c_int]

    def solve(pos, size, velocity, flags, ground, ground_at, gravity, dt):
        count = len(flags)
        grounded = array("i", [0]) * count
        pairs = array("i", [0]) * (count * 16)
        real3, whole1 = ctypes.c_double, ctypes.c_int
        found = library.solve(
            _view(real3, pos), _view(real3, size), _view(real3, velocity), _view(whole1, flags),
            _view(whole1, ground), _view(real3, ground_at), _view(whole1, grounded), count,
            (real3 * 3)(*gravity), dt, _view(whole1, pairs), len(pairs) // 2)
        if found > len(pairs) // 2:  # a big pile-up: ask again with enough room
            pairs = array("i", [0]) * (found * 2)
            found = library.find_touching(_view(real3, pos), _view(real3, size),
                                          _view(whole1, flags), count, _view(whole1, pairs),
                                          len(pairs) // 2)
        if found < 0:
            raise MemoryError("the physics solver ran out of memory")
        return grounded, {(pairs[n * 2], pairs[n * 2 + 1]) for n in range(found)}

    return solve
