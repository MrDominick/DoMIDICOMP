"""Offline stereo mixdown. No audio device or Windows MIDI capture required."""
from __future__ import annotations

import copy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave
from collections import Counter

from midi_core import PPQ, Project
from playback import schedule
from routing import is_audible
from sf2_audio import SoundFontSynth, _application_dirs
from sf2_reader import read_presets

SAMPLE_RATE = 44100
BLOCK = 4096
TAIL_SECONDS = 3
AUDIO_FORMATS = ('.wav', '.mp3', '.flac')


class AudioExportError(RuntimeError):
    pass


class ExportCancelled(Exception):
    pass


def audible_tracks(project):
    return [t for t in project.tracks if t.notes and t.volume > 0 and is_audible(t, project.tracks)]


def needs_default_font(project):
    return any(not t.soundfont_path for t in audible_tracks(project))


def _gm_candidates():
    override = os.environ.get('DOMIDICOMP_GM_SF2')
    if override:
        yield Path(override).expanduser()
    if os.name == 'nt':
        for key in ('SystemRoot', 'ProgramData', 'APPDATA', 'LOCALAPPDATA'):
            root = os.environ.get(key)
            if root:
                for folder in (Path(root) / 'System32' / 'drivers', Path(root) / 'SoundFonts',
                               Path(root) / 'FluidSynth' / 'soundfonts'):
                    for name in ('default-GM.sf2', 'GeneralUser GS.sf2', 'FluidR3_GM.sf2', 'TimGM6mb.sf2', 'gm.sf2'):
                        yield folder / name
    else:
        for folder in (Path('/usr/share/sounds/sf2'), Path('/usr/local/share/sounds/sf2')):
            for name in ('default-GM.sf2', 'FluidR3_GM.sf2', 'TimGM6mb.sf2'):
                yield folder / name
    for root in _application_dirs():
        yield root / 'assets' / 'soundfonts' / 'TimGM6mb.sf2'


def find_default_gm_font():
    """Find a complete GM SF2 without a file picker, including percussion."""
    required = {(0, i) for i in range(128)} | {(128, 0)}
    for path in _gm_candidates():
        try:
            if path.is_file() and required <= {(p.bank, p.program) for p in read_presets(path)}:
                return str(path.resolve())
        except (OSError, ValueError):
            continue
    return None


def find_ffmpeg():
    """Use a local portable binary, an explicit environment path, or PATH."""
    env = os.environ.get('DOMIDICOMP_FFMPEG', '')
    if env and Path(env).is_file():
        return str(Path(env).resolve())
    name = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    for root in _application_dirs():
        for folder in (root / 'runtime' / 'ffmpeg' / 'bin', root / 'runtime' / 'ffmpeg', root, root / 'ffmpeg_runtime', root / 'ffmpeg_runtime' / 'bin'):
            candidate = folder / name
            if candidate.is_file():
                return str(candidate.resolve())
    return shutil.which('ffmpeg')


def prepare_render_project(project, default_font=None):
    """Only audible tracks, with a GM bank substituted for WinMM tracks.

    Never mutate the original project's routing or SoundFont assignments.
    """
    tracks = copy.deepcopy(audible_tracks(project))
    if not tracks:
        raise AudioExportError('No hay notas audibles. Revisa Mute, Solo y volumen de las pistas.')
    if any(not t.soundfont_path for t in tracks) and not default_font:
        default_font = find_default_gm_font()
    available = set()
    if any((t.drum_kit or t.midi_bank) and not t.soundfont_path for t in tracks) and default_font:
        available = {(p.bank, p.program) for p in read_presets(default_font)}
    for t in tracks:
        if not t.soundfont_path:
            if not default_font:
                raise AudioExportError('No se encontró una SoundFont General MIDI completa. Vuelve a extraer assets/soundfonts del ZIP.')
            t.soundfont_path = str(default_font)
            t.sf2_bank = 128 if t.program == -1 else 0
            t.sf2_preset = 0 if t.program == -1 else t.program
            if t.program == -1 and (128, t.drum_kit) in available:
                t.sf2_preset = t.drum_kit
            elif t.program != -1 and t.midi_bank:
                for bank in (t.midi_bank, t.midi_bank >> 7):
                    if bank != 128 and (bank, t.program) in available:
                        t.sf2_bank = bank
                        break
    return Project(bpm=project.bpm, numerator=project.numerator,
                   denominator=project.denominator, tracks=tracks)


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise ExportCancelled()


