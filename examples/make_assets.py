"""Writes the example sounds and model. They are generated here, so they are ours."""

import base64
import json
import math
import random
import struct
import wave
from pathlib import Path


def tone(path, notes, rate=22050):
    """Short beeps: notes is [(frequency in Hz, seconds)]."""
    samples = bytearray()
    for frequency, seconds in notes:
        count = int(rate * seconds)
        for n in range(count):
            fade = min(1.0, n / 200, (count - n) / 600)
            samples += struct.pack("<h", int(9000 * fade * math.sin(math.tau * frequency * n / rate)))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(bytes(samples))


def noise(path, seconds, softness=1, rate=22050, seed=7):
    """A burst of noise that dies away, such as a shot. A higher softness sounds duller."""
    random.seed(seed)
    samples, level = bytearray(), 0.0
    count = int(rate * seconds)
    for n in range(count):
        level += (random.uniform(-1, 1) - level) / softness
        samples += struct.pack("<h", int(14000 * level * (1 - n / count) ** 3))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", ""))
        out.writeframes(bytes(samples))


def gem(path):
    """An eight-sided gem as a self-contained .gltf file."""
    top, bottom = (0, 1, 0), (0, -1, 0)
    ring = [(1, 0, 0), (0, 0, -1), (-1, 0, 0), (0, 0, 1)]
    points = []
    for index in range(4):
        a, b = ring[index], ring[(index + 1) % 4]
        points += [a, b, top, b, a, bottom]
    data = b"".join(struct.pack("<3f", *p) for p in points)
    document = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": 0}]}],
        "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [0.6, 0.3, 0.9, 1]}}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(points),
                       "type": "VEC3"}],
        "bufferViews": [{"buffer": 0, "byteLength": len(data)}],
        "buffers": [{"byteLength": len(data), "uri": "data:application/octet-stream;base64,"
                     + base64.b64encode(data).decode()}],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")


def sounds(folder):
    tone(folder / "coin.wav", [(988, 0.07), (1319, 0.16)])
    tone(folder / "jump.wav", [(330, 0.05), (494, 0.07)])
    tone(folder / "win.wav", [(523, 0.12), (659, 0.12), (784, 0.12), (1047, 0.3)])
    tone(folder / "fail.wav", [(294, 0.12), (196, 0.25)])
