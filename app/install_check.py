"""Installer smoke test: exercise the frozen program and its local audio stack."""
import array
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import wave


def check_installation(require_local=True):
    def resource_path(*parts):
        return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)).joinpath(*parts)
    from audio_export import export_audio, find_ffmpeg
    from sf2_reader import read_presets
    from visual_theme import preferences_file
    from midi_core import Note, Project, Track, import_midi
    from instruments import GM_NAMES
    from pixel_fonts import CaptionRenderer
    from sf2_audio import SoundFontSynth
    import tkinter as tk

    base = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]
    font = resource_path('assets', 'soundfonts', 'TimGM6mb.sf2')
    if not font.is_file() or not resource_path('assets', 'pixel', 'app.ico').is_file():
        raise RuntimeError('Faltan recursos de la aplicación.')
    if not ({(0, i) for i in range(128)} | {(128, 0)}) <= {(p.bank, p.program) for p in read_presets(font)}:
        raise RuntimeError('El banco GM incluido está incompleto.')
    if (base / 'portable.flag').is_file() and getattr(sys, 'frozen', False):
        if preferences_file() != base / 'config' / 'preferences.json':
            raise RuntimeError('La configuración portable no es local.')
    demo = import_midi(base / 'ejemplos' / 'Instrumentos_v020.mid')
    if len(GM_NAMES) != 128 or [t.program for t in demo.tracks] != [71, 68, 12, 42, 10, -1]:
        raise RuntimeError('No se pudieron reconocer los instrumentos del MIDI incluido.')
    root = tk.Tk()
    root.withdraw()
    try:
        captions = CaptionRenderer(root, {})
        label = tk.Label(root)
        for text in ('Nuevo proyecto', 'PISTAS', 'Piano Roll', 'v0.20'):
            captions.apply(label, text)
            if not label.cget('image'):
                raise RuntimeError(f'Falta el rótulo integrado «{text}».')
        root.update_idletasks()
    finally:
        root.destroy()
    ffmpeg = find_ffmpeg()
    if not ffmpeg or (require_local and not Path(ffmpeg).resolve().is_relative_to(base / 'runtime' / 'ffmpeg')):
        raise RuntimeError('No se encontró el FFmpeg local.')
    synth = SoundFontSynth(enable_audio=False)
    try:
        synth.initialize()
        dll = str(synth.lib._name)
        if require_local and not Path(dll).resolve().is_relative_to(base / 'runtime' / 'fluidsynth'):
            raise RuntimeError('No se pudo cargar el FluidSynth local.')
    finally:
        synth.close()
    project = Project(tracks=[Track(1, 'Piano', notes=[Note(1, 0, 120, 60)])])
    with tempfile.TemporaryDirectory(prefix='domidicomp-check-') as tmp:
        for ext in ('.wav', '.mp3', '.flac'):
            dest = Path(tmp) / ('check' + ext)
            export_audio(dest, project, default_font=str(font), ffmpeg=ffmpeg)
            if dest.stat().st_size < 1000:
                raise RuntimeError('Exportación de prueba vacía: ' + ext)
            if ext == '.wav':
                with wave.open(str(dest), 'rb') as w:
                    samples = array.array('h', w.readframes(w.getnframes()))
                    if w.getnchannels() != 2 or max(map(abs, samples), default=0) < 100:
                        raise RuntimeError('La exportación WAV no contiene audio audible.')
            else:
                flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
                subprocess.run([ffmpeg, '-v', 'error', '-i', str(dest), '-f', 'null', '-'],
                               check=True, capture_output=True, creationflags=flags)
    return {'ok': True, 'formats': ['WAV', 'MP3', 'FLAC'], 'ffmpeg': ffmpeg, 'fluidsynth': dll}


def run_check(result_file):
    try:
        result = check_installation()
    except Exception as exc:
        result = {'ok': False, 'error': str(exc)}
    Path(result_file).write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    return 0 if result['ok'] else 1
