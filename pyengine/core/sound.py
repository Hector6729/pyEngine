"""Sounds. The running program supplies the backend; without one, play does nothing."""

from .instance import Instance
from .property import Property


class Sound(Instance):
    """Inside a Part or Sprite, it is heard from the side that is on, in stereo."""

    file = Property(str, "")  # .wav, .mp3 or .ogg in the assets folder
    volume = Property(float, 0.8)
    speed = Property(float, 1.0)  # 2 is twice as fast
    range = Property(float, 0.0)  # fades out this far from its Part; 0: as loud everywhere (3D)
    looped = Property(bool, False)
    autoplay = Property(bool, False)
    backend = None

    def play(self):
        if Sound.backend is not None:
            Sound.backend.play(self)

    @property
    def playing(self):
        return Sound.backend is not None and Sound.backend.is_playing(self)

    def stop(self):
        if Sound.backend is not None:
            Sound.backend.stop(self)
