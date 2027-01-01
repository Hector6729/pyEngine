"""Plays Sound objects with Qt Multimedia.

A sound inside a Part or Sprite is heard from its side: Qt's player cannot do that, so such a
sound is decoded and mixed here."""

from array import array
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtMultimedia import (QAudioDecoder, QAudioFormat, QAudioOutput, QAudioSink,
                                  QMediaDevices, QMediaPlayer, QtAudio)

from pyengine.core import Sound

from . import hearing

RATE = 48000


def _format():
    wanted = QAudioFormat()
    wanted.setSampleRate(RATE)
    wanted.setChannelCount(2)
    wanted.setSampleFormat(QAudioFormat.Int16)
    return wanted


class Decoded:
    """A sound file as 16-bit stereo samples, read in the background."""

    def __init__(self, path, failed):
        self.samples, self.ready = array("h"), False
        self.decoder = QAudioDecoder()
        self.decoder.setAudioFormat(_format())
        self.decoder.setSource(QUrl.fromLocalFile(str(path)))
        self.decoder.bufferReady.connect(self._read)
        self.decoder.finished.connect(self._done)
        self.decoder.error.connect(lambda *_: failed(self.decoder.errorString()))
        self.decoder.start()

    def _read(self):
        while self.decoder.bufferAvailable():
            buffer = self.decoder.read()
            self.samples.frombytes(bytes(buffer.constData())[:buffer.byteCount()])

    def _done(self):
        self._read()
        self.ready = True


class Placed:
    """One playing sound that has a side."""

    def __init__(self, device, decoded):
        self.decoded, self.at, self.playing = decoded, 0.0, False
        self.sink = QAudioSink(device, _format())
        self.sink.setBufferSize(RATE * 4 // 10)  # a tenth of a second
        self.output = None
        self.left = self.right = self.volume = 1.0

    def play(self):
        self.at, self.playing = 0.0, True
        if self.output is None:
            self.output = self.sink.start()

    def pump(self, speed, loop):
        """Give the sound card as much as it has room for."""
        if not self.playing or self.output is None or not self.decoded.ready:
            return
        frames = self.sink.bytesFree() // 4
        if frames > 0:
            piece, self.at = hearing.mix(self.decoded.samples, self.at, frames, self.left,
                                         self.right, speed, loop)
            if len(piece):
                self.output.write(piece.tobytes())
            elif self.sink.state() == QtAudio.State.IdleState:  # all of it has been heard
                self.playing = False

    def stop(self):
        """Only stop feeding it: at most a tenth of a second is still heard. The stream stays
        open, as opening and closing them in the middle of a game is best avoided."""
        self.playing = False

    def close(self):
        self.stop()
        if self.output is not None:
            self.sink.reset()
            self.output = None
        self.sink.deleteLater()


class Audio:
    def __init__(self, assets, log=print):
        self.assets = Path(assets).resolve() if assets else None
        self.log = log
        self.players = {}  # Sound -> (player, output)
        self.placed = {}  # Sound -> Placed, for sounds that have a side
        self._free = []  # Placed whose sound is gone, to use again
        self._decoded = {}  # path -> Decoded
        self._silent = False
        self.ears, self.right, self.wide = None, (1.0, 0.0, 0.0), 0.0
        self._pump = None

    def _file(self, sound):
        """The sound's file, or None after saying why it cannot be played."""
        path = (self.assets / sound.file).resolve() if self.assets and sound.file else None
        if path is None or not path.is_relative_to(self.assets) or not path.is_file():
            self.log(f"Error: sound {sound.name!r}: no file {sound.file!r} in the assets folder")
            return None
        if not QMediaDevices.audioOutputs():  # Qt's player can freeze with nowhere to play
            if not self._silent:
                self._silent = True
                self.log("No audio device found: sounds are off.")
            return None
        return path

    def _player(self, path, sound):
        if sound not in self.players:
            player, output = QMediaPlayer(), QAudioOutput()
            player.setAudioOutput(output)
            self.players[sound] = (player, output)
        player, output = self.players[sound]
        url = QUrl.fromLocalFile(str(path))
        if player.source() != url:
            player.setSource(url)
        output.setVolume(self._loud(sound))
        player.setPlaybackRate(max(0.1, min(4.0, sound.speed)))
        player.setLoops(QMediaPlayer.Infinite if sound.looped else 1)
        return player

    def play(self, sound):
        path = self._file(sound)
        if path is None:
            return
        if hearing.place(sound) is not None and self._play_placed(path, sound):
            return
        player = self._player(path, sound)
        player.stop()  # start again from the beginning
        player.play()

    def _play_placed(self, path, sound):
        device = QMediaDevices.defaultAudioOutput()
        if not device.isFormatSupported(_format()):  # no stereo here: play it plainly
            return False
        if path not in self._decoded:
            self._decoded[path] = Decoded(path, lambda why: self.log(
                f"Error: sound {sound.name!r}: {why}"))
        placed = self.placed.get(sound)
        if placed is None:
            placed = self._free.pop() if self._free else Placed(device, self._decoded[path])
            self.placed[sound] = placed
        placed.decoded = self._decoded[path]
        self._mix(sound, placed)
        placed.play()
        if self._pump is None:
            self._pump = QTimer()
            self._pump.timeout.connect(self._feed)
            self._pump.start(15)
        return True

    def _feed(self):
        for sound, placed in list(self.placed.items()):
            if sound._destroyed:  # its stream is kept for the next sound
                placed.stop()
                self._free.append(self.placed.pop(sound))
            elif placed.playing:
                self._mix(sound, placed)
                placed.pump(max(0.1, min(4.0, sound.speed)), sound.looped)

    def _mix(self, sound, placed):
        volume = self._loud(sound)
        side = hearing.pan(sound, self.ears, self.right, self.wide)
        placed.left, placed.right = (volume * gain for gain in hearing.gains(side))

    def _loud(self, sound):
        return hearing.loudness(sound, self.ears)

    def hear(self, ears, right=(1.0, 0.0, 0.0), wide=0.0):
        """Where the listener is now and which way is to their right."""
        self.ears, self.right, self.wide = ears, right, wide
        for sound, (_, output) in self.players.items():
            if sound.range > 0 and abs(output.volume() - self._loud(sound)) > 0.01:
                output.setVolume(self._loud(sound))

    def is_playing(self, sound):
        if sound in self.placed:
            return self.placed[sound].playing
        return sound in self.players and \
            self.players[sound][0].playbackState() == QMediaPlayer.PlayingState

    def stop(self, sound):
        if sound in self.placed:
            self.placed[sound].stop()
        if sound in self.players:
            self.players[sound][0].stop()

    def close(self):
        if self._pump is not None:
            self._pump.stop()
            self._pump.deleteLater()
            self._pump = None
        for placed in (*self.placed.values(), *self._free):
            placed.close()
        self.placed.clear()
        self._free.clear()
        for decoded in self._decoded.values():
            decoded.decoder.stop()
            decoded.decoder.deleteLater()
        self._decoded.clear()
        for player, output in self.players.values():
            player.stop()
            player.setSource(QUrl())  # release the file and its decoder threads
            player.deleteLater()
            output.deleteLater()
        self.players.clear()
