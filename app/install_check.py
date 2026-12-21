"""Installer smoke test: exercise the frozen program and its local audio stack."""
import array
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import wave


def check_interface(composer_class=None):
    """Exercise the actual startup path, including a complete mixer strip."""
    import tkinter as tk
    from midi_core import PALETTE
    from pixel_fonts import CaptionRenderer
    from dpi_support import window_dpi_info, DESIGN_TK_SCALING
    from visual_theme import strip_palette

    required = {'base', 'head', 'border', 'inactive_border', 'text', 'muted',
                'head_text', 'accent_text', 'control', 'control_text', 'line',
                'trough', 'entry', 'entry_text'}
    for theme in ('light', 'dark'):
        for color in PALETTE:
            missing = required.difference(strip_palette(color, theme))
            if missing:
                raise RuntimeError(
                    'Actualiza app/visual_theme.py con la versión del mixer. '
                    f'Faltan colores del tema {theme}: {", ".join(sorted(missing))}.')

    if composer_class is None:  # Source-mode tests. The EXE passes its own class.
        from app import Composer as composer_class
    root = composer_class()
    try:
        root.update_idletasks()
        dpi = window_dpi_info(root)
        if sys.platform == 'win32':
            if dpi['window_awareness'] not in (1, 2):
                raise RuntimeError(f'La ventana sigue virtualizada por Windows: {dpi}')
            if dpi['mode'].startswith('per-monitor') and dpi['window_awareness'] != 2:
                raise RuntimeError(f'Windows alteró el contexto DPI de la ventana: {dpi}')
            if abs(dpi['tk_scaling'] - DESIGN_TK_SCALING) > .03:
                raise RuntimeError(f'Escala de los textos incorrecta: {dpi}')
        root.withdraw()
        errors = []
        root.report_callback_exception = lambda typ, exc, tb: errors.append(exc)
        root.open_mixer()
        for theme in ('light', 'dark'):
            root.theme_name = theme
            root._apply_theme(persist=False)
            root.update_idletasks()
            expected = 'OSCURO' if theme == 'dark' else 'CLARO'
            if root.theme_button.cget('text') != expected:
                raise RuntimeError(f'El selector no indica el tema activo ({theme}).')
            if bool(root.moon_button._selection_glow) != (theme == 'dark'):
                raise RuntimeError(f'El selector no resalta el tema activo ({theme}).')
            track = root.track()
            title = root.mixer_panel._strip_titles[track.id][1]
            if title.cget('fg') != strip_palette(track.color, theme)['head_text']:
                raise RuntimeError(f'Color incorrecto en la cabecera del mixer ({theme}).')
        # Exercise the new clock at startup without requiring a MIDI device.
        from midi_core import Note, PPQ
        root.track().notes = [Note(1, 0, PPQ * 4, 60)]
        root._sync_from_project()
        if root.duration_var.get() != '/ 00:02.00':
            raise RuntimeError('El contador de duración no se actualizó.')
        if not root.canvas.find_withtag('symbol:piano'):
            raise RuntimeError('No se pudo dibujar el símbolo del piano.')
        from sf2_reader import SFPreset, suggested_preset
        from midi_core import Track
        test_presets = [SFPreset(0, 71, 'Acoustic Piano'),
                        SFPreset(3, 5, 'Concert Clarinet')]
        if suggested_preset(Track(1,'Clarinete',program=71),test_presets) != test_presets[1]:
            raise RuntimeError('La recomendación de SoundFont no identifica el instrumento.')

        root._begin_time_edit()
        root.time_var.set('00:01.00')
        root._finish_time_edit()
        if root.playhead_tick != PPQ * 2:
            raise RuntimeError('No se pudo navegar por el campo de tiempo.')
        root.stop_play()
        if root.time_var.get() != '00:00.00':
            raise RuntimeError('Detener no reinició el contador.')
        root.track().notes = []
        root._sync_from_project()
        if errors:
            raise RuntimeError(f'Error al iniciar el mixer: {errors[0]}') from errors[0]
        captions = CaptionRenderer(root, {})
        label = tk.Label(root)
        for text in ('Nuevo proyecto', 'PISTAS', 'Piano Roll', 'v0.24'):
            captions.apply(label, text)
            if not label.cget('image'):
                raise RuntimeError(f'Falta el rótulo integrado «{text}».')
        return dpi
    finally:
        root.on_exit()


def check_installation(require_local=True, composer_class=None):
    def resource_path(*parts):
        return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)).joinpath(*parts)
    from audio_export import export_audio, find_ffmpeg
    from sf2_reader import read_presets
    from visual_theme import preferences_file
    from midi_core import Note, Project, Track, import_midi
    from instruments import GM_NAMES
    from sf2_audio import SoundFontSynth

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
    dpi = check_interface(composer_class)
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
    return {'ok': True, 'mixer_ok': True, 'dpi_ok': True, 'dpi': dpi, 'formats': ['WAV', 'MP3', 'FLAC'], 'ffmpeg': ffmpeg, 'fluidsynth': dll}


def run_check(result_file, composer_class=None):
    try:
        result = check_installation(composer_class=composer_class)
    except Exception as exc:
        result = {'ok': False, 'error': str(exc)}
    Path(result_file).write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    return 0 if result['ok'] else 1
