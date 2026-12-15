"""Musical scale helpers used by Smart View and pitch snapping.

Pitch convention follows MIDI: C4 = 60. Scale settings are track-level; individual
notes can be corrected independently with snap_pitch().
"""
from __future__ import annotations

PITCH_CLASSES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
SCALE_INTERVALS = {
    "Chromatic": tuple(range(12)),
    "Major": (0, 2, 4, 5, 7, 9, 11),
    "Natural Minor": (0, 2, 3, 5, 7, 8, 10),
    "Harmonic Minor": (0, 2, 3, 5, 7, 8, 11),
    "Melodic Minor": (0, 2, 3, 5, 7, 9, 11),
    "Major Pentatonic": (0, 2, 4, 7, 9),
    "Minor Pentatonic": (0, 3, 5, 7, 10),
    "Blues": (0, 3, 5, 6, 7, 10),
    "Dorian": (0, 2, 3, 5, 7, 9, 10),
    "Phrygian": (0, 1, 3, 5, 7, 8, 10),
    "Lydian": (0, 2, 4, 6, 7, 9, 11),
    "Mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "Locrian": (0, 1, 3, 5, 6, 8, 10),
    "Whole Tone": (0, 2, 4, 6, 8, 10),
    "Diminished": (0, 2, 3, 5, 6, 8, 9, 11),
}
SCALE_NAMES = tuple(SCALE_INTERVALS)
SCALE_LABELS = {
    "Chromatic": "Cromática",
    "Major": "Mayor",
    "Natural Minor": "Menor natural",
    "Harmonic Minor": "Menor armónica",
    "Melodic Minor": "Menor melódica",
    "Major Pentatonic": "Pentatónica mayor",
    "Minor Pentatonic": "Pentatónica menor",
    "Blues": "Blues",
    "Dorian": "Dórica",
    "Phrygian": "Frigia",
    "Lydian": "Lidia",
    "Mixolydian": "Mixolidia",
    "Locrian": "Locria",
    "Whole Tone": "Tonos enteros",
    "Diminished": "Disminuida",
}
DISPLAY_SCALE_NAMES = tuple(SCALE_LABELS[name] for name in SCALE_NAMES)
DISPLAY_TO_SCALE = {label: name for name, label in SCALE_LABELS.items()}


def allowed_pitch_classes(root: int, scale_type: str) -> frozenset[int]:
    if not 0 <= int(root) <= 11:
        raise ValueError("La tónica debe estar entre C y B.")
    if scale_type not in SCALE_INTERVALS:
        raise ValueError(f"Escala no reconocida: {scale_type}")
    return frozenset((int(root) + interval) % 12 for interval in SCALE_INTERVALS[scale_type])


def is_pitch_in_scale(pitch: int, root: int, scale_type: str) -> bool:
    return int(pitch) % 12 in allowed_pitch_classes(root, scale_type)


def snap_pitch(pitch: int, root: int, scale_type: str, minimum: int = 0, maximum: int = 127) -> int:
    """Return the nearest MIDI pitch in the requested scale; ties go downward."""
    pitch = max(minimum, min(maximum, int(pitch)))
    allowed = allowed_pitch_classes(root, scale_type)
    if pitch % 12 in allowed:
        return pitch
    candidates = [p for p in range(max(minimum, pitch - 6), min(maximum, pitch + 6) + 1)
                  if p % 12 in allowed]
    if not candidates:
        return pitch
    return min(candidates, key=lambda p: (abs(p - pitch), p))
