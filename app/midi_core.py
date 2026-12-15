"""Model and Standard MIDI File reader/writer for MIDI Composer.

Only Python's standard library is required. Internal timing: 480 ticks/quarter.
MIDI import retains note pitches, starts, lengths, channels and first tempo/meter;
complex tempo and instrument changes are not retained in this initial editor.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from collections import defaultdict, deque
import json
import re
import struct
from pathlib import Path

PPQ = 480
PALETTE = ["#4478d7", "#42c76a", "#d9b746", "#a075d4", "#e27475", "#35b8bb", "#e29145", "#a56c95"]
# name, zero-based GM program (-1 = percussion), pixel asset
PRESETS = [
    ("Piano", 0, "piano"),
    ("Guitarra", 24, "guitar"),
    ("Bajo", 32, "bass"),
    ("Cuerdas", 48, "strings"),
    ("Violín", 40, "violin"),
    ("Arpa", 46, "harp"),
    ("Banjo", 105, "banjo"),
    ("Metales", 61, "brass"),
    ("Trompeta", 56, "trumpet"),
    ("Trombón", 57, "trombone"),
    ("Saxofón", 65, "saxophone"),
    ("Flauta", 73, "flute"),
    ("Acordeón", 21, "accordion"),
    ("Sintetizador", 80, "synth"),
    ("Timbales", 47, "timpani"),
    ("Percusión", -1, "drums"),
]


def next_track_name(name, tracks):
    """Use a stable base and numeric suffix; also handle legacy '(nueva)' chains."""
    base = re.sub(r'(?:\s*\((?:nueva|\d+)\))+$', '', name.strip(), flags=re.IGNORECASE).strip() or 'Piano'
    names = {t.name.strip().casefold() for t in tracks}
    highest = 0
    for existing in names:
        if existing == base.casefold():
            highest = max(highest, 1)
        match = re.fullmatch(re.escape(base.casefold()) + r' \((\d+)\)', existing)
        if match:
            highest = max(highest, int(match.group(1)))
        elif re.fullmatch(re.escape(base.casefold()) + r'(?:\s*\((?:nueva|\d+)\))+', existing):
            suffixes = re.findall(r'\((nueva|\d+)\)', existing[len(base.casefold()):])
            count = 1
            for suffix in suffixes:
                count = count + 1 if suffix == 'nueva' else max(count, int(suffix))
            highest = max(highest, count)
    if not highest:
        return base
    number = max(2, highest + 1)
    while f'{base} ({number})'.casefold() in names:
        number += 1
    return f'{base} ({number})'

@dataclass
class Note:
    id: int
    start: int
    length: int
    pitch: int
    velocity: int = 95

@dataclass
class Track:
    id: int
    name: str
    program: int = 0
    channel: int = 0
    color: str = PALETTE[0]
    notes: list[Note] = field(default_factory=list)
    # SoundFonts are editor-specific. A standard MIDI file cannot embed a .sf2.
    soundfont_path: str = ""
    sf2_bank: int = 0
    sf2_preset: int = 0
    # Independently editable mixer parameters for this track (not the GM instrument).
    volume: int = 100             # MIDI CC7 (0..127)
    pan: int = 64                 # MIDI CC10 (0=left, 64=center, 127=right)
    reverb: int = 0              # MIDI CC91 send (0..127)
    mute: bool = False
    solo: bool = False
    delay_division: str = "Off"  # MIDI-note echo; NOT post-FX audio delay
    delay_mix: int = 0           # 0..100 % velocity of first echo
    delay_feedback: int = 40     # 0..85 % decay between echoes
    # Track-local Smart Scale / Smart View settings (editor-only; not MIDI SMF).
    scale_root: int = 0          # MIDI pitch class: 0=C ... 11=B
    scale_type: str = "Chromatic"
    smart_view: bool = False     # highlight in-scale rows in both editors
    snap_to_scale: bool = False # snap newly placed/moved notes to the scale

@dataclass
class Project:
    bpm: int = 120
    numerator: int = 4
    denominator: int = 4
    tracks: list[Track] = field(default_factory=list)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("El proyecto no es válido.")
        tracks = []
        used_note_ids = set()
        for i, raw_track in enumerate(data.get("tracks", [])):
            notes = []
            for n in raw_track.get("notes", []):
                note = Note(id=int(n["id"]), start=int(n["start"]), length=int(n["length"]),
                            pitch=int(n["pitch"]), velocity=int(n.get("velocity", 95)))
                if note.id in used_note_ids or not (0 <= note.pitch <= 127 and
                      1 <= note.velocity <= 127 and note.length > 0 and note.start >= 0):
                    raise ValueError("Una nota del proyecto contiene datos no válidos.")
                used_note_ids.add(note.id)
                notes.append(note)
            track = Track(id=int(raw_track["id"]), name=str(raw_track.get("name", f"Pista {i+1}")),
                          program=int(raw_track.get("program", 0)), channel=int(raw_track.get("channel", 0)),
                          color=str(raw_track.get("color", PALETTE[i % len(PALETTE)])), notes=notes,
                          soundfont_path=str(raw_track.get("soundfont_path", "")),
                          sf2_bank=int(raw_track.get("sf2_bank", 0)),
                          sf2_preset=int(raw_track.get("sf2_preset", 0)),
                          volume=int(raw_track.get("volume", 100)),
                          pan=int(raw_track.get("pan", 64)),
                          reverb=int(raw_track.get("reverb", 0)),
                          mute=bool(raw_track.get("mute", False)),
                          solo=bool(raw_track.get("solo", False)),
                          delay_division=str(raw_track.get("delay_division", "Off")),
                          delay_mix=int(raw_track.get("delay_mix", 0)),
                          delay_feedback=int(raw_track.get("delay_feedback", 40)),
                          scale_root=int(raw_track.get("scale_root", 0)),
                          scale_type=str(raw_track.get("scale_type", "Chromatic")),
                          smart_view=bool(raw_track.get("smart_view", False)),
                          snap_to_scale=bool(raw_track.get("snap_to_scale", False)))
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", track.color):
                track.color = PALETTE[i % len(PALETTE)]
            from music_scales import SCALE_NAMES
            if not (0 <= track.scale_root <= 11 and track.scale_type in SCALE_NAMES):
                raise ValueError("La configuración de escala de una pista no es válida.")
            if not (0 <= track.sf2_bank <= 16383 and 0 <= track.sf2_preset <= 127):
                raise ValueError("Banco o preset SoundFont inválido.")
            if not (0 <= track.volume <= 127 and 0 <= track.pan <= 127 and
                    0 <= track.reverb <= 127 and 0 <= track.delay_mix <= 100 and
                    0 <= track.delay_feedback <= 85 and
                    track.delay_division in ("Off", "1/16", "1/8", "1/4", "1/2")):
                raise ValueError("Un control del mezclador contiene datos no válidos.")
            if not (track.program in range(-1, 128) and track.channel in range(16)):
                raise ValueError("Instrumento o canal MIDI inválido.")
            tracks.append(track)
        if len({t.id for t in tracks}) != len(tracks):
            raise ValueError("Hay identificadores de pistas duplicados.")
        project = cls(bpm=int(data.get("bpm", 120)), numerator=int(data.get("numerator", 4)),
                      denominator=int(data.get("denominator", 4)), tracks=tracks)
        if not (20 <= project.bpm <= 300 and 1 <= project.numerator <= 32 and
                project.denominator in (1, 2, 4, 8, 16, 32)):
            raise ValueError("Tempo o compás inválidos.")
        return project


def save_project(path: str, project: Project):
    """Store relative SF paths where possible for more portable .mcp projects."""
    import os
    base = Path(path).resolve().parent
    payload = project.to_dict()
    for t in payload["tracks"]:
        font = t.get("soundfont_path", "")
        if font:
            original = Path(font).expanduser()
            if original.is_absolute():
                try:
                    t["soundfont_path"] = os.path.relpath(str(original), str(base))
                except ValueError:  # Different drive on Windows: keep absolute path.
                    t["soundfont_path"] = str(original)
    Path(path).write_text(json.dumps({"format": "midi-composer-project", "version": 4,
                                      **payload}, ensure_ascii=False, indent=2), encoding="utf-8")


def load_project(path: str) -> Project:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if raw.get("format") != "midi-composer-project":
        raise ValueError("No es un proyecto de MIDI Composer.")
    project = Project.from_dict(raw)
    base = Path(path).resolve().parent
    for t in project.tracks:
        if t.soundfont_path:
            font = Path(t.soundfont_path).expanduser()
            t.soundfont_path = str(font if font.is_absolute() else (base / font).resolve())
    return project


def vlq_encode(num: int) -> bytes:
    if num < 0:
        raise ValueError("Negative delta time")
    data = [num & 0x7F]
    num >>= 7
    while num:
        data.insert(0, 0x80 | (num & 0x7F))
        num >>= 7
    return bytes(data)


def vlq_decode(buf: bytes, pos: int) -> tuple[int, int]:
    value = 0
    for _ in range(4):
        if pos >= len(buf):
            raise ValueError("Archivo MIDI incompleto (VLQ).")
        b = buf[pos]
        pos += 1
        value = (value << 7) | (b & 0x7F)
        if not b & 0x80:
            return value, pos
    raise ValueError("Delta MIDI fuera de rango.")


def chunk(tag: bytes, data: bytes) -> bytes:
    return tag + struct.pack(">I", len(data)) + data


def midi_track_write(events):
    """Events as (absolute_tick, priority, raw_bytes), stable and delta encoded."""
    previous = 0
    data = bytearray()
    for tick, priority, msg in sorted(events, key=lambda e: (e[0], e[1])):
        tick = max(0, tick)
        data += vlq_encode(tick - previous) + msg
        previous = tick
    data += b"\x00\xFF\x2F\x00"
    return chunk(b"MTrk", bytes(data))


def export_midi(path: str, project: Project):
    tempo_us = round(60_000_000 / project.bpm)
    data = [
        (0, 0, b"\xFF\x51\x03" + tempo_us.to_bytes(3, "big")),
        (0, 1, bytes([0xFF, 0x58, 0x04, project.numerator, project.denominator.bit_length()-1, 24, 8])),
    ]
    streams = [midi_track_write(data)]
    for track in project.tracks:
        events = []
        name = track.name.encode("utf-8")[:127]
        events.append((0, 0, b"\xFF\x03" + vlq_encode(len(name)) + name))
        channel = 9 if track.program == -1 else track.channel
        if channel != 9:
            events.append((0, 1, bytes([0xC0 | channel, max(0, min(track.program, 127))])))
        # Store standard volume, pan and reverb-send controllers in MIDI.
        # Mute/solo and MIDI delay remain editor settings, saved in .mcp only.
        for controller, value in ((7, track.volume), (10, track.pan), (91, track.reverb)):
            events.append((0, 1, bytes([0xB0 | channel, controller, value])))
        for note in track.notes:
            if not (0 <= note.pitch <= 127 and note.length > 0):
                continue
            start = max(0, int(note.start))
            end = start + int(note.length)
            pitch = note.pitch
            velocity = max(1, min(note.velocity, 127))
            events.append((start, 3, bytes([0x90 | channel, pitch, velocity])))
            events.append((end, 2, bytes([0x80 | channel, pitch, 0])))
        streams.append(midi_track_write(events))
    header = chunk(b"MThd", struct.pack(">HHH", 1, len(streams), PPQ))
    Path(path).write_bytes(header + b"".join(streams))


def _read_chunk(buf, p):
    if p + 8 > len(buf):
        raise ValueError("Archivo MIDI truncado.")
    label = buf[p:p+4]
    size, = struct.unpack_from(">I", buf, p+4)
    p += 8
    if p + size > len(buf):
        raise ValueError("Archivo MIDI truncado.")
    return label, buf[p:p+size], p+size


def import_midi(path: str) -> Project:
    raw = Path(path).read_bytes()
    label, head, offset = _read_chunk(raw, 0)
    if label != b"MThd" or len(head) < 6:
        raise ValueError("No se encontró una cabecera MIDI válida.")
    fmt, ntracks, original_ppq = struct.unpack_from(">HHH", head)
    if fmt not in (0, 1) or original_ppq & 0x8000 or not original_ppq:
        raise ValueError("Solo se admiten archivos MIDI tipo 0/1 con división PPQ.")
    if ntracks > 1024:
        raise ValueError("El archivo MIDI contiene demasiadas pistas.")
    bpm = 120
    numerator, denominator = 4, 4
    tempo_found = meter_found = False
    groups = []
    for trk_idx in range(ntracks):
        label, buf, offset = _read_chunk(raw, offset)
        if label != b"MTrk":
            raise ValueError("Se esperaba una pista MIDI.")
        pos, abs_tick, running = 0, 0, None
        track_name = f"Pista {trk_idx+1}"
        program = {}
        channel_controls = defaultdict(dict)
        active = defaultdict(deque)
        per_channel_notes = defaultdict(list)
        while pos < len(buf):
            delta, pos = vlq_decode(buf, pos)
            abs_tick += delta
            if pos >= len(buf):
                raise ValueError("Evento MIDI incompleto.")
            first = buf[pos]
            if first & 0x80:
                status = first
                pos += 1
                if status < 0xF0:
                    running = status
                else:
                    running = None
            else:
                if running is None:
                    raise ValueError("Estado MIDI en ejecución inválido.")
                status = running
            if status == 0xFF:
                if pos >= len(buf):
                    raise ValueError("Metadato MIDI incompleto.")
                kind = buf[pos]; pos += 1
                length, pos = vlq_decode(buf, pos)
                if pos + length > len(buf):
                    raise ValueError("Metadato MIDI truncado.")
                payload = buf[pos:pos+length]; pos += length
                if kind == 0x03 and payload:
                    track_name = payload.decode("utf-8", errors="replace").strip() or track_name
                elif kind == 0x51 and len(payload) == 3 and not tempo_found:
                    us = int.from_bytes(payload, "big")
                    if us:
                        bpm = max(20, min(300, round(60_000_000 / us)))
                        tempo_found = True
                elif kind == 0x58 and len(payload) >= 2 and not meter_found:
                    num, power = payload[0], payload[1]
                    if 1 <= num <= 32 and power <= 5:
                        numerator, denominator = num, 2 ** power
                        meter_found = True
                if kind == 0x2F:
                    break
                continue
            if status in (0xF0, 0xF7):
                length, pos = vlq_decode(buf, pos)
                pos += length
                if pos > len(buf):
                    raise ValueError("Evento SysEx MIDI truncado.")
                continue
            if status >= 0xF0:
                ndata = {0xF1: 1, 0xF2: 2, 0xF3: 1, 0xF6: 0}.get(status)
                if ndata is None:
                    raise ValueError("Evento de sistema MIDI no compatible.")
                pos += ndata
                continue
            kind, ch = status & 0xF0, status & 0x0F
            ndata = 1 if kind in (0xC0, 0xD0) else 2
            if pos + ndata > len(buf):
                raise ValueError("Mensaje MIDI truncado.")
            a = buf[pos]
            b = buf[pos+1] if ndata == 2 else 0
            pos += ndata
            if kind == 0xC0:
                program.setdefault(ch, a)
            elif kind == 0xB0 and a in (7, 10, 91) and a not in channel_controls[ch]:
                channel_controls[ch][a] = b
            elif kind == 0x90 and b > 0:
                active[(ch, a)].append((abs_tick, b))
            elif kind == 0x80 or (kind == 0x90 and b == 0):
                queue = active[(ch, a)]
                if queue:
                    start_tick, vel = queue.popleft()
                    per_channel_notes[ch].append((start_tick, max(1, abs_tick-start_tick), a, vel))
        # Recover notes missing note-off using minimum duration.
        for (ch, pitch), queue in active.items():
            for start, vel in queue:
                per_channel_notes[ch].append((start, max(1, original_ppq // 4), pitch, vel))
        # Preserve EVERY source MIDI track in the mixer, even if it has no notes.
        # Type 0/MTrk may contain several channels: split them into separate
        # editable strips. Type 1 conductor/empty tracks also get a strip.
        channels = sorted(set(per_channel_notes) | set(program) | set(channel_controls))
        if not channels:
            groups.append((track_name, None, 0, [], {}))
        else:
            for ch in channels:
                groups.append((track_name, ch, -1 if ch == 9 else program.get(ch, 0),
                               per_channel_notes[ch], channel_controls[ch]))
    project = Project(bpm=bpm, numerator=numerator, denominator=denominator)
    last_id = 0
    # Keep silent conductor tracks away from channels already used in the file.
    reserved_channels = {ch for _, ch, _, _, _ in groups if ch is not None and ch != 9}
    for ix, (name, channel, program, records, ctrls) in enumerate(groups):
        # Conductor/meta-only tracks need a harmless placeholder channel. Their
        # empty tracks must not send program changes or MIDI controllers to it.
        used = {t.channel for t in project.tracks if t.channel != 9 and t.notes}
        if channel is None:
            channel = next((c for c in range(16) if c not in reserved_channels and c != 9), 0)
            reserved_channels.add(channel)
        elif channel != 9 and channel in used:
            unused = next((c for c in range(16) if c not in used and c != 9), None)
            if unused is not None:
                channel = unused
        track = Track(id=ix+1, name=name if len(groups) <= ntracks else f"{name} · Ch {channel+1}",
                      program=program, channel=channel, color=PALETTE[ix % len(PALETTE)],
                      volume=ctrls.get(7, 100), pan=ctrls.get(10, 64), reverb=ctrls.get(91, 0))
        for start, length, pitch, vel in records:
            last_id += 1
            track.notes.append(Note(id=last_id, start=round(start*PPQ/original_ppq),
                                    length=max(1, round(length*PPQ/original_ppq)),
                                    pitch=pitch, velocity=vel))
        project.tracks.append(track)
    if not project.tracks:
        project.tracks.append(Track(id=1, name="Piano", program=0, channel=0))
    return project
