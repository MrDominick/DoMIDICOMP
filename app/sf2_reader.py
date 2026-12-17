"""Read SoundFont 2 preset lists without third-party Python packages.

The lightweight RIFF reader does not decode samples. FluidSynth does the synthesis.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct


@dataclass(frozen=True)
class SFPreset:
    bank: int
    program: int
    name: str

    @property
    def display(self) -> str:
        return f"{self.bank:03d}:{self.program:03d}  {self.name}"


def _chunks(fp, start: int, end: int):
    """Iterate chunk offsets, validating all declared sizes against the parent."""
    pos = start
    while pos + 8 <= end:
        fp.seek(pos)
        head = fp.read(8)
        if len(head) != 8:
            raise ValueError("Archivo SoundFont truncado.")
        tag, size = struct.unpack("<4sI", head)
        nextpos = pos + 8 + size + (size & 1)
        if nextpos > end:
            raise ValueError("El archivo SF2 contiene un bloque incompleto.")
        yield tag, pos + 8, size
        pos = nextpos


def read_presets(path: str | Path) -> list[SFPreset]:
    """Extract bank/program/name from pdta/phdr of an .sf2 or .sf3 file."""
    file = Path(path)
    with file.open("rb") as fp:
        size = fp.seek(0, 2)
        if size < 12:
            raise ValueError("El archivo es demasiado pequeño para ser una SoundFont.")
        fp.seek(0)
        head = fp.read(12)
        if head[:4] != b"RIFF" or head[8:12] != b"sfbk":
            raise ValueError("No es una SoundFont SF2/SF3 válida (RIFF/sfbk).")
        riff_size, = struct.unpack_from("<I", head, 4)
        if riff_size + 8 > size:
            raise ValueError("La cabecera SoundFont anuncia datos incompletos.")
        for tag, offset, length in _chunks(fp, 12, riff_size + 8):
            if tag != b"LIST" or length < 4:
                continue
            fp.seek(offset)
            kind = fp.read(4)
            if kind != b"pdta":
                continue
            for subtag, start, sublen in _chunks(fp, offset + 4, offset + length):
                if subtag != b"phdr":
                    continue
                if sublen < 76 or sublen % 38:
                    raise ValueError("La lista de presets de esta SoundFont está dañada.")
                presets = []
                fp.seek(start)
                for _ in range(sublen // 38 - 1):  # final entry is EOP sentinel
                    entry = fp.read(38)
                    if len(entry) != 38:
                        raise ValueError("Preset SoundFont incompleto.")
                    raw_name = entry[:20].split(b"\0", 1)[0]
                    try:
                        name = raw_name.decode("utf-8")
                    except UnicodeDecodeError:
                        name = raw_name.decode("cp1252", "replace")
                    name = " ".join(name.split())
                    program, bank = struct.unpack_from("<HH", entry, 20)
                    if program <= 127 and bank <= 16383:
                        presets.append(SFPreset(bank, program, name or f"Preset {program}"))
                return sorted(presets, key=lambda p: (p.bank, p.program, p.name.casefold()))
        raise ValueError("No se encontró una lista de presets válida en la SoundFont.")


def suggested_preset(track, presets):
    """Offer the saved sound, then the MIDI program, then a compatible family."""
    if not presets:
        raise ValueError("No hay instrumentos utilizables en esta SoundFont.")
    drums = track.program == -1
    bank, program = (128, track.drum_kit) if drums else (0, track.program)
    options = []
    if track.soundfont_path:
        options.append((track.sf2_bank, track.sf2_preset))
    if track.midi_bank and not drums:
        options.extend((b, program) for b in (track.midi_bank, track.midi_bank >> 7) if b and b != 128)
    options.append((bank, program))
    for coordinates in options:
        for preset in presets:
            if (preset.bank, preset.program) == coordinates:
                return preset
    return next((p for p in presets if p.bank == bank), presets[0])
