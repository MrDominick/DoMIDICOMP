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


@dataclass(frozen=True)
class PresetSuggestion:
    preset: SFPreset
    reason: str


def suggest_preset(track, presets, source_path=None):
    """Recommend by sound identity, then compatible instrument family.

    A new custom SoundFont may assign completely different program numbers.
    Named timbres outrank numeric hints from a different file; reopening the
    same file preserves the selected slot. Percussion banks are kept separate.
    """
    from instruments import normalized
    from sound_identity import sound_name_program, track_sound_program, instrument_group, related_group
    if not presets:
        raise ValueError("No hay instrumentos utilizables en esta SoundFont.")
    current_sf = bool(track.soundfont_path)
    drum = track.sf2_bank == 128 if current_sf else track.program == -1
    program = track_sound_program(track)
    # A previous custom melodic bank has no guarantee of GM numbering.
    if program is None or (program == -1 and not drum):
        program = track.program if track.program != -1 else None
    coords = []
    if current_sf:
        coords.append((track.sf2_bank, track.sf2_preset))
        if source_path is not None and Path(source_path).resolve() == Path(track.soundfont_path).resolve():
            for preset in presets:
                if (preset.bank, preset.program) == coords[0]:
                    return PresetSuggestion(preset, "Preset actual")
    if drum:
        coords.append((128, track.drum_kit))
    elif program is not None:
        if track.midi_bank and not current_sf:
            coords.extend((b, program) for b in (track.midi_bank, track.midi_bank >> 7)
                          if b and b != 128)
        coords.append((0, program))
    preferred_name = normalized(track.sf2_name) if current_sf else ''
    relevant = [p for p in presets if (p.bank == 128) == drum]
    pool = relevant or list(presets)

    def coordinates(p):
        key = (p.bank, p.program)
        return coords.index(key) if key in coords else len(coords)+1

    def score(p):
        matching_type = (p.bank == 128) == drum
        pos = coordinates(p)
        hint = pos <= len(coords)
        name = normalized(p.name)
        named = sound_name_program(p.name)
        if not matching_type:
            return 9, "Sin coincidencia de tipo; revisa el preset"
        if preferred_name and name == preferred_name:
            return 0, "Mismo nombre de preset"
        if drum:
            if hint:
                return 1, "Mismo número de kit"
            if p.program == 0:
                return 3, "Kit de percusión estándar"
            return 4, "Kit de percusión alternativo"
        if program is not None:
            if named == program:
                return 1, "Coincidencia de instrumento por nombre"
            if hint and (named is None or instrument_group(named) == instrument_group(program)):
                return 2, "Coincidencia por banco y programa"
            if named is not None and named != -1:
                if instrument_group(named) == instrument_group(program):
                    return 3, "Instrumento de la misma familia"
                if related_group(named) == related_group(program):
                    return 4, "Instrumento de una familia relacionada"
            if named is None and p.bank == 0:
                if instrument_group(p.program) == instrument_group(program):
                    return 5, "Familia probable por número GM"
                if related_group(p.program) == related_group(program):
                    return 6, "Familia relacionada probable por número GM"
        return 8, "Sin coincidencia fiable; revisa el preset"

    def sort_key(p):
        tier, _ = score(p)
        distance = abs(p.program - program) if program is not None and program >= 0 and tier < 8 else 0
        # Explicit slots retain precedence if the instrument identity agrees.
        return (tier, coordinates(p), p.bank != (128 if drum else 0),
                distance, p.bank, p.program, p.name.casefold())

    chosen = min(pool, key=sort_key)
    return PresetSuggestion(chosen, score(chosen)[1])


def suggested_preset(track, presets, source_path=None):
    """Compatibility API: return just the recommended instrument."""
    return suggest_preset(track, presets, source_path).preset
