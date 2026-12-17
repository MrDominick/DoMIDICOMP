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


def schedule(project):
    """Return (MIDI event tuples, last_note_tick) for current project.

    Priorities: initial program -> note-off -> note-on.
    Track ids keep independent routing, even if instruments have same program.
    """
    events, last = [], 0
    for t in project.tracks:
        if not t.notes:
            continue  # imported conductor/empty track must not change another channel
        program = t.drum_kit if t.program == -1 else t.program
        events.append((0, 0, t.id, 'program', program, 0))
        for n in t.notes:
            events.append((n.start, 2, t.id, 'on', n.pitch, n.velocity))
            events.append((n.start + n.length, 1, t.id, 'off', n.pitch, 0))
            last = max(last, n.start + n.length)
            for start, length, velocity in echo_notes(t, n):
                events.append((start, 2, t.id, 'on', n.pitch, velocity))
                events.append((start + length, 1, t.id, 'off', n.pitch, 0))
                last = max(last, start + length)
    return sorted(events), last
