import math
import struct
import wave
from array import array

from pyengine.core import Part, Sound, Sprite, Vector2, Vector3
from pyengine.runtime import hearing


def sound_at(x, y=10.0):
    part = Part(position=Vector3(x, y, 0))
    return Sound(parent=part), part


def side(x, y=10.0, right=(1, 0, 0)):
    sound, part = sound_at(x, y)  # keep the part alive
    return hearing.pan(sound, (0, 0, 0), right)


def test_a_part_is_heard_from_its_side():
    assert side(0) == 0 and side(-10) < -0.5 < 0.5 < side(10)
    assert side(10, right=(-1, 0, 0)) < -0.5  # turned around, it is on the other side
    left, right = hearing.gains(side(-10))
    assert left == 1 and right < 0.5
    assert hearing.gains(0) == (1, 1)


def test_very_close_sounds_stay_near_the_middle():
    assert abs(side(0.5, 0)) < 0.2


def test_a_sound_with_no_place_is_in_the_middle():
    assert hearing.pan(Sound(), (0, 0, 0), (1, 0, 0)) == 0


def test_a_sprite_is_heard_from_its_side_in_2d():
    sprite = Sprite(position=Vector2(-200, 0))
    assert hearing.pan(Sound(parent=sprite), (0, 0, 0), (1, 0, 0), 400) == -0.5


def test_mixing_turns_each_side_down_by_itself():
    samples = array("h", [1000, 2000] * 4)
    piece, at = hearing.mix(samples, 0, 3, 1.0, 0.5)
    assert list(piece) == [1000, 1000] * 3 and at == 3
    piece, at = hearing.mix(samples, at, 3, 1.0, 1.0)
    assert list(piece) == [1000, 2000] and at == 4  # the end
    assert not len(hearing.mix(samples, at, 3, 1, 1)[0])


def test_mixing_loops_and_changes_speed():
    samples = array("h", [1, -1, 2, -2, 3, -3, 4, -4])
    piece, at = hearing.mix(samples, 3, 3, 1, 1, loop=True)
    assert list(piece) == [4, -4, 1, -1, 2, -2] and at == 2
    piece, at = hearing.mix(samples, 0, 10, 1, 1, speed=2.0)
    assert list(piece) == [1, -1, 3, -3] and at == 4


def test_a_sound_file_is_decoded_to_stereo_samples(tmp_path):
    from PySide6.QtCore import QCoreApplication, QElapsedTimer
    from PySide6.QtWidgets import QApplication

    from pyengine.runtime.audio import RATE, Decoded

    app = QApplication.instance() or QApplication([])
    with wave.open(str(tmp_path / "beep.wav"), "wb") as file:  # mono, half the rate
        file.setparams((1, 2, RATE // 2, 0, "NONE", ""))
        file.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 5)))
                                  for i in range(RATE // 4)))
    failed = []
    decoded = Decoded(tmp_path / "beep.wav", failed.append)
    clock = QElapsedTimer()
    clock.start()
    while not decoded.ready and not failed and clock.elapsed() < 10000:
        QCoreApplication.processEvents()
    assert not failed and decoded.ready and app
    assert abs(len(decoded.samples) // 2 - RATE // 2) < RATE // 100  # half a second
    assert max(decoded.samples) > 4000
    decoded.decoder.deleteLater()