def _render_wav(path, project, progress, cancel):
    events, last_tick = schedule(project)
    frames_per_tick = SAMPLE_RATE * 60 / (project.bpm * PPQ)
    total = round(last_tick * frames_per_tick) + TAIL_SECONDS * SAMPLE_RATE
    synth = SoundFontSynth(enable_audio=False)
    active = Counter()
    position = 0
    try:
        _check_cancel(cancel)
        synth.prepare(project.tracks)
        _check_cancel(cancel)
        with wave.open(str(path), 'wb') as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(SAMPLE_RATE)

            def advance(target):
                nonlocal position
                while position < target:
                    _check_cancel(cancel)
                    n = min(BLOCK, target - position)
                    out.writeframesraw(synth.render_pcm16(n))
                    position += n
                    progress(position / total)

            for tick, _, track_id, kind, pitch, velocity in events:
                _check_cancel(cancel)
                if kind == 'program':
                    continue  # prepare() selected the exact SF2 preset already
                advance(round(tick * frames_per_tick))
                key = (track_id, pitch)
                if kind == 'on':
                    synth.note_on(track_id, pitch, velocity)
                    active[key] += 1
                elif kind == 'off' and active[key]:
                    active[key] -= 1
                    # Match the live engine's handling of overlapping pitches.
                    if not active[key]:
                        synth.note_off(track_id, pitch)
            advance(total)
    finally:
        synth.close()


def _encode(wav, target, suffix, ffmpeg, cancel):
    codec = ['-c:a', 'libmp3lame', '-b:a', '320k'] if suffix == '.mp3' else ['-c:a', 'flac', '-compression_level', '5']
    cmd = [str(ffmpeg), '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(wav), *codec, str(target)]
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=flags)
    try:
        while True:
            _check_cancel(cancel)
            try:
                _, err = proc.communicate(timeout=.1)
                break
            except subprocess.TimeoutExpired:
                continue
        if proc.returncode:
            raise AudioExportError('FFmpeg no pudo codificar el archivo: ' + err.decode('utf-8', 'replace').strip()[-2000:])
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


def export_audio(path, project, default_font=None, ffmpeg=None, progress=None, cancel=None):
    """Render a snapshot to WAV/MP3/FLAC, atomically replacing destination on success.

    progress(fraction, message) may run on a worker; no Tk calls here.
    """
    path = Path(path).expanduser().resolve()
    suffix = path.suffix.lower()
    if suffix not in AUDIO_FORMATS:
        raise AudioExportError('Formato de audio no compatible.')
    progress = progress or (lambda fraction, message: None)
    _check_cancel(cancel)
    if suffix != '.wav':
        ffmpeg = ffmpeg or find_ffmpeg()
        if not ffmpeg:
            raise AudioExportError('MP3 y FLAC necesitan FFmpeg. Reinstala desde el asistente offline o vuelve a extraer la edición portable.')
    render_project = prepare_render_project(project, default_font)
    # Same filesystem for atomic replacement. Partial files disappear on error/cancel.
    with tempfile.TemporaryDirectory(prefix='.domidicomp-', dir=path.parent) as tmp:
        wav = Path(tmp) / 'mix.wav'
        progress(0, 'Cargando SoundFonts…')
        _render_wav(wav, render_project,
                    lambda p: progress(p * (.90 if suffix != '.wav' else .99), 'Renderizando audio…'), cancel)
        _check_cancel(cancel)
        result = wav
        if suffix != '.wav':
            result = Path(tmp) / ('mix' + suffix)
            progress(.90, 'Codificando ' + suffix[1:].upper() + '…')
            _encode(wav, result, suffix, ffmpeg, cancel)
        _check_cancel(cancel)
        if not result.is_file() or not result.stat().st_size:
            raise AudioExportError('El archivo de audio está vacío.')
        os.replace(result, path)
    progress(1, 'Exportación completada')
