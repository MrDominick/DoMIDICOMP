"""Pure, unit-testable playback scheduling and per-track MIDI-note echo.

Delay here is intentionally rhythmic MIDI echo (repeated decaying notes),
not post-synthesis audio DSP.  It works on WinMM and FluidSynth without plugins.
"""
from __future__ import annotations

from midi_core import PPQ
from routing import effective_volume


def audible_volume(track, tracks) -> int:
    return effective_volume(track, tracks)


def echo_notes(track, note):
    """Return (start, length, velocity) for this note's delayed MIDI repeats."""
    if track.delay_division == "Off" or track.delay_mix <= 0:
        return []
    den = int(track.delay_division.split('/')[1])
    step = PPQ * 4 // den
    echoes = []
    for i in range(1, 7):
        level = (track.delay_mix / 100) * (track.delay_feedback / 100) ** (i - 1)
        velocity = round(note.velocity * level)
        if velocity < 2:
            break
        # Short echoes minimise note-off collisions when notes share a pitch.
        length = min(note.length, max(30, round(step * 0.7)))
        echoes.append((note.start + step * i, length, min(127, velocity)))
    return echoes


def _note_spans(track, note):
    yield note.start, note.length, note.velocity
    yield from echo_notes(track, note)


def duration_ticks(project):
    """Last musical note-off, including rhythmic echoes but not synth release."""
    last = 0
    for t in project.tracks:
        last = max(last, max((n.start + n.length for n in t.notes), default=0))
        if t.delay_division != "Off" and t.delay_mix > 0:
            last = max(last, max((start + length for n in t.notes
                                  for start, length, _ in echo_notes(t, n)), default=0))
    return last


def schedule(project, start_tick=0):
    """Absolute MIDI events from a cursor, and the full composition duration.

    Program changes precede notes at the cursor. Sustained notes/echoes that
    cross it are retriggered with their original remaining length. Earlier
    notes that have ended are skipped.
    """
    start_tick = max(0, int(start_tick))
    events, last = [], 0
    for t in project.tracks:
        if not t.notes:
            continue
        program = t.drum_kit if t.program == -1 else t.program
        events.append((start_tick, 0, t.id, 'program', program, 0))
        for n in t.notes:
            for start, length, velocity in _note_spans(t, n):
                end = start + length
                last = max(last, end)
                if end <= start_tick:
                    continue
                events.append((max(start, start_tick), 2, t.id, 'on', n.pitch, velocity))
                events.append((end, 1, t.id, 'off', n.pitch, 0))
    return sorted(events), last
