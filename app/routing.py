"""Track-level audition and safe routing of system MIDI to Windows channels.

WinMM provides at most 16 channel voices (9 is GM drums). We allocate distinct
melodic channels where possible; note filtering provides correct Solo selection
even when very large files need channel reuse. MIDI CCs are shared on reused
channels and cannot become fully independent without one synth per track.
"""
from __future__ import annotations


def is_audible(track, tracks):
    """Solo gates other tracks; explicit Mute still silences the soloed track."""
    if track.mute:
        return False
    if any(t.solo for t in tracks):
        return bool(track.solo)
    return True


def effective_volume(track, tracks):
    return int(track.volume) if is_audible(track, tracks) else 0


def plan_windows_channels(tracks):
    """Return (track-id -> output-channel, conflicted channel numbers).

    A track is allocated a distinct channel for playback whenever possible,
    without editing its saved channel metadata. Empty and SF2 tracks require no
    system channel. All drum tracks inherently share GM percussion channel 10.
    """
    tracks = [t for t in tracks if t.notes and not t.soundfont_path]
    allocation = {}
    used = set()
    pending = []
    for t in tracks:
        if t.program == -1:
            allocation[t.id] = 9
        elif 0 <= t.channel <= 15 and t.channel != 9 and t.channel not in used:
            allocation[t.id] = t.channel
            used.add(t.channel)
        else:
            pending.append(t)
    for t in pending:
        free = next((c for c in range(16) if c != 9 and c not in used), None)
        if free is None:
            free = t.channel if t.channel != 9 and 0 <= t.channel <= 15 else 0
        else:
            used.add(free)
        allocation[t.id] = free
    channel_use = {}
    for t in tracks:
        channel_use.setdefault(allocation[t.id], []).append(t.id)
    clashes = {ch for ch, owners in channel_use.items() if len(owners) > 1}
    return allocation, clashes


def system_channel_controls(tracks, allocation):
    """One controller triplet per output channel; never mute an audible sibling.

    When a channel is necessarily shared, values belong to the channel, not to
    individual tracks. Prefer the first audible track's fader as an approximation.
    Track-level note admission remains independent via ``is_audible``.
    """
    owners = {}
    for t in tracks:
        if t.id in allocation:
            owners.setdefault(allocation[t.id], []).append(t)
    controls = {}
    for ch, channel_tracks in owners.items():
        sounding = [t for t in channel_tracks if is_audible(t, tracks)]
        chosen = sounding[0] if sounding else channel_tracks[0]
        controls[ch] = ((chosen.volume if sounding else 0), chosen.pan, chosen.reverb)
    return controls
