import io
import logging
import math
import sys
import wave
from functools import lru_cache
from threading import Thread
from tkinter import Misc
from typing import Literal

if sys.platform == "win32":
    import winsound


ScanSound = Literal["success", "warning", "error"]
_NOTES: dict[ScanSound, tuple[int, ...]] = {
    "success": (1047, 1568),
    "warning": (740, 740, 740),
    "error": (440, 294),
}


@lru_cache(maxsize=3)
def _sound_data(sound: ScanSound) -> bytes:
    sample_rate = 22050
    note_samples = int(sample_rate * 0.13)
    samples = bytearray()
    for frequency in _NOTES[sound]:
        for index in range(note_samples):
            time = index / sample_rate
            envelope = min(index / 100, 1) * (1 - index / note_samples) ** 2
            tone = math.sin(2 * math.pi * frequency * time)
            if sound == "success":
                tone = (tone + 0.35 * math.sin(2 * math.pi * frequency * 2.7 * time)) / 1.35
            sample = int(18000 * envelope * tone)
            samples.extend(sample.to_bytes(2, "little", signed=True))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(samples)
    return buffer.getvalue()


def play_scan_sound(parent: Misc, sound: ScanSound) -> None:
    if sys.platform != "win32":
        bell_count = {"success": 1, "warning": 3, "error": 2}[sound]
        for index in range(bell_count):
            parent.after(index * 180, parent.bell)
        return

    def play() -> None:
        try:
            winsound.PlaySound(_sound_data(sound), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except RuntimeError:
            logging.exception("Nem sikerült lejátszani a beolvasási hangot.")

    Thread(target=play, daemon=True).start()
