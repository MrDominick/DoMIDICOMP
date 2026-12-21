"""DoMIDICOMP v0.24 - custom toolbar, instrument and pixel-art icons.

Run with: python app.py
Requires Python 3.10+ with Tkinter; no pip packages needed.
Windows playback uses WinMM or optional FluidSynth for custom SoundFonts.
"""
from __future__ import annotations

import copy
import ctypes
import math
import os
import sys
import time
import threading
import queue
import tkinter as tk
from tkinter import font as tkfont, filedialog, messagebox, ttk, colorchooser
from pathlib import Path

from midi_core import (Note, Track, Project, PPQ, PALETTE, PRESETS,
                       import_midi, export_midi, load_project, save_project, next_track_name, program_messages)
from sf2_audio import SoundFontSynth, SoundFontError
from audio_export import export_audio, audible_tracks, needs_default_font, find_default_gm_font, find_ffmpeg, ExportCancelled
from sf2_reader import SFPreset, read_presets, suggest_preset
from note_symbols import symbol_for_track, sprite_scale, make_sprite, sprite_edge
from instruments import GM_NAMES, instrument_name, instrument_detail
from instrument_picker import fit_text, pick_instrument
from playback import schedule, audible_volume, duration_ticks
from transport_time import format_time, parse_time
from routing import is_audible, plan_windows_channels, system_channel_controls
from mixer_ui import MixerPanel
from visual_theme import (LIGHT, DARK, DARK_MAP, apply_widget_tree, load_theme, save_theme, shade, ToolTip, mix_hex, PixelButton, PixelRadio, PixelCheck)
from music_scales import (PITCH_CLASSES, SCALE_NAMES, DISPLAY_SCALE_NAMES,
                          DISPLAY_TO_SCALE, SCALE_LABELS, allowed_pitch_classes,
                          is_pitch_in_scale, snap_pitch)
from pixel_fonts import PixelTypography, register_local_fonts
from dpi_support import (configure_windows_dpi_compatibility, calculate_window_fit,
                         get_primary_work_area, mixer_heights, configure_tk_pixel_scaling)

BG = "#eff3f8"
NAV = "#1a2b45"
TRANSPORT_BG = "#e6ecf4"
INSTRUMENT_BG = "#e1eaf4"
INSTRUMENT_BUTTON = "#f1f5fa"
TEXT = "#24364f"
MUTED = "#718198"
BLUE = "#386fda"
WHITE = "#ffffff"
GRID = "#e7edf5"
GRID_BEAT = "#cad5e4"
BORDER = "#d9e1ec"
RED = "#eb6765"
PITCHES = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"]

def resource_path(*parts):
    """Resolve bundled assets in source mode and in a PyInstaller onedir EXE."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath(*parts)


class MidiOutput:
    """Zero-dependency native WinMM MIDI output. Windows system MIDI device required."""
    def __init__(self):
        self.handle = None
        self.winmm = None
        self.error = None
        if sys.platform != "win32":
            self.error = "La reproducción integrada de esta versión necesita Windows."
            return
        try:
            self.winmm = ctypes.WinDLL("winmm")
            self.winmm.midiOutOpen.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint,
                                              ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            self.winmm.midiOutOpen.restype = ctypes.c_uint
            self.winmm.midiOutShortMsg.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            self.winmm.midiOutShortMsg.restype = ctypes.c_uint
            self.winmm.midiOutReset.argtypes = [ctypes.c_void_p]
            self.winmm.midiOutClose.argtypes = [ctypes.c_void_p]
            self.winmm.midiOutGetNumDevs.restype = ctypes.c_uint
            candidate = ctypes.c_void_p()
            # MIDI_MAPPER, then first physical/logical WinMM output as fallback.
            codes = [0xFFFFFFFF] + list(range(self.winmm.midiOutGetNumDevs()))
            for device_id in codes:
                if self.winmm.midiOutOpen(ctypes.byref(candidate), device_id, None, None, 0) == 0:
                    self.handle = candidate
                    break
            if self.handle is None:
                self.error = "Windows no tiene una salida MIDI disponible."
        except Exception as exc:
            self.error = f"No se pudo iniciar el sintetizador MIDI: {exc}"

    def send(self, status: int, d1: int = 0, d2: int = 0):
        if self.handle is not None:
            msg = (status & 0xFF) | ((d1 & 0x7F) << 8) | ((d2 & 0x7F) << 16)
            self.winmm.midiOutShortMsg(self.handle, msg)

    def all_off(self):
        if self.handle is not None:
            self.winmm.midiOutReset(self.handle)
            for ch in range(16):
                self.send(0xB0 | ch, 123, 0)  # All Notes Off
                self.send(0xB0 | ch, 120, 0)  # All Sound Off

    def close(self):
        if self.handle is not None:
            self.all_off()
            self.winmm.midiOutClose(self.handle)
            self.handle = None


class Composer(tk.Tk):
    def __init__(self):
        # Request physical-pixel coordinates before the first Tk window.
        # Pin the pixel-art design's point fonts before any controls are created.
        self.dpi_mode = configure_windows_dpi_compatibility()
        register_local_fonts()
        super().__init__()
        self.ui_scaling = configure_tk_pixel_scaling(self, self.dpi_mode)
        self.typography = PixelTypography(self)
        self._caption = self.typography.captions.apply
        self.title("DoMIDICOMP · v0.24")
        self.theme_name = load_theme()
        self.configure(bg=BG)
        self.window_fit = calculate_window_fit(
            self.winfo_screenwidth(), self.winfo_screenheight(),
            work_area=get_primary_work_area())
        self.compact_layout = self.window_fit.compact
        self.narrow_layout = self.window_fit.width < 1100
        self._mixer_default_height, self._mixer_min_height, self._editor_min_height = mixer_heights(
            self.window_fit.height)
        self._apply_window_geometry(self.window_fit)
        self.protocol("WM_DELETE_WINDOW", self.on_exit)
        self.project = Project(tracks=[Track(id=1, name="Piano", program=0, channel=0, color=PALETTE[0])])
        self.project_path = None
        self._export_cancel = None
        self._export_job = None
        self._export_ffmpeg = None
        self.dirty = False
        self.active_track_id = 1
        self.selected_note_id = None
        self.note_id_counter = 1
        self.track_id_counter = 2
        self.mode = tk.StringVar(value="simple")
        self.grid_choice = tk.StringVar(value="1/8")
        self.length_choice = tk.StringVar(value="1/4")
        self.tempo_var = tk.StringVar(value="120")
        self.meter_var = tk.StringVar(value="4/4")
        self.velocity_var = tk.IntVar(value=95)
        self.zoom_var = tk.IntVar(value=56)
        self.status_var = tk.StringVar(value="Lista para componer · Clic para añadir una nota, clic derecho para borrar")
        self.track_var = tk.StringVar()
        self.sf_file_var = tk.StringVar(value="SF2: sin asignar (sonido MIDI del sistema)")
        self.sf_preset_var = tk.StringVar(value="Preset: —")
        self.audio = MidiOutput()
        self.sf_audio = SoundFontSynth()
        self.playing = False
        self.play_events = []
        self.play_index = 0
        self.play_start = 0.0
        self.playhead_tick = 0
        self.play_origin_tick = 0
        self.composition_ticks = 0
        self.time_var = tk.StringVar(value="00:00.00")
        self.duration_var = tk.StringVar(value="/ 00:00.00")
        self._time_editing = False
        self._time_original = None
        self.play_channels = {}
        self.channel_conflicts = set()
        self.active_notes = {}
        self.activity_peaks = {}
        self._mix_update_job = None
        self._grid_cache_key = None
        self._redraw_job = None
        self._audio_lock = threading.RLock()
        self._transport_stop = threading.Event()
        self._transport_thread = None
        self._transport_finished = False
        self._transport_error = None
        self.preview_handles = []
        # On very short desktops,
        # keep the note editor usable by starting with the dock collapsed.
        # The Mixer is still available with the header button / Ctrl+M.
        self.mixer_visible = self.window_fit.height >= 700
        self._mixer_user_toggled = False
        self._saved_mixer_height = None
        self.scale_root_var = tk.StringVar(value="C")
        self.scale_type_var = tk.StringVar(value="Chromatic")
        self.smart_view_var = tk.BooleanVar(value=False)
        self.snap_to_scale_var = tk.BooleanVar(value=False)
        self._updating_scale_controls = False
        self.mixer_panel = None
        self.editor_drag = None
        self.undo_stack = []
        self.redo_stack = []
        self._building = False
        self._pixel_refs = {}
        self._note_sprites = {}
        self._ui_icon_refs = {}
        self._action_icon_refs = {}
        self._instrument_icon_refs = {}
        self.bars = 64
        self.min_pitch, self.max_pitch = 0, 127
        self.row_h = 23
        self.head_h = 0
        self._make_styles()
        self._build_ui()
        self.iconphoto(True, self._pixel('app'))
        self._apply_theme(persist=False)
        self._bind_keys()
        self._update_tracks()
        self.redraw()
        self._initial_view_job = self.after(120, self._initial_view)
        # No delayed resize after a user has already moved or hidden the dock.
        self._initial_sash_job = self.after_idle(self._position_mixer_sash)
        self._fit_sash_job = None
        self._toggle_sash_job = None
        if self.audio.error:
            self.status_var.set(self.audio.error + " Puedes editar y exportar archivos MIDI.")

    def _make_styles(self):
        c = DARK if self.theme_name == 'dark' else LIGHT
        s = ttk.Style(self)
        if "clam" in s.theme_names():
            s.theme_use("clam")
        s.configure('Composer.TCombobox', padding=5, font=('Segoe UI', 10),
                    foreground=c['text'], background=c['panel'],
                    fieldbackground=c['panel'], arrowcolor=c['text'],
                    bordercolor=c['border'], lightcolor=c['border'])
        s.map('Composer.TCombobox', fieldbackground=[('readonly', c['panel'])],
              foreground=[('readonly', c['text'])],
              selectforeground=[('readonly', c['text'])],
              selectbackground=[('readonly', c['panel'])])
        s.configure('TCombobox', foreground=c['text'], fieldbackground=c['panel'],
                    background=c['panel'], arrowcolor=c['text'], bordercolor=c['border'])
        s.map('TCombobox', fieldbackground=[('readonly', c['panel'])],
              foreground=[('readonly', c['text'])])
        for orient in ('Horizontal', 'Vertical'):
            s.configure(f'Composer.{orient}.TScrollbar',
                        troughcolor=c['background'], background=c['sash'],
                        darkcolor=c['sash'], lightcolor=c['sash'],
                        bordercolor=c['border'], arrowcolor=c['text'])
        s.configure('Horizontal.TScrollbar', troughcolor=c['background'],
                    background=c['sash'], darkcolor=c['sash'],
                    lightcolor=c['sash'], arrowcolor=c['text'])
        s.configure('TButton', background=c['panel'], foreground=c['text'],
                    bordercolor=c['border'], lightcolor=c['border'], darkcolor=c['border'])
        s.map('TButton', background=[('disabled', c['panel']),
                  ('pressed', mix_hex(c['panel'], '#000000', .20)),
                  ('active', mix_hex(c['panel'], '#a5d6ff', .25))],
              foreground=[('disabled', c['muted']), ('!disabled', c['text'])])
        self.option_add('*TCombobox*Listbox.background', c['panel'])
        self.option_add('*TCombobox*Listbox.foreground', c['text'])
        self.option_add('*TCombobox*Listbox.selectBackground', c['selected'])
        self.option_add('*TCombobox*Listbox.selectForeground', c['text'])

    def _apply_theme(self, persist=True):
        """Recolor application in place, preserving notes, playhead and mixer state."""
        self._make_styles()
        apply_widget_tree(self, self.theme_name)
        palette = DARK if self.theme_name == 'dark' else LIGHT
        self.time_entry.configure(bg=palette['panel'], fg=palette['text'],
                                  insertbackground=palette['text'],
                                  selectbackground=palette['accent'],
                                  selectforeground='#000000' if self.theme_name == 'dark' else '#ffffff')
        self._style_track_action_buttons()
        self._style_pixel_controls()
        if self.mixer_panel is not None:
            self.mixer_panel.apply_theme(self.theme_name)
        # Native Scale thumb and trough are deliberately separated in color.
        self.vel_scale.configure(
            bg=(DARK if self.theme_name == 'dark' else LIGHT)['background'],
            fg=(DARK if self.theme_name == 'dark' else LIGHT)['text'],
            activebackground=(DARK if self.theme_name == 'dark' else LIGHT)['accent'],
            troughcolor=(DARK if self.theme_name == 'dark' else LIGHT)['slider_track'])
        self.zoom_scale.configure(
            bg=(DARK if self.theme_name == 'dark' else LIGHT)['toolbar'],
            activebackground=(DARK if self.theme_name == 'dark' else LIGHT)['accent'],
            troughcolor=(DARK if self.theme_name == 'dark' else LIGHT)['slider_track'])
        if hasattr(self, 'theme_button'):
            self._responsive_header()
        if hasattr(self, 'smart_view_check'):
            palette = DARK if self.theme_name == 'dark' else LIGHT
            for check in (self.smart_view_check, self.snap_check):
                check.configure(bg=palette['background'], fg=palette['text'],
                                activebackground=palette['background'],
                                activeforeground=palette['text'],
                                selectcolor=palette['panel'])
        self._refresh_preset_highlight()
        self._grid_cache_key = None
        self.redraw()
        if persist:
            try:
                save_theme(self.theme_name)
            except OSError:
                self.status_var.set('Tema aplicado, pero no se pudo guardar la preferencia.')

    def _style_track_action_buttons(self):
        """Keep the key track/scale actions bold, legible and white in both themes."""
        dark = self.theme_name == 'dark'
        styles = [
            (getattr(self, 'create_track_button', None),
             '#1458b3', '#104587'),
            (getattr(self, 'delete_track_button', None),
             '#a91e2c', '#851827'),
            (getattr(self, 'adjust_note_button', None),
             '#3d79df' if dark else '#2f67c7', '#2c62bf' if dark else '#2453a6'),
            (getattr(self, 'adjust_track_button', None),
             '#805eb5' if dark else '#7352a5', '#674a98' if dark else '#5d4288'),
        ]
        for widget, bg, active in styles:
            if widget is not None:
                try:
                    widget.configure(bg=bg, fg='#ffffff', activebackground=active,
                                     activeforeground='#ffffff', disabledforeground='#ffffff')
                except tk.TclError:
                    pass
    # Exact original sprites remain untouched; Tk zoom duplicates RGBA pixels.
    _double_icons = frozenset(('new','open','save','export','undo','redo','zoom','mario','roll',
                               'moon','moon_inactive','sun','sun_inactive','mixer'))

    def _pixel(self, name, scale=None):
        scale = (2 if name in self._double_icons else 1) if scale is None else scale
        key = (name, scale)
        if key not in self._pixel_refs:
            source = tk.PhotoImage(master=self, file=str(resource_path('assets', 'pixel', name+'.png')))
            self._pixel_refs[key] = source.zoom(scale, scale) if scale != 1 else source
        return self._pixel_refs[key]

    def _large_accessory_scale(self):
        # 48px theme controls fit within the editor-mode buttons at 1080p.
        # Reserve the exact 2x enlargement for substantially larger desktops.
        return 2 if self.winfo_width() >= 2400 and self.winfo_height() >= 1300 else 1

    def _pixel_font(self, role, compact=False):
        return self.typography.font(role, compact)


    def _style_pixel_controls(self):
        # Header is black in both themes. Saturated controls retain white text.
        for widget, bg in getattr(self, '_fixed_buttons', []):
            widget.configure(bg=bg, fg='#ffffff', activebackground=bg,
                             activeforeground='#ffffff', highlightbackground=bg)
        if hasattr(self, 'brand_frame'):
            self.header_frame.configure(bg='#000000')
            self.brand_frame.configure(bg='#000000')
            self.brand_title_label.configure(bg='#000000')
            self.brand_version_label.configure(bg='#000000', fg='#b8cce3')
        if hasattr(self, 'mode_buttons'):
            self._style_mode_buttons()
            self._caption(self.brand_version_label, 'v0.24', color='#b8cce3')
            self._caption(self.instrument_title, 'INSTRUMENTOS', color=self.theme_paint(TEXT))
            self._caption(self.note_title, 'NOTA', color=self.theme_paint(TEXT))
            self._caption(self.play_btn, 'Pausar' if self.playing else 'Reproducir', self._pixel('play'))
            self._caption(self._transport_buttons[1], 'Detener', self._pixel('stop'))
            for button in self.mode_buttons:
                self._caption(button, button.cget('text'), self._ui_icon_refs.get(button.cget('value')))
        if hasattr(self, 'theme_button'):
            self._sync_theme_buttons()

    def _style_mode_buttons(self):
        for button in self.mode_buttons:
            active = button.cget('value') == self.mode.get()
            bg = '#124d9f' if active else '#3a4b70'
            button.configure(bg=bg, fg='#ffffff', selectcolor=bg,
                             activebackground=bg, activeforeground='#ffffff',
                             highlightbackground='#536b94')
            button.set_selected(active)

    def _sync_theme_buttons(self):
        for button, active in ((self.moon_button, self.theme_name == 'dark'),
                               (self.sun_button, self.theme_name == 'light')):
            button.configure(image=self._pixel(('moon' if button is self.moon_button else 'sun') + ('' if active else '_inactive'), self._large_accessory_scale()),
                             bg='#1458c6' if active else '#354762', fg='#ffffff',
                             activebackground='#3266ad', highlightbackground='#536b94')
            button.set_selected(active)
        self.theme_button.configure(text='OSCURO' if self.theme_name == 'dark' else 'CLARO',
                                    bg='#1458c6', fg='#ffffff', activebackground='#164b9e', activeforeground='#ffffff')
        self._caption(self.theme_button, self.theme_button.cget('text'))
        self.theme_button.configure(width=0, height=0)

    def set_theme(self, theme):
        if theme != self.theme_name:
            self.theme_name = theme
            self._apply_theme()

    def toggle_theme(self):
        self.set_theme('dark' if self.theme_name == 'light' else 'light')

    def theme_paint(self, color):
        return shade(color, self.theme_name)

    def _button(self, parent, text, command, primary=False, bg=None, fg=None, pad=9, width=None):
        return PixelButton(parent, text=text, command=command, bg=bg or (BLUE if primary else WHITE),
                         fg=fg or (WHITE if primary else TEXT), activebackground="#dbe8ff",
                         activeforeground=TEXT, relief="flat", bd=0, cursor="hand2", font=("Segoe UI", 10),
                         padx=pad, pady=6, width=width, highlightthickness=0)

    def _build_ui(self):
        """Build the redesigned workspace following the user's new layout.

        The vertical order is: action/header, transport+editor mode, instrument
        palette, active-track/Smart Scale controls, editor+Mixer dock, status.
        This removes two redundant rows from v0.8 and gives the note grid more
        vertical space without removing any of the existing controls.
        """
        compact = self.compact_layout
        narrow = self.narrow_layout
        header_h = 76
        transport_h = 54
        self._fixed_buttons = []
        header = tk.Frame(self, bg='#000000', height=header_h)
        self.header_frame = header
        self._header_buttons = []
        header.pack(side='top', fill='x')
        header.pack_propagate(False)
        brand = tk.Frame(header, bg='#000000')
        self.brand_frame = brand
        brand.pack(side='right', padx=6)
        self.brand_version_label = tk.Label(brand, text='v0.24', bg='#000000', fg='#b8cce3', font=self._pixel_font('version'))
        self.brand_version_label.place(relx=1, x=-1, y=0, anchor='ne')
        self.brand_title_label = tk.Label(brand, image=self._pixel('logo_small'), bg='#000000', bd=0)
        self.brand_title_label.pack(side='top',pady=(16,0))
        self.brand_version_label.lift()
        action_specs = [
            ('Nuevo proyecto', 'new', self.new_project, '#a71920'),
            ('Abrir archivo', 'open', self.open_any, '#176c2b'),
            ('Guardar proyecto', 'save', self.save_any, '#652583'),
            ('Exportar', 'export', self.export_file, '#777000'),
        ]
        self._action_buttons = []
        for caption, icon, action, color in action_specs:
            image = self._pixel(icon)
            self._action_icon_refs[caption] = image
            button = self._button(header, caption, action, bg=color, fg=WHITE, pad=4)
            button.configure(image=image, compound='left', font=self._pixel_font('action'),
                             padx=4, pady=1, highlightthickness=1)
            button.pack(side='left', padx=(4, 1), pady=3)
            self._header_buttons.append(button)
            button._icon = image
            self._action_buttons.append(button)
            self._fixed_buttons.append((button,color))
            ToolTip(button, 'Exportar MIDI, WAV, MP3 o FLAC (Ctrl+Mayús+S)' if icon == 'export' else caption)
        for name, command, label in [('undo', self.undo, 'Deshacer (Ctrl+Z)'), ('redo', self.redo, 'Rehacer (Ctrl+Y)')]:
            button = self._button(header, '', command, bg='#6a2583', fg=WHITE, pad=1)
            button.configure(image=self._pixel(name), padx=1, pady=1, highlightthickness=1)
            button.pack(side='left', padx=3, pady=3)
            self._header_buttons.append(button)
            self._fixed_buttons.append((button,'#6a2583'))
            ToolTip(button,label)
        self._header_layout_mode = None
        header.bind('<Configure>', self._responsive_header, add='+')

        # ── Transport and editor-mode selector (one horizontal row) ──────
        transport = tk.Frame(self, bg=TRANSPORT_BG, height=transport_h,
                             highlightbackground=BORDER, highlightthickness=1)
        self.transport_frame = transport
        self._transport_buttons = []
        transport.pack(side='top', fill='x')
        transport_left = tk.Frame(transport, bg=TRANSPORT_BG)
        self.transport_left = transport_left
        transport_left.pack(side='left', fill='y')
        play_box = tk.Frame(transport_left, bg=TRANSPORT_BG)
        play_box.pack(side='left', padx=(5, 4), pady=4)
        self.play_btn = self._button(play_box, 'Reproducir', self.toggle_play,
                                     primary=True, pad=9)
        self.play_btn.configure(font=self._pixel_font('action', compact))
        self.play_btn.configure(image=self._pixel('play'), compound='left', padx=3, pady=1, highlightthickness=1)
        # Keep the transport stable when the caption changes to Pausar.
        self._caption(self.play_btn, 'Reproducir', self._pixel('play'))
        play_width = self.play_btn.winfo_reqwidth()
        self._caption(self.play_btn, 'Pausar', self._pixel('play'))
        pause_width = self.play_btn.winfo_reqwidth()
        self._caption(self.play_btn, 'Reproducir', self._pixel('play'))
        play_box.configure(width=max(play_width, pause_width),
                           height=self.play_btn.winfo_reqheight())
        self.play_btn.place(relwidth=1, relheight=1)
        self._fixed_buttons.append((self.play_btn, '#124e9e'))
        stop_btn = self._button(transport_left, 'Detener', self.stop_play,
                                bg='#f1e5e8', fg='#b43b4b', pad=8)
        stop_btn.configure(font=self._pixel_font('action', compact))
        stop_btn.configure(image=self._pixel('stop'), compound='left', padx=3, pady=1, highlightthickness=1)
        stop_btn.pack(side='left', padx=(0, 5), pady=4)
        self._fixed_buttons.append((stop_btn, '#70303d'))
        self._transport_buttons.extend((self.play_btn, stop_btn))

        # Stack current and total to conserve toolbar width at 125% DPI.
        clock = tk.Frame(transport_left, bg=TRANSPORT_BG)
        clock.pack(side='left', padx=(3, 5), pady=2)
        tk.Label(clock, text='TIEMPO', bg=TRANSPORT_BG, fg=MUTED,
                 font=('Segoe UI', 8, 'bold')).pack()
        self.time_entry = tk.Entry(clock, textvariable=self.time_var, width=11,
                                   justify='center', font=('Consolas', -13, 'bold'),
                                   bg='#ffffff', fg=TEXT, insertbackground=TEXT,
                                   bd=1, relief='solid')
        self.time_entry.pack(fill='x')
        self.time_total = tk.Label(clock, textvariable=self.duration_var, width=11,
                                   bg=TRANSPORT_BG, fg=TEXT, font=('Consolas', -12))
        self.time_total.pack(fill='x')
        self.time_entry.bind('<FocusIn>', self._begin_time_edit)
        self.time_entry.bind('<FocusOut>', self._finish_time_edit)
        self.time_entry.bind('<Return>', self._finish_time_edit)
        self.time_entry.bind('<Escape>', self._cancel_time_edit)
        ToolTip(self.time_entry, 'Posición: escribe MM:SS.cc o segundos y pulsa Intro')
        ToolTip(self.time_total, 'Duración de la composición (incluye el eco MIDI)')

        tk.Label(transport_left, text='BPM', bg=TRANSPORT_BG, fg=TEXT,
                 font=('Segoe UI', 10)).pack(side='left', padx=(4, 5))
        spin = tk.Spinbox(transport_left, from_=20, to=300, increment=1,
                          textvariable=self.tempo_var, width=4,
                          font=('Segoe UI', 10), bd=1, relief='solid',
                          justify='center', command=self.update_tempo)
        spin.pack(side='left', padx=(0, 7))
        spin.bind('<Return>', lambda e: self.update_tempo())
        spin.bind('<FocusOut>', lambda e: self.update_tempo())

        tk.Label(transport_left, text='Compás', bg=TRANSPORT_BG, fg=MUTED,
                 font=('Segoe UI', 9)).pack(side='left', padx=(5, 4))
        meter = ttk.Combobox(transport_left, textvariable=self.meter_var,
                             values=['2/4', '3/4', '4/4', '5/4', '6/8', '7/8'],
                             state='readonly', width=5, style='Composer.TCombobox')
        meter.pack(side='left', padx=(0, 7))
        meter.bind('<<ComboboxSelected>>', self.update_meter)

        tk.Label(transport_left, text='Div.', bg=TRANSPORT_BG, fg=MUTED,
                 font=('Segoe UI', 9)).pack(side='left', padx=(5, 4))
        grid = ttk.Combobox(transport_left, textvariable=self.grid_choice,
                            values=['1/4', '1/8', '1/16'], state='readonly',
                            width=5, style='Composer.TCombobox')
        grid.pack(side='left', padx=(0, 7))
        grid.bind('<<ComboboxSelected>>', lambda e: self.redraw())
        ToolTip(grid, 'División de la cuadrícula')

        zoom_box = tk.Frame(transport_left, bg=TRANSPORT_BG)
        zoom_box.pack(side='left', padx=(2, 4))
        tk.Label(zoom_box, text='Zoom', bg=TRANSPORT_BG, fg=TEXT,
                 font=('Segoe UI', 9, 'bold')).pack()
        self.zoom_scale = tk.Scale(
            zoom_box, from_=36, to=95, orient='horizontal', length=102 if compact else 142,
            showvalue=False, variable=self.zoom_var, command=lambda _x: self.redraw(),
            bd=0, highlightthickness=0, bg=TRANSPORT_BG, troughcolor='#b8c9df')
        self.zoom_scale.pack()
        self.zoom_icon = tk.Label(transport_left, image=self._pixel('zoom'), bg=TRANSPORT_BG, bd=0)
        self.zoom_icon.pack(side='left', padx=(0, 3))
        ToolTip(self.zoom_scale, 'Zoom horizontal del editor')
        ToolTip(self.zoom_icon, 'Zoom horizontal del editor')

        transport_right = tk.Frame(transport, bg=TRANSPORT_BG)
        self.transport_right = transport_right
        transport_right.pack(side='right', fill='y', padx=4)
        mode_group = tk.Frame(transport_right, bg=TRANSPORT_BG)
        mode_group.pack(side='left', fill='y')
        tk.Frame(mode_group, bg=BORDER, width=1).pack(side='left', fill='y', padx=(0, 10), pady=7)
        self.mode_buttons = []
        mode_specs = [
            ('Mario Paint', 'simple', 'mario'),
            ('Piano Roll', 'roll', 'roll'),
        ]
        for caption, value, icon_file in mode_specs:
            try:
                icon_image = self._pixel(icon_file)
                self._ui_icon_refs[value] = icon_image
            except (tk.TclError, OSError):
                icon_image = None
            fallback = '🍄  ' if value == 'simple' else '🎹  '
            options = dict(
                text=(caption if icon_image else fallback + caption),
                variable=self.mode, value=value, command=self.change_mode,
                indicatoron=False, bg='#f5f7fb', fg=TEXT, selectcolor='#cbdfff',
                relief='flat', activebackground='#dfeaff', activeforeground=TEXT,
                font=self._pixel_font('mode', compact),
                padx=4, pady=2,
                bd=0, highlightthickness=2, cursor='hand2',
            )
            if icon_image is not None:
                options.update(image=icon_image, compound='left')
            button = PixelRadio(mode_group, **options)
            button.pack(side='left', padx=(0, 4), pady=4)
            self.mode_buttons.append(button)
        self.modes_frame = mode_group  # compatibility alias; no extra toolbar row
        self.mode_help = None
        theme_group = tk.Frame(transport_right, bg=TRANSPORT_BG)
        theme_group.pack(side='left', padx=(3,0))
        self.moon_button = self._button(theme_group, '', lambda: self.set_theme('dark'), pad=1)
        self.moon_button.configure(image=self._pixel('moon', 1), padx=1, pady=1, highlightthickness=1)
        self.moon_button.pack(side='left')
        # Reserve the same pixel rectangle in both themes and with native text fallback.
        theme_label_box = tk.Frame(theme_group, bg=TRANSPORT_BG, width=82, height=36)
        theme_label_box.pack(side='left', padx=1)
        theme_label_box.pack_propagate(False)
        self.theme_button = self._button(theme_label_box, 'CLARO', self.toggle_theme, pad=2)
        self.theme_button.configure(font=self._pixel_font('action', True), pady=0,
                                    highlightthickness=1, highlightbackground='#7195c9')
        self.theme_button.place(x=0, y=0, relwidth=1, relheight=1)
        ToolTip(self.theme_button, 'Tema activo. Pulsa para cambiarlo.')
        self.sun_button = self._button(theme_group, '', lambda: self.set_theme('light'), pad=1)
        self.sun_button.configure(image=self._pixel('sun', 1), padx=1, pady=1, highlightthickness=1)
        self.sun_button.pack(side='left')
        ToolTip(self.moon_button,'Tema oscuro')
        ToolTip(self.sun_button,'Tema claro')
        self._transport_wrapped = None
        transport.bind('<Configure>', self._responsive_transport, add='+')

        # ── Instrument palette ─────────────────────────────────────────────
        pane = tk.Frame(self, bg=INSTRUMENT_BG,
                        highlightbackground=BORDER, highlightthickness=1)
        self.instrument_pane = pane
        pane.pack(side='top', fill='x', padx=0, pady=(3, 3))
        instruments = tk.Frame(pane, bg=INSTRUMENT_BG)
        self.instruments_frame = instruments
        instruments.pack(fill='x', padx=9, pady=1)
        group = tk.Frame(instruments, width=142, height=48, bg=INSTRUMENT_BG)
        group.pack(side='left', padx=(0, 5))
        self.instrument_title = tk.Label(group, text='INSTRUMENTOS', bg=INSTRUMENT_BG, fg=MUTED,
                                         font=self._pixel_font('heading', True))
        self.instrument_title.place(x=0, y=0, width=142, height=22)
        self.instrument_button = self._button(group, '', self.choose_instrument,
                                              bg='#1458b3', fg=WHITE, pad=2)
        self.instrument_button.configure(font=('Segoe UI', -11, 'bold'), pady=0)
        self.instrument_button.place(x=0, y=23, width=142, height=24)
        self._fixed_buttons.append((self.instrument_button, '#1458b3'))
        self._instrument_tip = ToolTip(self.instrument_button, '')
        self._instrument_font = tkfont.Font(self, font=self.instrument_button.cget('font'))
        # Uniform cells fill the available width. On narrow displays the
        # instrument palette scrolls independently instead of clipping buttons.
        palette_area = tk.Frame(instruments, bg=INSTRUMENT_BG)
        palette_area.pack(side='left', fill='both', expand=True)
        self.instrument_canvas = tk.Canvas(palette_area, height=54, bg=INSTRUMENT_BG,
                                           bd=0, highlightthickness=0, xscrollincrement=1)
        self.instrument_scroll = ttk.Scrollbar(palette_area, orient='horizontal',
                                              command=self.instrument_canvas.xview,
                                              style='Composer.Horizontal.TScrollbar')
        self.instrument_canvas.configure(xscrollcommand=self.instrument_scroll.set)
        self.instrument_canvas.pack(fill='x', expand=True)
        self.instrument_cells = tk.Frame(self.instrument_canvas, bg=INSTRUMENT_BG)
        self._instrument_window = self.instrument_canvas.create_window(0, 0, anchor='nw', window=self.instrument_cells)
        self.preset_buttons = []
        for index, (name, program, asset) in enumerate(PRESETS):
            icon_image = self._pixel(asset)
            self._instrument_icon_refs[name] = icon_image
            btn = self._button(self.instrument_cells, name, lambda p=program, n=name: self.choose_preset(p,n),
                               bg=INSTRUMENT_BUTTON, fg=TEXT, pad=0)
            btn.configure(image=icon_image, compound='top', font=('Segoe UI', 9), padx=0, pady=1, highlightthickness=1)
            btn.grid(row=0, column=index, sticky='nsew', padx=1, pady=1)
            self.instrument_cells.grid_columnconfigure(index, weight=1, uniform='instrument')
            self.preset_buttons.append((btn, program))
            ToolTip(btn, name)
            for seq in ('<MouseWheel>', '<Shift-MouseWheel>', '<Button-4>', '<Button-5>'):
                btn.bind(seq, self._instrument_wheel)
        self.instrument_canvas.bind('<Configure>', self._layout_instruments)
        for seq in ('<MouseWheel>', '<Shift-MouseWheel>', '<Button-4>', '<Button-5>'):
            self.instrument_canvas.bind(seq, self._instrument_wheel)
        self.instrument_help_label = None

        # ── Active track, note tools and Smart Scale in a single row ───────
        tracks_bar = tk.Frame(self, bg=BG)
        self.tracks_bar = tracks_bar
        track_outer = tracks_bar
        track_outer.pack(side='top', fill='x', padx=17, pady=(0, 4 if compact else 6))
        tracks_bar = tk.Frame(track_outer, bg=BG)
        self.track_tools = tracks_bar
        tracks_bar.pack(side='left', fill='y')
        self.track_heading = tk.Label(tracks_bar, text='Pista\nactiva', bg=BG, fg=TEXT,
                                      font=('Segoe UI Semibold', 9 if compact else 10),
                                      justify='center')
        self.track_heading.pack(side='left', padx=(0, 7))
        self.tracks_combo = ttk.Combobox(
            tracks_bar, textvariable=self.track_var, state='readonly',
            width=25 if not narrow else 19, style='Composer.TCombobox')
        self.tracks_combo.pack(side='left', padx=(0, 4))
        self.tracks_combo.bind('<<ComboboxSelected>>', self.switch_track)

        self.create_track_button = self._button(tracks_bar, 'Crear pista', self.add_track, bg='#1458b3', fg=WHITE, pad=5)
        self.create_track_button.configure(image=self._pixel('plus'),compound='left',font=('Segoe UI Semibold', 10), pady=3, highlightthickness=1)
        self.create_track_button.pack(side='left', padx=3)
        self.delete_track_button = self._button(tracks_bar, 'Eliminar pista', self.delete_track, bg='#a91e2c', fg=WHITE, pad=5)
        self.delete_track_button.configure(image=self._pixel('cross'),compound='left',font=('Segoe UI Semibold', 10), pady=3, highlightthickness=1)
        self.delete_track_button.pack(side='left', padx=3)
        ToolTip(self.create_track_button,'Crear una pista nueva')
        ToolTip(self.delete_track_button,'Eliminar la pista activa')

        tk.Frame(tracks_bar, bg=BORDER, width=1).pack(side='left', fill='y', padx=7, pady=3)
        self.duration_label = tk.Label(tracks_bar, text='Duración:', bg=BG, fg=MUTED,
                                       font=('Segoe UI', 9))
        self.duration_label.pack(side='left', padx=(0, 4))
        self.length_combo = ttk.Combobox(
            tracks_bar, textvariable=self.length_choice,
            values=['1/16', '1/8', '1/4', '1/2', '1', '2 compases'],
            state='readonly', width=7, style='Composer.TCombobox')
        self.length_combo.pack(side='left', padx=(0, 7))

        self.velocity_label = tk.Label(tracks_bar, text='Velocidad:', bg=BG, fg=MUTED,
                                       font=('Segoe UI', 9))
        self.velocity_label.pack(side='left', padx=(3, 3))
        self.vel_scale = tk.Scale(
            tracks_bar, from_=1, to=127, orient='horizontal',
            length=105 if compact else 122, variable=self.velocity_var,
            command=self.change_velocity, bd=0, showvalue=True, bg=BG,
            highlightthickness=0, troughcolor='#b8cbe5', font=('Segoe UI', 8),
            sliderlength=14, width=10)
        self.vel_scale.pack(side='left', padx=(0, 6))

        tracks_bar = tk.Frame(track_outer, bg=BG)
        self.smart_tools = tracks_bar
        tracks_bar.pack(side='right', fill='y')
        tk.Frame(tracks_bar, bg=BORDER, width=1).pack(side='left', fill='y', padx=4, pady=3)
        self.smart_scale_label = tk.Label(tracks_bar, text='SMART SCALE', bg=BG, fg=MUTED,
                                           font=('Segoe UI Semibold', 9 if compact else 10))
        self.smart_scale_label.pack(side='left', padx=(0, 3))
        self.smart_view_check = PixelCheck(
            tracks_bar, text='', variable=self.smart_view_var,
            command=self._on_scale_control_changed, bg=BG, fg=TEXT,
            activebackground=BG, activeforeground=TEXT, selectcolor=WHITE,
            font=('Segoe UI', 8), bd=0, highlightthickness=0, padx=0, width=2)
        self.smart_view_check.configure(width=2, padx=1)
        self.smart_view_check.pack(side='left', padx=(0, 3))

        tk.Label(tracks_bar, text='Tónica', bg=BG, fg=TEXT,
                 font=('Segoe UI', 8)).pack(side='left', padx=(0, 3))
        self.scale_root_combo = ttk.Combobox(
            tracks_bar, textvariable=self.scale_root_var,
            values=list(PITCH_CLASSES), state='readonly', width=4,
            style='Composer.TCombobox')
        self.scale_root_combo.pack(side='left', padx=(0, 6))
        self.scale_root_combo.bind('<<ComboboxSelected>>', self._on_scale_control_changed)

        tk.Label(tracks_bar, text='Escala', bg=BG, fg=TEXT,
                 font=('Segoe UI', 8)).pack(side='left', padx=(0, 3))
        self.scale_type_combo = ttk.Combobox(
            tracks_bar, textvariable=self.scale_type_var,
            values=list(DISPLAY_SCALE_NAMES), state='readonly',
            width=16 if not narrow else 12, style='Composer.TCombobox')
        self.scale_type_combo.pack(side='left', padx=(0, 6))
        self.scale_type_combo.bind('<<ComboboxSelected>>', self._on_scale_control_changed)

        self.snap_check = PixelCheck(
            tracks_bar, text='Ajustar al colocar/mover', variable=self.snap_to_scale_var,
            command=self._on_scale_control_changed, bg=BG, fg=TEXT,
            activebackground=BG, activeforeground=TEXT, selectcolor=WHITE,
            font=('Segoe UI', 8), bd=0, highlightthickness=0, padx=0)
        self.snap_check.pack(side='left', padx=(0, 5))

        self.adjust_note_button = self._button(
            tracks_bar, '♫ Nota', self.apply_selected_note_scale,
            bg='#2f67c7', fg=WHITE, pad=7)
        self.adjust_note_button.configure(
            font=('Segoe UI Semibold', 9 if compact else 10),
            activebackground='#2453a6', activeforeground=WHITE, pady=4)
        self.adjust_note_button.pack(side='left', padx=3)
        self.adjust_track_button = self._button(
            tracks_bar, '≋ Pista', self.apply_track_scale,
            bg='#7352a5', fg=WHITE, pad=7)
        self.adjust_track_button.configure(
            font=('Segoe UI Semibold', 9 if compact else 10),
            activebackground='#5d4288', activeforeground=WHITE, pady=4)
        self.adjust_track_button.pack(side='left', padx=3)
        # Compatibility alias: Smart Scale now shares the track-tools row.
        ToolTip(self.adjust_note_button,'Ajustar la nota seleccionada a la escala de la pista')
        ToolTip(self.adjust_track_button,'Ajustar todas las notas de la pista activa a su escala')
        ToolTip(self.smart_view_check,'Resaltar las notas de la escala')
        ToolTip(self.snap_check,'Ajustar las notas nuevas o movidas a la escala')
        self.scale_bar = track_outer
        self._toolbar_compact_active = None
        self._track_wrapped = None
        track_outer.bind('<Configure>', self._responsive_track_toolbar, add='+')

        # ── Status row ─────────────────────────────────────────────────────
        bottom = tk.Frame(self, bg=BG)
        self.bottom_frame = bottom
        bottom.pack(side='bottom', fill='x', padx=17, pady=(0, 4 if compact else 8))
        self.mixer_button = self._button(bottom, 'MOSTRAR MIXER', self.toggle_mixer, bg='#7626a9', fg=WHITE, pad=4)
        self.mixer_button.configure(image=self._pixel('mixer', 1), compound='left', font=self._pixel_font('heading', True), pady=1)
        self._fixed_buttons.append((self.mixer_button, '#7626a9'))
        self.status_label = tk.Label(bottom, textvariable=self.status_var, bg=BG, fg=MUTED,
                 font=('Segoe UI', 8 if compact else 9), anchor='w')
        self.shortcuts_label = tk.Label(
            bottom,
            text=('Ctrl+0 ajustar' if narrow else
                  'Ctrl+S guardar · Ctrl+O abrir · Ctrl+Z deshacer · Ctrl+0 ajustar ventana · Supr borrar'),
            bg=BG, fg=MUTED, font=('Segoe UI', 8), anchor='e')
        self.shortcuts_label.pack(side='right')
        self.status_label.pack(side='left', fill='x', expand=True)

        # ── Main editor + permanently integrated Mixer dock ───────────────
        self.workspace = tk.PanedWindow(
            self, orient='vertical', bg=BG, bd=0, sashwidth=7,
            sashrelief='flat', showhandle=False, opaqueresize=False,
            proxybackground='#6585ad', proxyrelief='flat', proxyborderwidth=0)
        self.workspace.pack(fill='both', expand=True, padx=16,
                            pady=(0, 3 if compact else 5))
        editor_frame = tk.Frame(
            self.workspace, bg=WHITE,
            highlightbackground=BORDER, highlightthickness=1)
        self.editor_frame = editor_frame
        self.workspace.add(editor_frame, minsize=self._editor_min_height, stretch='always')

        pitch_area = tk.Frame(editor_frame, bg='#e9eff7', width=70)
        pitch_area.pack(side='left', fill='y')
        pitch_title = tk.Frame(pitch_area, width=70, height=31)
        pitch_title.pack(side='top', fill='x')
        pitch_title.pack_propagate(False)
        self.note_title = tk.Label(pitch_title, text='NOTA', bg='#dbe5f1', fg=MUTED,
                                   font=self._pixel_font('heading', True))
        self.note_title.pack(fill='both', expand=True)
        self.pitch_canvas = tk.Canvas(
            pitch_area, width=70, bg='#e9eff7', highlightthickness=0, bd=0)
        self.pitch_canvas.pack(side='top', fill='both', expand=True)

        outer = tk.Frame(editor_frame, bg=WHITE)
        outer.pack(side='left', fill='both', expand=True)
        self.ruler = tk.Canvas(
            outer, height=31, bg='#f0f4fa', highlightthickness=0,
            bd=0, cursor='hand2')
        self.ruler.pack(side='top', fill='x')
        self.ruler.bind('<Button-1>', self.ruler_click)
        self.canvas = tk.Canvas(
            outer, bg=WHITE, highlightthickness=0, bd=0, cursor='crosshair')
        self.ybar = ttk.Scrollbar(
            editor_frame, orient='vertical', command=self._scroll_y,
            style='Composer.Vertical.TScrollbar')
        self.ybar.pack(side='right', fill='y')
        self.xbar = ttk.Scrollbar(
            outer, orient='horizontal', command=self._scroll_x,
            style='Composer.Horizontal.TScrollbar')
        self.xbar.pack(side='bottom', fill='x')
        self.canvas.pack(side='top', fill='both', expand=True)
        self.canvas.configure(
            xscrollcommand=self._xscrollbar_sync, yscrollcommand=self._scrollbar_sync)
        self.canvas.bind('<ButtonPress-1>', self.mouse_down)
        self.canvas.bind('<B1-Motion>', self.mouse_move)
        self.canvas.bind('<ButtonRelease-1>', self.mouse_up)
        self.canvas.bind('<Button-3>', self.mouse_delete)
        self.canvas.bind('<MouseWheel>', self.scroll_wheel)
        self.pitch_canvas.bind('<MouseWheel>', self.scroll_wheel)
        self.canvas.bind('<Button-4>', lambda e: self._scroll_y('scroll', -2, 'units'))
        self.canvas.bind('<Button-5>', lambda e: self._scroll_y('scroll', 2, 'units'))

        self.mixer_panel = MixerPanel(self.workspace, self)
        if self.mixer_visible:
            self._add_mixer_pane()
        self._sync_mixer_button()


    def _layout_instruments(self, event=None):
        width = max(1, self.instrument_canvas.winfo_width())
        cell = max(70, max(btn.winfo_reqwidth() for btn, _ in self.preset_buttons) + 2)
        # Whole-cell widths, including on fractional DPI layouts.
        cell = max(cell, width // len(self.preset_buttons))
        total = cell * len(self.preset_buttons)
        height = max(54, max(btn.winfo_reqheight() for btn, _ in self.preset_buttons) + 2)
        self.instrument_canvas.configure(height=height, scrollregion=(0, 0, max(total, width), height))
        self.instrument_canvas.itemconfigure(self._instrument_window, width=total, height=height)
        if total > width:
            if not self.instrument_scroll.winfo_manager():
                self.instrument_scroll.pack(fill='x')
        else:
            self.instrument_scroll.pack_forget()
            self.instrument_canvas.xview_moveto(0)

    def _instrument_wheel(self, event):
        first, last = self.instrument_canvas.xview()
        if last - first < .999:
            direction = -1 if event.delta > 0 or event.num == 4 else 1
            self.instrument_canvas.xview_scroll(direction * 75, 'units')
        return 'break'

    def _responsive_header(self, event=None):
        if not hasattr(self,'brand_title_label'):
            return
        width = int(event.width if event else self.header_frame.winfo_width())
        # Select a layout by actual measured text and icon widths, not DPI guesses.
        if getattr(self, '_header_last_width', None) == width:
            return
        self._header_last_width = width
        if hasattr(self,'shortcuts_label'):
            self.shortcuts_label.configure(text='Ctrl+0 ajustar' if width < 1100 else 'Ctrl+S guardar · Ctrl+O abrir · Ctrl+Z deshacer · Ctrl+0 ajustar ventana · Supr borrar')
        for mode, captions, logo in (
                ('wide' if width >= 1450 else 'compact', ('Nuevo proyecto','Abrir archivo','Guardar proyecto','Exportar'), 'logo' if width >= 1450 else 'logo_small'),
                ('micro', ('Nuevo','Abrir','Guardar','Exportar'), 'logo_small'),
                ('icons', ('','','',''), 'logo_small'),
                ('tiny', ('','','',''), 'app')):
            for button, caption in zip(self._action_buttons,captions):
                button.configure(font=self._pixel_font('action', mode != 'wide'), padx=2)
                self._caption(button, caption, button._icon)
            self.brand_title_label.configure(image=self._pixel(logo))
            if logo == 'app':
                self.brand_version_label.place_forget()
            elif not self.brand_version_label.winfo_manager():
                self.brand_version_label.place(relx=1, x=-1, y=0, anchor='ne')
            needed = sum(b.winfo_reqwidth()+7 for b in self._header_buttons) + self.brand_title_label.winfo_reqwidth() + 30
            if needed <= width or mode == 'tiny':
                self._header_layout_mode = mode
                break

    def _responsive_transport(self, event=None):
        if not hasattr(self,'transport_right'):
            return
        width = int(event.width if event else self.transport_frame.winfo_width())
        scale = self._large_accessory_scale()
        if getattr(self, '_accessory_scale', None) != scale:
            self._accessory_scale = scale
            self._sync_theme_buttons()
            if hasattr(self, 'mixer_button'):
                self._caption(self.mixer_button, self.mixer_button.cget('text'), self._pixel('mixer', scale))
        # Keep a single transport row on narrower desktops: reduce padding
        # and use the original 1x mode sprites instead of fractional scaling.
        small = width < 1450
        if getattr(self, '_transport_dense', None) != small:
            self._transport_dense = small
            if not hasattr(self, '_transport_pads'):
                self._transport_pads = {w: w.pack_info()['padx']
                                        for w in self.transport_left.pack_slaves()
                                        if w is not self.zoom_icon}
            for w, pad in self._transport_pads.items():
                w.pack_configure(padx=2 if small else pad)
            self.zoom_scale.configure(length=102 if small else 142)
            if small:
                self.zoom_icon.pack_forget()
            else:
                self.zoom_icon.pack(side='left', padx=(0, 3))
            for button, name in zip(self.mode_buttons, ('mario', 'roll')):
                icon = self._pixel(name, 1 if small else 2)
                self._ui_icon_refs[button.cget('value')] = icon
                self._caption(button, button.cget('text'), icon)
            if getattr(self, '_transport_layout_job', None) is None:
                self._transport_layout_job = self.after_idle(self._finish_transport_layout)
        wrapped = width < self.transport_left.winfo_reqwidth()+self.transport_right.winfo_reqwidth()+14
        if wrapped == self._transport_wrapped:
            return
        self._transport_wrapped = wrapped
        self.transport_left.pack_forget(); self.transport_right.pack_forget()
        self.transport_left.pack(side='top' if wrapped else 'left', anchor='w')
        self.transport_right.pack(side='top' if wrapped else 'right', anchor='e', padx=4)

    def _finish_transport_layout(self):
        self._transport_layout_job = None
        self._responsive_transport()

    def _responsive_track_toolbar(self, event=None):
        if not hasattr(self,'smart_tools'):
            return
        width = int(event.width if event else self.tracks_bar.winfo_width())
        mode = 'micro' if width < 1200 else ('compact' if width < 1535 else 'wide')
        if mode != self._toolbar_compact_active:
            self._toolbar_compact_active = mode
            wide = mode=='wide'
            self.tracks_combo.configure(width=22 if wide else 15)
            self.duration_label.configure(text='Duración:' if wide else 'Dur.:')
            self.length_combo.configure(width=6 if wide else 4)
            self.velocity_label.configure(text='Velocidad:' if wide else 'Vel.:')
            self.vel_scale.configure(length=105 if wide else 62)
            self.scale_root_combo.configure(width=3 if wide else 2)
            self.scale_type_combo.configure(width=13 if wide else 9)
            self.snap_check.configure(text='Ajustar escala', font=('Segoe UI',8))
            self.smart_scale_label.configure(text='SMART SCALE')
            self.adjust_note_button.configure(text='♫ Nota', padx=5, font=('Segoe UI Semibold', 11))
            self.adjust_track_button.configure(text='≋ Pista', padx=5, font=('Segoe UI Semibold', 11))
            self.create_track_button.configure(text='Crear pista', padx=3)
            self.delete_track_button.configure(text='Eliminar pista', padx=3)
        self.track_tools.update_idletasks()
        wrapped = width < self.track_tools.winfo_reqwidth()+self.smart_tools.winfo_reqwidth()+4
        if wrapped != self._track_wrapped:
            self._track_wrapped = wrapped
            self.track_tools.pack_forget(); self.smart_tools.pack_forget()
            self.track_tools.pack(side='top' if wrapped else 'left', anchor='w')
            self.smart_tools.pack(side='top' if wrapped else 'right', anchor='e')

    def _bind_keys(self):
        self.bind_all("<Control-n>", lambda e: self.new_project())
        self.bind_all("<Control-o>", lambda e: self.open_any())
        self.bind_all("<Control-s>", lambda e: self.save_any())
        self.bind_all("<Control-Shift-S>", lambda e: self.export_file())
        self.bind_all("<Control-z>", lambda e: self.undo() if e.widget is not self.time_entry else None)
        self.bind_all("<Control-y>", lambda e: self.redo() if e.widget is not self.time_entry else None)
        self.bind_all("<Delete>", lambda e: self.delete_selected() if not isinstance(e.widget, (tk.Entry, tk.Spinbox, ttk.Combobox)) else None)
        self.bind_all("<Escape>", lambda e: self.stop_play())
        self.bind_all("<Control-d>", lambda e: self.duplicate_selected())
        self.bind_all("<Control-m>", lambda e: self.toggle_mixer())
        self.bind_all("<Control-t>", lambda e: self.toggle_theme())
        self.bind_all("<Control-Key-0>", lambda e: self.fit_window_to_screen())
        self.bind_all("<Control-Shift-v>", lambda e: self.toggle_smart_view())
        # Space toggles transport except when typing into entry/spinbox.
        self.bind_all("<space>", self.space_key)

    def space_key(self, event):
        if isinstance(event.widget, (tk.Entry, tk.Spinbox, ttk.Combobox)):
            return
        self.toggle_play()
        return "break"

    @property
    def pps(self):
        return self.zoom_var.get()

    @property
    def height_all(self):
        return self.head_h + (self.max_pitch - self.min_pitch + 1) * self.row_h

    @property
    def beat_per_bar(self):
        return self.project.numerator * 4 / self.project.denominator

    @property
    def bar_ticks(self):
        return round(PPQ * self.beat_per_bar)

    @property
    def grid_ticks(self):
        return {"1/4": 480, "1/8": 240, "1/16": 120}.get(self.grid_choice.get(), 240)

    def track(self):
        return next((t for t in self.project.tracks if t.id == self.active_track_id), self.project.tracks[0])

    def _snap_track_pitch(self, track, pitch):
        if not getattr(track, "snap_to_scale", False):
            return max(self.min_pitch, min(self.max_pitch, int(pitch)))
        return snap_pitch(pitch, track.scale_root, track.scale_type,
                          minimum=self.min_pitch, maximum=self.max_pitch)

    def _refresh_scale_controls(self):
        if not hasattr(self, "scale_root_combo"):
            return
        t = self.track()
        self._updating_scale_controls = True
        try:
            self.scale_root_var.set(PITCH_CLASSES[t.scale_root])
            self.scale_type_var.set(SCALE_LABELS[t.scale_type])
            self.smart_view_var.set(t.smart_view)
            self.snap_to_scale_var.set(t.snap_to_scale)
        finally:
            self._updating_scale_controls = False

    def _on_scale_control_changed(self, _event=None):
        if self._updating_scale_controls:
            return
        t = self.track()
        try:
            root = PITCH_CLASSES.index(self.scale_root_var.get())
            scale = DISPLAY_TO_SCALE[self.scale_type_var.get()]
            if scale not in SCALE_NAMES:
                return
        except (ValueError, tk.TclError):
            return
        new_values = (root, scale, bool(self.smart_view_var.get()),
                      bool(self.snap_to_scale_var.get()))
        old_values = (t.scale_root, t.scale_type, t.smart_view, t.snap_to_scale)
        if new_values == old_values:
            return
        self.push_undo()
        t.scale_root, t.scale_type, t.smart_view, t.snap_to_scale = new_values
        self._grid_cache_key = None
        self._mark_dirty()
        self.redraw()
        self.status_var.set(f"Smart Scale de {t.name}: {PITCH_CLASSES[root]} {SCALE_LABELS[scale]}" +
                            (" · Smart View activo" if t.smart_view else "") +
                            (" · Ajuste automático activo" if t.snap_to_scale else ""))

    def toggle_smart_view(self):
        t = self.track()
        self.smart_view_var.set(not t.smart_view)
        self._on_scale_control_changed()

    def apply_selected_note_scale(self):
        if self.selected_note_id is None:
            messagebox.showinfo("Smart Scale", "Selecciona primero una nota.")
            return
        for t in self.project.tracks:
            for n in t.notes:
                if n.id == self.selected_note_id:
                    pitch = snap_pitch(n.pitch, t.scale_root, t.scale_type,
                                       minimum=self.min_pitch, maximum=self.max_pitch)
                    if pitch == n.pitch:
                        self.status_var.set(f"La nota ya pertenece a {PITCH_CLASSES[t.scale_root]} {SCALE_LABELS[t.scale_type]}.")
                        return
                    self.push_undo()
                    old = n.pitch
                    n.pitch = pitch
                    self._mark_dirty()
                    self.redraw()
                    self.status_var.set(f"Nota ajustada: MIDI {old} → {pitch} ({PITCH_CLASSES[t.scale_root]} {SCALE_LABELS[t.scale_type]}).")
                    return
        self.selected_note_id = None

    def apply_track_scale(self):
        t = self.track()
        changes = []
        for n in t.notes:
            pitch = snap_pitch(n.pitch, t.scale_root, t.scale_type,
                               minimum=self.min_pitch, maximum=self.max_pitch)
            if pitch != n.pitch:
                changes.append((n, pitch))
        if not changes:
            self.status_var.set(f"Todas las notas de {t.name} ya pertenecen a la escala seleccionada.")
            return
        self.push_undo()
        for note, pitch in changes:
            note.pitch = pitch
        self._mark_dirty()
        self.redraw()
        self.status_var.set(f"{len(changes)} nota(s) de {t.name} ajustadas a {PITCH_CLASSES[t.scale_root]} {SCALE_LABELS[t.scale_type]}.")

    def _pitch_y(self, pitch):
        return self.head_h + (self.max_pitch - pitch + 0.5) * self.row_h

    def _y_pitch(self, y):
        return max(self.min_pitch, min(self.max_pitch, self.max_pitch - int((y - self.head_h) // self.row_h)))

    def _x_tick(self, x):
        return max(0, int(round(x / self.pps * PPQ / self.grid_ticks)) * self.grid_ticks)

    def _tick_x(self, tick):
        return tick * self.pps / PPQ

    def _new_note_id(self):
        n = self.note_id_counter
        self.note_id_counter += 1
        return n

    def _initial_view(self):
        # Center C4-C5 in view when launching, without shifting the timeline.
        ypos = self._pitch_y(66) - max(0, self.canvas.winfo_height() / 2)
        self._scroll_y("moveto", max(0.0, ypos / self.height_all))

    def _xscrollbar_sync(self, first, last):
        self.xbar.set(first, last)
        self.ruler.xview_moveto(float(first))

    def _scroll_x(self, *args):
        self.canvas.xview(*args)
        self.ruler.xview(*args)

    def _refresh_clock(self):
        if not self._time_editing:
            current = format_time(self.playhead_tick, self.project.bpm)
            if self.time_var.get() != current:
                self.time_var.set(current)
        total = '/ ' + format_time(self.composition_ticks, self.project.bpm)
        if self.duration_var.get() != total:
            self.duration_var.set(total)

    def _begin_time_edit(self, event=None):
        self._time_editing = True
        self._time_original = self.time_var.get()
        self.time_entry.selection_range(0, 'end')

    def _finish_time_edit(self, event=None):
        if self._time_editing:
            self._time_editing = False
            value = self.time_var.get()
            if value != self._time_original:
                try:
                    tick = parse_time(value, self.project.bpm)
                    # Allow the unused portion of the editor for composition,
                    # but never seek outside its actual scrollable timeline.
                    limit = max(self.composition_ticks, self.bars * self.bar_ticks)
                    if tick > limit:
                        raise ValueError('La posición está fuera de la cuadrícula.')
                    self._seek_to_tick(tick)
                except ValueError as exc:
                    self.status_var.set('Tiempo no válido · ' + str(exc))
            self._refresh_clock()
        if event is not None and event.keysym == 'Return':
            self.canvas.focus_set()
        return 'break'

    def _cancel_time_edit(self, event=None):
        self._time_editing = False
        self._refresh_clock()
        self.canvas.focus_set()
        return 'break'

    def _position_playhead(self, tick, reveal=False):
        self.playhead_tick = max(0, int(tick))
        if hasattr(self, 'playhead'):
            x = self._tick_x(self.playhead_tick)
            self.canvas.coords(self.playhead, x, self.head_h, x, self.height_all)
            if reveal:
                left = self.canvas.canvasx(0)
                right = self.canvas.canvasx(self.canvas.winfo_width())
                width = self._tick_x(self.bars * self.bar_ticks)
                if width and (x < left or x > right-30):
                    self._scroll_x('moveto', max(0, min(1, (x-40)/width)))
        self._refresh_clock()

    def _seek_to_tick(self, tick):
        resume = self.playing
        self._halt_transport()
        self._position_playhead(tick, reveal=True)
        if resume and tick < self.composition_ticks:
            self.start_play()
        else:
            self.status_var.set('Posición · ' + format_time(tick, self.project.bpm))

    def ruler_click(self, event):
        if self._time_editing:
            self._cancel_time_edit()
        self._seek_to_tick(self._x_tick(self.ruler.canvasx(event.x)))

    def _scrollbar_sync(self, first, last):
        self.ybar.set(first, last)
        self.pitch_canvas.yview_moveto(float(first))

    def _scroll_y(self, *args):
        self.canvas.yview(*args)
        self.pitch_canvas.yview(*args)

    def scroll_wheel(self, event):
        amount = -1 if event.delta > 0 else 1
        if event.state & 0x1:
            self._scroll_x("scroll", amount * 4, "units")
        else:
            self._scroll_y("scroll", amount * 3, "units")
        return "break"

    def request_redraw(self):
        """At most ~40 editor redraws/second during a fast drag."""
        if self._redraw_job is None:
            self._redraw_job = self.after(25, self._complete_redraw)

    def _complete_redraw(self):
        self._redraw_job = None
        self.redraw()

    def redraw(self):
        if not hasattr(self, "canvas"):
            return
        x0, y0 = self.canvas.xview(), self.canvas.yview()
        c = self.canvas
        self.composition_ticks = duration_ticks(self.project)
        self._refresh_clock()
        max_tick = max(self.composition_ticks, self.playhead_tick)
        bars_needed = math.ceil(max_tick / max(1, self.bar_ticks)) + 4
        self.bars = max(64, bars_needed)
        width = self._tick_x(self.bars * self.bar_ticks)
        height = self.height_all
        active = self.track()
        key = (self.bars, self.bar_ticks, self.grid_ticks, self.pps,
               self.row_h, self.head_h, self.min_pitch, self.max_pitch, self.theme_name,
               active.scale_root, active.scale_type, active.smart_view)
        grid_changed = key != self._grid_cache_key
        if grid_changed:
            c.delete("all")
            self.pitch_canvas.delete("all")
            self.ruler.delete("all")
            self._grid_cache_key = key
        else:
            # Preserve background/ruler objects during every note move. With
            # large MIDI files rebuilding the complete 128-key grid at every
            # mouse-motion event was responsible for obvious UI stalls.
            c.delete('note')
            c.delete('head')
        c.configure(scrollregion=(0, 0, width, height))
        self.pitch_canvas.configure(scrollregion=(0, 0, 70, height))
        self.ruler.configure(scrollregion=(0, 0, width, 31))
        if grid_changed:
            self.ruler.create_rectangle(0, 0, width, 31, fill=self.theme_paint("#f0f4fa"), outline="")
            smart_pcs = allowed_pitch_classes(active.scale_root, active.scale_type)
            for pitch in range(self.max_pitch, self.min_pitch-1, -1):
                cy = self._pitch_y(pitch)
                y1, y2 = cy - self.row_h/2, cy + self.row_h/2
                pc = pitch % 12
                if active.smart_view:
                    # Smart View highlights scale tones, emphasizes the tonic,
                    # and dims (but never hides) chromatic rows.
                    if self.theme_name == 'dark':
                        row_fill = ('#31547a' if pc == active.scale_root else
                                    '#263d59' if pc in smart_pcs else '#19283b')
                        key_fill = ('#365d87' if pc == active.scale_root else
                                    '#2a425f' if pc in smart_pcs else '#1b2b40')
                        label_fill = ('#ffffff' if pc == active.scale_root else
                                      '#d5e3f4' if pc in smart_pcs else '#71849b')
                    else:
                        row_fill = ('#dceaff' if pc == active.scale_root else
                                    '#edf4ff' if pc in smart_pcs else '#f3f5f8')
                        key_fill = ('#c8dcf8' if pc == active.scale_root else
                                    '#e1ebf8' if pc in smart_pcs else '#e9edf2')
                        label_fill = ('#245cbb' if pc == active.scale_root else
                                      '#49617f' if pc in smart_pcs else '#a0aaba')
                    c.create_rectangle(0, y1, width, y2, fill=row_fill, outline="")
                    self.pitch_canvas.create_rectangle(0, y1, 70, y2, fill=key_fill, outline="")
                else:
                    if pc in (1, 3, 6, 8, 10):
                        c.create_rectangle(0, y1, width, y2, fill=self.theme_paint("#f8fafd"), outline="")
                        self.pitch_canvas.create_rectangle(0, y1, 70, y2, fill=self.theme_paint("#dfe8f3"), outline="")
                    elif pc == 0:
                        c.create_rectangle(0, y1, width, y2, fill=self.theme_paint("#f0f5fe"), outline="")
                        self.pitch_canvas.create_rectangle(0, y1, 70, y2, fill=self.theme_paint("#cfdcf0"), outline="")
                    label_fill = self.theme_paint(TEXT if pc == 0 else MUTED)
                c.create_line(0, y2, width, y2, fill=self.theme_paint(GRID_BEAT if pc == 0 else GRID), width=1)
                self.pitch_canvas.create_line(0, y2, 70, y2, fill=self.theme_paint("#cbd6e6"))
                pname = PITCHES[pc] + str(pitch//12 - 1)
                self.pitch_canvas.create_text(56, cy, text=pname, fill=label_fill,
                                              anchor="e", font=("Segoe UI Semibold" if pc == active.scale_root or pc == 0 else "Segoe UI", 9))
            beatstep = self.grid_ticks
            total = self.bars * self.bar_ticks
            for tick in range(0, total + 1, beatstep):
                x = self._tick_x(tick)
                is_bar = tick % self.bar_ticks == 0
                is_beat = tick % PPQ == 0
                color = self.theme_paint("#9fb2ce" if is_bar else GRID_BEAT if is_beat else GRID)
                c.create_line(x, self.head_h, x, height, fill=color, width=2 if is_bar else 1)
                if is_bar:
                    self.ruler.create_line(x, 0, x, 31, fill=self.theme_paint("#9fb2ce"), width=2)
                    self.ruler.create_text(x+6, 16, text=str(tick//self.bar_ticks+1),
                                           fill=self.theme_paint(TEXT), anchor="w", font=("Segoe UI Semibold", 10))
                elif is_beat:
                    self.ruler.create_line(x, 25, x, 31, fill=self.theme_paint(GRID_BEAT))
        # The note layers change frequently, so redraw them without rebuilding
        # the long, static grid or pitch labels.
        previous_sprites = self._note_sprites
        self._note_sprites = {}
        for t in self.project.tracks:
            if t.id != self.active_track_id:
                symbol = symbol_for_track(t)
                for n in t.notes:
                    self._draw_note(t, n, muted=True, symbol=symbol, prior=previous_sprites)
        active = self.track()
        symbol = symbol_for_track(active)
        for n in active.notes:
            self._draw_note(active, n, muted=False, symbol=symbol, prior=previous_sprites)
        self.playhead = c.create_line(self._tick_x(self.playhead_tick), self.head_h,
                                      self._tick_x(self.playhead_tick), height,
                                      fill=self.theme_paint(RED), width=2, tags=("head",))
        c.tag_raise("head")
        c.xview_moveto(x0[0])
        self.ruler.xview_moveto(x0[0])
        c.yview_moveto(y0[0])
        self.pitch_canvas.yview_moveto(y0[0])
        self._refresh_preset_highlight()

    def _draw_note(self, t, n, muted, symbol=None, prior=None):
        c = self.canvas
        cy = self._pitch_y(n.pitch)
        x = self._tick_x(n.start)
        end = self._tick_x(n.start+n.length)
        chosen = n.id == self.selected_note_id
        fill = (self.theme_paint("#b4c0d1") if t.mute else
                mix_hex(t.color, (DARK if self.theme_name == "dark" else LIGHT)["panel"], .30) if muted else t.color)
        out_of_scale = t.smart_view and not is_pitch_in_scale(n.pitch, t.scale_root, t.scale_type)
        note_outline = ("#d48b35" if self.theme_name == "light" else "#ffc16b") if out_of_scale else None
        tag = f"note:{n.id}"
        common = ("note", tag)
        if self.mode.get() == "simple":
            # Instrument-shaped original pixels. One canvas image per
            # notehead, shared by every matching note. Both color and shape
            # identify the track; duration remains the dotted horizontal tail.
            symbol = symbol or symbol_for_track(t)
            scale = sprite_scale(self.pps*self.grid_ticks/PPQ, self.row_h)
            size = 9*scale
            left = round(x) + (2 if self.pps*self.grid_ticks/PPQ >= size + 2 else 0)
            top = int(cy - size/2)
            edge = sprite_edge(fill, self.theme_name)
            key = (symbol, fill, edge, scale)
            image = self._note_sprites.get(key)
            if image is None:
                image = (prior or {}).get(key)
                if image is None:
                    image = make_sprite(self, symbol, fill, edge, scale)
                self._note_sprites[key] = image
            if n.length > self.grid_ticks and end > left+size:
                c.create_line(left+size//2, cy+5, end-2, cy+5,
                              fill=fill, width=3, dash=(5,3), tags=common)
            if chosen or out_of_scale:
                outline = note_outline or self.theme_paint('#1c324e')
                c.create_rectangle(left-1, top-1, left+size, top+size,
                                   outline=outline, width=1, tags=common)
            c.create_image(left, top, image=image, anchor='nw',
                           tags=common+('note_symbol', 'symbol:'+symbol))
        else:
            width = max(5, end-x-2)
            c.create_rectangle(x+1, cy-9, x+width, cy+9, fill=fill,
                               outline=(note_outline or (self.theme_paint("#24364f") if chosen else self.theme_paint(WHITE))),
                               width=2 if chosen or out_of_scale else 1, tags=common)
            if width > 38 and not muted:
                c.create_text(x+6, cy, text=PITCHES[n.pitch % 12]+str(n.pitch//12-1),
                              fill="#101b2d" if sum(int(t.color[i:i+2],16)*w for i,w in ((1,.2126),(3,.7152),(5,.0722))) > 155 else "#ffffff", anchor="w", font=("Segoe UI Semibold", 9), tags=common)

    def _find_note(self, x, y):
        ids = self.canvas.find_overlapping(x-2, y-2, x+2, y+2)
        for item in reversed(ids):
            tags = self.canvas.gettags(item)
            for tag in tags:
                if tag.startswith("note:"):
                    nid = int(tag.split(":", 1)[1])
                    for t in self.project.tracks:
                        for n in t.notes:
                            if n.id == nid:
                                return t, n
        return None, None

    def _event_xy(self, event):
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def mouse_down(self, event):
        if self._time_editing:
            self._cancel_time_edit()
        if self.playing:
            self.pause_play()
        x, y = self._event_xy(event)
        pitch = self._y_pitch(y)
        t, n = self._find_note(x, y)
        if n is not None:
            if t.id != self.active_track_id:
                self.active_track_id = t.id
                self._update_tracks()
            self.selected_note_id = n.id
            right_edge = self._tick_x(n.start+n.length)
            resizing = self.mode.get() == "roll" and abs(x-right_edge) < 9
            self.editor_drag = {"note": n, "track": t, "mode": "resize" if resizing else "move",
                                "origin_x": x, "origin_y": y, "start": n.start,
                                "pitch": n.pitch, "length": n.length, "pushed": False}
            self.velocity_var.set(n.velocity)
            self._position_playhead(n.start)
            self.redraw()
            return
        self.push_undo()
        snapped = self._x_tick(x)
        if self.mode.get() == "simple":
            length = self.grid_ticks
        else:
            length = self.chosen_length()
        t = self.track()
        pitch = self._snap_track_pitch(t, pitch)
        n = Note(id=self._new_note_id(), start=snapped, length=length,
                 pitch=pitch, velocity=self.velocity_var.get())
        t.notes.append(n)
        if t.gm_source == 'empty':
            t.gm_source = 'program'
            self._update_tracks()
        self.selected_note_id = n.id
        self.editor_drag = {"note": n, "track": t, "mode": "resize" if self.mode.get() == "roll" else "new",
                            "origin_x": x, "origin_y": y, "start": n.start,
                            "pitch": pitch, "length": n.length, "pushed": True}
        self._position_playhead(n.start)
        self._mark_dirty()
        self.preview(t, n.pitch, n.velocity)
        self.redraw()

    def mouse_move(self, event):
        if not self.editor_drag:
            return
        drag = self.editor_drag
        x, y = self._event_xy(event)
        if abs(x-drag["origin_x"]) < 3 and abs(y-drag["origin_y"]) < 3:
            return
        if not drag["pushed"]:
            self.push_undo()
            drag["pushed"] = True
        n = drag["note"]
        if drag["mode"] == "resize":
            delta = round((x-drag["origin_x"])*PPQ/self.pps/self.grid_ticks)*self.grid_ticks
            n.length = max(self.grid_ticks, drag["length"]+delta)
        elif drag["mode"] == "move":
            delta = round((x-drag["origin_x"])*PPQ/self.pps/self.grid_ticks)*self.grid_ticks
            n.start = max(0, drag["start"]+delta)
            dy = int(round((drag["origin_y"]-y)/self.row_h))
            proposed_pitch = max(self.min_pitch, min(self.max_pitch, drag["pitch"]+dy))
            n.pitch = self._snap_track_pitch(drag.get("track", self.track()), proposed_pitch)
        self._position_playhead(n.start + n.length if drag["mode"] == "resize" else n.start)
        self._mark_dirty()
        self.request_redraw()

    def mouse_up(self, event):
        self.editor_drag = None
        if self._redraw_job is not None:
            self.after_cancel(self._redraw_job)
            self._redraw_job = None
            self.redraw()

    def mouse_delete(self, event):
        if self.playing:
            self.pause_play()
        x, y = self._event_xy(event)
        t, n = self._find_note(x, y)
        if n is not None:
            self.push_undo()
            t.notes.remove(n)
            if self.selected_note_id == n.id:
                self.selected_note_id = None
            self._mark_dirty()
            self.redraw()

    def delete_selected(self):
        if self.selected_note_id is None:
            return
        for t in self.project.tracks:
            for n in t.notes:
                if n.id == self.selected_note_id:
                    self.pause_play()
                    self.push_undo()
                    t.notes.remove(n)
                    self.selected_note_id = None
                    self._mark_dirty()
                    self.redraw()
                    return

    def duplicate_selected(self):
        for t in self.project.tracks:
            for n in t.notes:
                if n.id == self.selected_note_id:
                    self.pause_play()
                    self.push_undo()
                    clone = copy.copy(n)
                    clone.id = self._new_note_id()
                    clone.start += max(self.grid_ticks, n.length)
                    t.notes.append(clone)
                    self.selected_note_id = clone.id
                    self._mark_dirty()
                    self.redraw()
                    return

    def change_velocity(self, _value=None):
        if self._building or self.selected_note_id is None:
            return
        for t in self.project.tracks:
            for n in t.notes:
                if n.id == self.selected_note_id and n.velocity != self.velocity_var.get():
                    self.push_undo()
                    n.velocity = self.velocity_var.get()
                    self._mark_dirty()
                    return

    def chosen_length(self):
        choice = self.length_choice.get()
        if choice == "2 compases":
            return self.bar_ticks * 2
        a, b = choice.split("/") if "/" in choice else (choice, "1")
        return round(4*PPQ*int(a)/int(b))

    def change_mode(self):
        self._style_mode_buttons()
        # Both views share the explicitly selected rhythmic subdivision.
        if self.mode.get() == "simple":
            self.status_var.set("Modo Mario Paint · Clic para colocar · Arrastra para mover · Clic derecho para borrar")
        else:
            self.status_var.set("Modo Piano Roll · Arrastra los extremos para cambiar la duración · Clic derecho para borrar")
        self.redraw()

    def _track_label(self, track):
        sound = instrument_name(track)
        caption = (track.name if track.name == sound or track.name.endswith(' · ' + sound)
                   else f"{track.name} · {sound}")
        return f"{caption}  ·  Canal {track.channel+1}  ·  {len(track.notes)} notas"

    def _update_tracks(self, refresh_mixer=True):
        values = [self._track_label(t) for t in self.project.tracks]
        self.tracks_combo.configure(values=values)
        idx = next((i for i, t in enumerate(self.project.tracks) if t.id == self.active_track_id), 0)
        self.tracks_combo.current(idx)
        self._refresh_preset_highlight()
        self._refresh_soundfont_controls()
        self._refresh_scale_controls()
        if refresh_mixer:
            self.refresh_mixer()
        elif self.mixer_panel is not None:
            self.mixer_panel.set_active(self.active_track_id)

    def _refresh_soundfont_controls(self):
        t = self.track()
        sound = instrument_name(t)
        source = Path(t.soundfont_path).name if t.soundfont_path else "General MIDI"
        self.sf_file_var.set(source)
        self.sf_preset_var.set(instrument_detail(t))
        self.instrument_button.configure(text=fit_text(self._instrument_font, sound, 119) + ' ▾')
        self._instrument_tip.text = f'{instrument_detail(t)}\n{source} · Cambiar instrumento de esta pista'

    def get_track(self, track_id):
        return next(t for t in self.project.tracks if t.id == track_id)

    def _apply_density_layout(self, compact, narrow=None):
        """Tighten/relax the redesigned, single-row toolbars."""
        self.compact_layout = bool(compact)
        if narrow is not None:
            self.narrow_layout = bool(narrow)
        self.header_frame.configure(height=76)
        self._responsive_header()
        self._responsive_transport()
        self._responsive_track_toolbar()
        self.workspace.pack_configure(pady=(0, 3))
        self.bottom_frame.pack_configure(pady=(0, 3))
        self.shortcuts_label.configure(
            text=("Ctrl+0 ajustar" if self.narrow_layout else
                  "Ctrl+S guardar · Ctrl+O abrir · Ctrl+Z deshacer · Ctrl+0 ajustar ventana · Supr borrar"))
        if self.mixer_panel is not None:
            self.mixer_panel.refresh()


    def _apply_window_geometry(self, fit):
        """Apply a screen-fitted client geometry and a safe resize minimum."""
        self.minsize(fit.min_width, fit.min_height)
        self.geometry(fit.geometry)

    def _add_mixer_pane(self):
        """Add a fixed-pixel-height dock; the editor takes surplus space."""
        self.workspace.add(
            self.mixer_panel,
            minsize=self._mixer_min_height,
            height=self._saved_mixer_height or self._mixer_default_height,
            stretch='never',
        )

    def _position_mixer_sash(self):
        """Place the splitter so editor and mixer remain usable after fitting."""
        if not self.mixer_visible or self.mixer_panel is None:
            return
        try:
            height = self.workspace.winfo_height()
            if height <= 1:
                return
            editor_height = max(self._editor_min_height,
                                height - (self._saved_mixer_height or self._mixer_default_height)
                                - int(self.workspace.cget('sashwidth')))
            self.workspace.sash_place(0, 0, editor_height)
        except tk.TclError:
            pass

    def fit_window_to_screen(self):
        """Recalculate startup geometry for the current desktop resolution."""
        self.ui_scaling = configure_tk_pixel_scaling(self, self.dpi_mode)
        fit = calculate_window_fit(
            self.winfo_screenwidth(), self.winfo_screenheight(),
            work_area=get_primary_work_area())
        self.window_fit = fit
        narrow = fit.width < 1100
        if fit.compact != self.compact_layout or narrow != self.narrow_layout:
            self._apply_density_layout(fit.compact, narrow=narrow)
        self._mixer_default_height, self._mixer_min_height, self._editor_min_height = mixer_heights(
            fit.height)
        self._saved_mixer_height = None
        # Update both PanedWindow constraints as well as the preferred sash
        # position.  This matters when Ctrl+0 is used after moving to a display
        # with a different effective resolution.
        try:
            self.workspace.paneconfigure(self.editor_frame, minsize=self._editor_min_height)
            if self.mixer_visible and self.mixer_panel is not None:
                self.workspace.paneconfigure(
                    self.mixer_panel,
                    minsize=self._mixer_min_height,
                    height=self._mixer_default_height,
                )
        except tk.TclError:
            pass
        # Re-evaluate the automatic dock preference after a screen change,
        # unless the user deliberately chose to show or hide the Mixer.
        if not self._mixer_user_toggled:
            self._set_mixer_visible(fit.height >= 700, user=False)
        self._apply_window_geometry(fit)
        if self._fit_sash_job is not None:
            try:
                self.after_cancel(self._fit_sash_job)
            except tk.TclError:
                pass
        self._fit_sash_job = self.after(180, self._position_mixer_sash)
        self.status_var.set(
            f"Ventana ajustada a la pantalla ({fit.screen_width} × {fit.screen_height} unidades de escritorio)."
        )
        return 'break'

    def _set_mixer_visible(self, visible, user=False):
        """Show/hide the bottom dock and keep the toolbar state in sync."""
        visible = bool(visible)
        if user:
            self._mixer_user_toggled = True
            if self._fit_sash_job is not None:
                self.after_cancel(self._fit_sash_job)
                self._fit_sash_job = None
        if visible == self.mixer_visible:
            return
        # Forget only the pane geometry, not its children. The panel is kept
        # synchronized by project edits, so opening never rebuilds the strips.
        if self._toggle_sash_job is not None:
            self.after_cancel(self._toggle_sash_job)
            self._toggle_sash_job = None
        if visible:
            self._add_mixer_pane()
            self.mixer_visible = True
            self._sync_mixer_button()
            self._toggle_sash_job = self.after_idle(self._restore_mixer_sash)
        else:
            if self.mixer_panel.winfo_height() > 1:
                self._saved_mixer_height = self.mixer_panel.winfo_height()
            self.workspace.forget(self.mixer_panel)
            self.mixer_visible = False
            self._sync_mixer_button()

    def _restore_mixer_sash(self):
        self._toggle_sash_job = None
        self._position_mixer_sash()

    def _sync_mixer_button(self):
        if self.mixer_visible:
            self.mixer_button.pack_forget()
            self._caption(self.mixer_button, 'OCULTAR MIXER', self._pixel('mixer', self._large_accessory_scale()))
        else:
            self._caption(self.mixer_button, 'MOSTRAR MIXER', self._pixel('mixer', self._large_accessory_scale()))
            self.mixer_button.pack(side='right', padx=3, before=self.shortcuts_label)

    def choose_track_color(self, track_id):
        t = self.get_track(track_id)
        _, color = colorchooser.askcolor(color=t.color, title='Color de la pista', parent=self)
        if color and color != t.color:
            self.push_undo()
            t.color = color
            self._mark_dirty()
            self.refresh_mixer()
            self.redraw()

    def toggle_mixer(self):
        """Show/hide the bottom dock; existing project tracks remain untouched."""
        self._set_mixer_visible(not self.mixer_visible, user=True)
        return 'break'

    def open_mixer(self):
        """Backwards compatible API for scripts that expect open_mixer()."""
        if not self.mixer_visible:
            self.toggle_mixer()
        return 'break'

    def _apply_all_mix(self):
        """Apply SF2 per track; GM controllers once per routed output channel.

        The old version sent CC7=0 from a muted sibling onto the same channel
        AFTER the Solo track's CC7, making the solo track completely silent.
        """
        with self._audio_lock:
            if not self.play_channels or not self.playing:
                self.play_channels, self.channel_conflicts = plan_windows_channels(self.project.tracks)
            for t in self.project.tracks:
                if t.soundfont_path and t.notes:
                    self.sf_audio.apply_track_mix(t, volume=audible_volume(t, self.project.tracks))
            for ch, values in system_channel_controls(self.project.tracks, self.play_channels).items():
                for cc, val in zip((7, 10, 91), values):
                    self.audio.send(0xB0 | ch, cc, val)

    def _request_mix_update(self):
        """Merge rapid fader events into one pass through the synth channels."""
        if self._mix_update_job is not None:
            return
        self._mix_update_job = self.after(25, self._flush_mix_update)

    def _flush_mix_update(self):
        self._mix_update_job = None
        self._apply_all_mix()

    def _silence_muted_tracks(self):
        """Release voices already sounding on tracks muted by Mute/Solo."""
        with self._audio_lock:
            for (tid, pitch), count in list(self.active_notes.items()):
                t = self.get_track(tid)
                if is_audible(t, self.project.tracks) and t.volume > 0:
                    continue
                for _ in range(count):
                    if t.soundfont_path:
                        self.sf_audio.note_off(tid, pitch)
                    else:
                        ch = self.play_channels.get(tid)
                        if ch is not None:
                            self.audio.send(0x80 | ch, pitch, 0)
                del self.active_notes[(tid, pitch)]

    def set_track_mix(self, track_id, field, value, dragging=False):
        """Set one mixer property; fader drags group their undo snapshot at press."""
        t = self.get_track(track_id)
        if field not in ('name', 'volume', 'pan', 'reverb', 'mute', 'solo',
                         'delay_division', 'delay_mix', 'delay_feedback'):
            raise ValueError(f"Control de pista desconocido: {field}")
        if getattr(t, field) == value:
            return
        if not dragging:
            self.push_undo()
        setattr(t, field, value)
        # Selecting Solo should never appear broken simply because this same
        # track still carries a previous Mute latch.
        if field == 'solo' and value:
            t.mute = False
        self._mark_dirty()
        if field in ('mute', 'solo'):
            if self.playing:
                self._silence_muted_tracks()
            self._request_mix_update()
            if self.mixer_panel is not None:
                self.mixer_panel.update_toggles()
            if field == 'solo' and value and not t.notes:
                self.status_var.set(f'«{t.name}» no tiene notas: Solo no producirá sonido.')
        elif field in ('volume', 'pan', 'reverb'):
            if field == 'volume' and self.playing:
                self._silence_muted_tracks()
            self._request_mix_update()
        if field == 'name':
            # Delay rebuilding the mixer until the Entry lost focus safely.
            self.after_idle(self._update_tracks)

    def choose_soundfont(self, track_id=None):
        t = self.get_track(track_id) if track_id is not None else self.track()
        path = filedialog.askopenfilename(
            parent=self, title=f"Elegir SoundFont para «{t.name}»",
            initialdir=str(Path(t.soundfont_path).parent) if t.soundfont_path else None,
            filetypes=[("SoundFont SF2/SF3", ("*.sf2", "*.sf3")), ("Todos", "*.*")])
        if path:
            self._select_soundfont(t, path)

    def choose_sf2_preset(self, track_id=None):
        t = self.get_track(track_id) if track_id is not None else self.track()
        if t.soundfont_path:
            self._select_soundfont(t, t.soundfont_path)

    def _select_soundfont(self, t, path):
        # Both steps are one transaction. Cancelling leaves the previous
        # routing, playback and undo history intact, even on a different strip.
        try:
            path = str(Path(path).resolve())
            presets = read_presets(path)
            recommendation = suggest_preset(t, presets, path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("SoundFont", str(exc), parent=self)
            return
        preset = pick_instrument(self, t, Path(path).name, presets, recommendation.preset,
                                 recommendation=recommendation.reason)
        if preset is None or (path, preset.bank, preset.program, preset.name) == (
                t.soundfont_path, t.sf2_bank, t.sf2_preset, t.sf2_name):
            return
        self.pause_play()
        self.push_undo()
        t.soundfont_path = path
        t.sf2_bank, t.sf2_preset, t.sf2_name = preset.bank, preset.program, preset.name
        self._instrument_changed(t)

    def clear_soundfont(self, track_id=None):
        t = self.get_track(track_id) if track_id is not None else self.track()
        if not t.soundfont_path:
            return
        self.pause_play()
        self.push_undo()
        t.soundfont_path = t.sf2_name = ""
        t.sf2_bank = t.sf2_preset = 0
        self._instrument_changed(t)

    def choose_instrument(self, track_id=None):
        """Edit the current strip. The toolbar shortcuts still select/create tracks."""
        t = self.get_track(track_id) if track_id is not None else self.track()
        if t.soundfont_path:
            return self.choose_sf2_preset(t.id)
        choices = [SFPreset(0, i, name) for i, name in enumerate(GM_NAMES)]
        choices.append(SFPreset(128, 0, 'Percusión'))
        chosen = pick_instrument(self, t, 'General MIDI', choices, choices[t.program], gm=True)
        if chosen is None:
            return
        program = -1 if chosen.bank == 128 else chosen.program
        if t.program == program and t.gm_source == "program":
            return
        channel = t.channel
        if program == -1:
            channel = 9
        elif channel == 9:
            busy = {other.channel for other in self.project.tracks if other is not t and other.notes}
            channel = next((c for c in range(16) if c != 9 and c not in busy), None)
            if channel is None:
                messagebox.showwarning('Instrumento', 'No queda un canal melódico disponible.', parent=self)
                return
        self.pause_play()
        self.push_undo()
        t.program, t.channel = program, channel
        t.midi_bank = t.drum_kit = 0
        t.gm_source = "program"
        self._instrument_changed(t)

    def _instrument_changed(self, track):
        self._mark_dirty()
        self._update_tracks()
        self.redraw()
        self.status_var.set(f"{track.name} · {instrument_detail(track)}")

    def refresh_mixer(self):
        if self.mixer_panel is not None and self.mixer_panel.winfo_exists():
            self.mixer_panel.refresh()

    def _refresh_preset_highlight(self):
        if not hasattr(self, "preset_buttons"):
            return
        track = self.track()
        selected = None if track.soundfont_path or (track.gm_source == 'empty' and not track.notes) else track.program
        for btn, prog in self.preset_buttons:
            palette = DARK if self.theme_name == 'dark' else LIGHT
            active = prog == selected
            bg = palette['instrument_selected'] if active else palette['instrument_button']
            fg = palette['instrument_text']
            border = palette['instrument_edge']
            btn.configure(bg=bg, fg=fg, activebackground=palette['instrument_selected'],
                          activeforeground=fg, highlightbackground=border, highlightcolor=border)
            btn.set_selected(active, palette['instrument_focus'])

    def switch_track(self, event=None):
        idx = self.tracks_combo.current()
        if idx < 0:
            return
        self.active_track_id = self.project.tracks[idx].id
        self.selected_note_id = None
        self._refresh_preset_highlight()
        self._refresh_soundfont_controls()
        self._refresh_scale_controls()
        self.redraw()
        self.mixer_panel.set_active(self.active_track_id)
        self.mixer_panel.ensure_visible(self.active_track_id)

    def _new_channel(self, percussion=False):
        if percussion:
            return 9
        used = {t.channel for t in self.project.tracks if t.channel != 9 and t.gm_source != 'empty'}
        return next((ch for ch in range(16) if ch not in used and ch != 9), None)

    def choose_preset(self, program, name):
        for t in self.project.tracks:
            if (t.program == program and not t.soundfont_path and
                    (t.gm_source != 'empty' or t.notes)):
                self.active_track_id = t.id
                self.selected_note_id = None
                self._update_tracks()
                self.redraw()
                return
        self.add_track(program, name)

    def add_track(self, program=None, name=None):
        source = self.track() if program is None else None
        if source is not None:
            program, name = source.program, source.name
        name = next_track_name(name or "Piano", self.project.tracks)
        channel = self._new_channel(percussion=program == -1)
        if channel is None:
            messagebox.showwarning("Límite de canales", "El formato MIDI permite 15 canales melódicos y 1 de percusión simultáneamente.")
            return
        self.push_undo()
        t = Track(id=self.track_id_counter, name=name or "Piano", program=program, channel=channel,
                  color=PALETTE[len(self.project.tracks) % len(PALETTE)])
        if source is not None:
            t.soundfont_path = source.soundfont_path
            t.sf2_bank = source.sf2_bank
            t.sf2_preset = source.sf2_preset
            t.sf2_name = source.sf2_name
            t.midi_bank = source.midi_bank
            t.drum_kit = source.drum_kit
        self.track_id_counter += 1
        self.project.tracks.append(t)
        self.active_track_id = t.id
        self.selected_note_id = None
        self._mark_dirty()
        self._update_tracks()
        self.redraw()

    def delete_track(self):
        if len(self.project.tracks) <= 1:
            messagebox.showinfo("Pista", "El proyecto debe contener al menos una pista.")
            return
        if not messagebox.askyesno("Eliminar pista", f"¿Eliminar «{self.track().name}» y todas sus notas?"):
            return
        self.pause_play()
        self.push_undo()
        self.project.tracks = [t for t in self.project.tracks if t.id != self.active_track_id]
        self.active_track_id = self.project.tracks[0].id
        self.selected_note_id = None
        self._mark_dirty()
        self._update_tracks()
        self.redraw()

    def update_tempo(self):
        try:
            value = int(self.tempo_var.get())
            if not 20 <= value <= 300:
                raise ValueError
        except ValueError:
            self.tempo_var.set(str(self.project.bpm))
            return
        if value != self.project.bpm:
            resume = self.playing
            if resume:
                self.pause_play()
            self.push_undo()
            self.project.bpm = value
            self._mark_dirty()
            self._refresh_clock()
            if resume and self.playhead_tick < self.composition_ticks:
                self.start_play()

    def update_meter(self, event=None):
        try:
            num, den = map(int, self.meter_var.get().split("/"))
        except ValueError:
            return
        if (num, den) != (self.project.numerator, self.project.denominator):
            self.push_undo()
            self.project.numerator, self.project.denominator = num, den
            self._mark_dirty()
            self.redraw()

    def _mark_dirty(self):
        self.dirty = True
        self.composition_ticks = duration_ticks(self.project)
        self._refresh_clock()
        self._update_title()

    def _update_title(self):
        name = os.path.basename(self.project_path) if self.project_path else "Sin título"
        self.title(f"{'● ' if self.dirty else ''}{name} — DoMIDICOMP v0.24")

    def push_undo(self):
        self.undo_stack.append((copy.deepcopy(self.project), self.active_track_id))
        if len(self.undo_stack) > 70:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return
        self.stop_play()
        self.redo_stack.append((copy.deepcopy(self.project), self.active_track_id))
        self.project, self.active_track_id = self.undo_stack.pop()
        self._sync_from_project()
        self._mark_dirty()

    def redo(self):
        if not self.redo_stack:
            return
        self.stop_play()
        self.undo_stack.append((copy.deepcopy(self.project), self.active_track_id))
        self.project, self.active_track_id = self.redo_stack.pop()
        self._sync_from_project()
        self._mark_dirty()

    def _sync_from_project(self):
        self.play_channels = {}
        self.channel_conflicts = set()
        self._grid_cache_key = None
        if not any(t.id == self.active_track_id for t in self.project.tracks):
            self.active_track_id = self.project.tracks[0].id
        self.note_id_counter = max((n.id for t in self.project.tracks for n in t.notes), default=0)+1
        self.track_id_counter = max((t.id for t in self.project.tracks), default=0)+1
        self.selected_note_id = None
        self.tempo_var.set(str(self.project.bpm))
        self.meter_var.set(f"{self.project.numerator}/{self.project.denominator}")
        self.playhead_tick = 0
        self._update_tracks()
        self.redraw()

    def _confirm_unsaved(self):
        if not self.dirty:
            return True
        ans = messagebox.askyesnocancel("Cambios sin guardar", "¿Quieres guardar los cambios del proyecto actual?")
        if ans is None:
            return False
        if ans:
            return self.save_any()
        return True

    def new_project(self):
        if not self._confirm_unsaved():
            return
        self.stop_play()
        self.project = Project(tracks=[Track(id=1, name="Piano", channel=0, color=PALETTE[0])])
        self.active_track_id = 1
        self.project_path = None
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.dirty = False
        self._sync_from_project()
        self._update_title()
        self.status_var.set("Nuevo proyecto creado.")
        self.canvas.xview_moveto(0)

    def open_any(self):
        if not self._confirm_unsaved():
            return
        path = filedialog.askopenfilename(title="Abrir proyecto o MIDI", filetypes=[
            ("Proyecto y archivos MIDI", "*.mcp *.mid *.midi"),
            ("Proyecto DoMIDICOMP", "*.mcp"),
            ("Archivos MIDI", "*.mid *.midi"), ("Todos los archivos", "*.*")])
        if not path:
            return
        try:
            project = load_project(path) if path.lower().endswith(".mcp") else import_midi(path)
            self.stop_play()
            self.project = project
            self.active_track_id = next((t.id for t in project.tracks if t.notes), project.tracks[0].id)
            self.project_path = path if path.lower().endswith(".mcp") else None
            self.undo_stack.clear()
            self.redo_stack.clear()
            self.dirty = bool(not self.project_path)
            self._sync_from_project()
            self._update_title()
            self.canvas.xview_moveto(0)
            notes = sum(len(t.notes) for t in project.tracks)
            default_count = sum(t.gm_source == 'default' and bool(t.notes) for t in project.tracks)
            info = f"{os.path.basename(path)} · {len(project.tracks)} pistas · {notes} notas"
            if not self.project_path:
                info += f" · Piano predeterminado en {default_count} pista(s)" if default_count else ""
                info += " · Algunos eventos MIDI avanzados se omiten"
            self.status_var.set(info)
        except Exception as exc:
            messagebox.showerror("No se pudo abrir", str(exc))

    def save_any(self):
        path = self.project_path
        if not path:
            path = filedialog.asksaveasfilename(title="Guardar proyecto", defaultextension=".mcp",
                  filetypes=[("Proyecto DoMIDICOMP", "*.mcp")])
        if not path:
            return False
        try:
            self.update_tempo()
            save_project(path, self.project)
            self.project_path = path
            self.dirty = False
            self._update_title()
            self.status_var.set(f"Proyecto guardado: {os.path.basename(path)}")
            return True
        except Exception as exc:
            messagebox.showerror("Error al guardar", str(exc))
            return False

    def _center_export_dialog(self, dialog):
        dialog.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f'+{max(0, x)}+{max(0, y)}')

    def _choose_export_format(self):
        dialog = tk.Toplevel(self)
        dialog.title("Exportar composición")
        dialog.transient(self)
        dialog.resizable(False, False)
        palette = DARK if self.theme_name == 'dark' else LIGHT
        dialog.configure(bg=palette['background'])
        choice = tk.StringVar(dialog, value='.mid')
        result = []
        tk.Label(dialog, text="Selecciona el formato de exportación", bg=palette['background'],
                 fg=palette['text'], font=('Segoe UI Semibold', 12)).pack(anchor='w', padx=16, pady=(16,8))
        for suffix, label in (('.mid', 'MIDI — notas y datos musicales'),
                              ('.wav', 'WAV — PCM estéreo, 44,1 kHz / 16 bits'),
                              ('.mp3', 'MP3 — estéreo, 320 kb/s (FFmpeg)'),
                              ('.flac', 'FLAC — sin pérdida (FFmpeg)')):
            PixelRadio(dialog, text=label, variable=choice, value=suffix,
                           bg=palette['background'], fg=palette['text'],
                           activebackground=palette['background'], activeforeground=palette['text'],
                           selectcolor=palette['panel'], font=('Segoe UI', 10)).pack(anchor='w', padx=16, pady=3)
        tk.Label(dialog, text="Audio: SoundFonts y mezcla actual, con cola de efectos.",
                 bg=palette['background'], fg=palette['text'], wraplength=360).pack(anchor='w', padx=16, pady=8)
        buttons = tk.Frame(dialog, bg=palette['background']); buttons.pack(fill='x', padx=16, pady=(0,12))
        def accept(event=None):
            result.append(choice.get()); dialog.destroy()
        ttk.Button(buttons, text="Cancelar", command=dialog.destroy).pack(side='right', padx=4)
        ttk.Button(buttons, text="Continuar", command=accept).pack(side='right', padx=4)
        dialog.bind('<Escape>', lambda e: dialog.destroy())
        dialog.bind('<Return>', accept)
        self._center_export_dialog(dialog)
        dialog.grab_set()
        self.wait_window(dialog)
        return result[0] if result else None

    def export_file(self):
        if self._export_cancel is not None:
            return
        suffix = self._choose_export_format()
        if not suffix:
            return
        self.update_tempo()
        snapshot = copy.deepcopy(self.project)
        gm_font = None
        ffmpeg = None
        if suffix != '.mid':
            if not audible_tracks(snapshot):
                messagebox.showwarning("Exportar audio", "No hay notas audibles. Revisa Mute, Solo y volumen.")
                return
            if needs_default_font(snapshot):
                # Windows' GM DLS is not an SF2; use a detected GM SF2 or the
                # bundled licensed fallback. Never change the project routing.
                gm_font = find_default_gm_font()
                if not gm_font:
                    messagebox.showerror("Exportar audio", "No se encontró el banco GM incluido. Vuelve a extraer el ZIP completo (assets/soundfonts).")
                    return
            if suffix in ('.mp3', '.flac'):
                ffmpeg = self._export_ffmpeg if self._export_ffmpeg and Path(self._export_ffmpeg).is_file() else find_ffmpeg()
                if not ffmpeg:
                    messagebox.showinfo("FFmpeg", "MP3 y FLAC necesitan FFmpeg. Selecciona ffmpeg.exe si ya lo tienes. Reinstala desde el asistente offline o vuelve a extraer la edición portable.")
                    ffmpeg = filedialog.askopenfilename(title="Localizar FFmpeg", filetypes=[("FFmpeg", "ffmpeg.exe"), ("Todos los archivos", "*.*")])
                    if not ffmpeg:
                        return
                    self._export_ffmpeg = ffmpeg
        formats = {'.mid': 'Archivo MIDI', '.wav': 'Audio WAV', '.mp3': 'Audio MP3', '.flac': 'Audio FLAC'}
        path = filedialog.asksaveasfilename(title="Exportar " + suffix[1:].upper(), defaultextension=suffix,
                filetypes=[(formats[suffix], '*' + suffix)])
        if not path:
            return
        if Path(path).suffix.lower() != suffix:
            messagebox.showerror("Exportar", f"El nombre debe terminar en {suffix}.")
            return
        if suffix == '.mid':
            try:
                export_midi(path, snapshot)
                self.status_var.set(f"MIDI exportado: {os.path.basename(path)}")
            except Exception as exc:
                messagebox.showerror("Error al exportar MIDI", str(exc))
            return
        self._start_audio_export(path, snapshot, gm_font, ffmpeg)

    def _start_audio_export(self, path, snapshot, gm_font, ffmpeg):
        self.stop_play()
        cancel = threading.Event()
        self._export_cancel = cancel
        messages = queue.SimpleQueue()
        dialog = tk.Toplevel(self)
        dialog.title("Exportar audio")
        dialog.transient(self)
        dialog.resizable(False, False)
        palette = DARK if self.theme_name == 'dark' else LIGHT
        dialog.configure(bg=palette['background'])
        label = tk.Label(dialog, text="Preparando exportación…", width=44, bg=palette['background'], fg=palette['text'])
        label.pack(padx=16, pady=(16,8))
        bar = ttk.Progressbar(dialog, length=320, maximum=100, mode='determinate')
        bar.pack(padx=16, pady=8)
        def request_cancel():
            cancel.set()
            label.configure(text="Cancelando…")
            button.configure(state='disabled')
        button = ttk.Button(dialog, text="Cancelar", command=request_cancel)
        button.pack(pady=(4,16))
        dialog.protocol('WM_DELETE_WINDOW', request_cancel)
        dialog.bind('<Escape>', lambda e: request_cancel())
        self._center_export_dialog(dialog)
        dialog.grab_set()
        last_report = 0.0
        def report(fraction, text):
            nonlocal last_report
            now = time.monotonic()
            if now - last_report >= .08 or fraction in (0, .90, 1):
                last_report = now
                messages.put(('progress', fraction, text))
        def worker():
            try:
                export_audio(path, snapshot, gm_font, ffmpeg, report, cancel)
            except ExportCancelled:
                messages.put(('cancel',))
            except Exception as exc:
                messages.put(('error', str(exc)))
            else:
                messages.put(('done',))
        def poll():
            self._export_job = None
            while True:
                try:
                    item = messages.get_nowait()
                except queue.Empty:
                    break
                if item[0] == 'progress':
                    if not cancel.is_set():
                        bar['value'] = item[1] * 100
                        label.configure(text=f"{item[2]} {item[1]:.0%}")
                    continue
                self._export_cancel = None
                dialog.destroy()
                if item[0] == 'done':
                    self.status_var.set(f"Audio exportado: {os.path.basename(path)}")
                elif item[0] == 'cancel':
                    self.status_var.set("Exportación cancelada.")
                else:
                    self.status_var.set("No se pudo exportar el audio.")
                    messagebox.showerror("Error al exportar audio", item[1])
                return
            self._export_job = self.after(60, poll)
        threading.Thread(target=worker, name='DoMIDICOMP-Export', daemon=True).start()
        self._export_job = self.after(60, poll)

    def preview(self, t, pitch, velocity):
        if self.playing:
            return
        if t.soundfont_path:
            try:
                self.sf_audio.prepare(self.project.tracks)
                self._apply_all_mix()
                if audible_volume(t, self.project.tracks) == 0:
                    return
                self.sf_audio.note_on(t.id, pitch, velocity)
                self.after(155, lambda track_id=t.id, p=pitch: None if self.playing else self.sf_audio.note_off(track_id, p))
            except (SoundFontError, OSError) as exc:
                self.status_var.set(f"Sin sonido SF2: {exc}")
            return
        if self.audio.handle is None or audible_volume(t, self.project.tracks) == 0:
            return
        self.play_channels, self.channel_conflicts = plan_windows_channels(self.project.tracks)
        self._apply_all_mix()
        ch = self.play_channels.get(t.id, 9 if t.program == -1 else t.channel)
        for message in program_messages(t, ch, reset_bank=True):
            self.audio.send(*message)
        self.audio.send(0x90 | ch, pitch, velocity)
        self.after(155, lambda ch=ch, p=pitch: None if self.playing else self.audio.send(0x80 | ch, p))

    def toggle_play(self):
        if self._time_editing:
            self._finish_time_edit()
            self.canvas.focus_set()
        if self.playing:
            self.pause_play()
        else:
            self.start_play()

    def start_play(self):
        if self.playing:
            return
        self.update_tempo()
        self._halt_transport()
        self.composition_ticks = duration_ticks(self.project)
        if not self.composition_ticks:
            self.status_var.set("Añade alguna nota para escuchar la composición.")
            return
        if self.playhead_tick > self.composition_ticks:
            self.status_var.set("La posición está fuera de la composición · Detener para volver al inicio.")
            return
        origin = 0 if self.playhead_tick == self.composition_ticks else self.playhead_tick
        sf_tracks = [t for t in self.project.tracks if t.soundfont_path]
        system_tracks = [t for t in self.project.tracks if not t.soundfont_path]
        if sf_tracks:
            try:
                self.sf_audio.prepare(self.project.tracks)
            except (SoundFontError, OSError) as exc:
                messagebox.showerror("Error de reproducción SoundFont", str(exc))
                return
        if system_tracks and self.audio.handle is None and not sf_tracks:
            messagebox.showwarning("Salida MIDI", self.audio.error or "No hay salida MIDI disponible.")
            return
        self.audio.all_off()
        self.sf_audio.all_off()
        self.play_channels, self.channel_conflicts = plan_windows_channels(self.project.tracks)
        self.active_notes = {}
        self._apply_all_mix()
        self.play_track_map = {t.id: t for t in self.project.tracks}
        events, total_end = schedule(self.project, origin)
        if not total_end:
            self.status_var.set("Añade alguna nota para escuchar la composición.")
            return
        self.play_events = sorted(events)
        self.play_index = 0
        self.playing = True
        self.play_start = time.perf_counter()
        self.play_bpm = self.project.bpm
        self._transport_stop = threading.Event()
        self._play_step_job = None
        self._transport_finished = False
        self._transport_error = None
        # Let SF2 release and reverb tails decay instead of abruptly stopping.
        release_seconds = 1.3 if any(t.reverb > 0 for t in self.project.tracks) else 0.3
        self.play_total = total_end + int(release_seconds * self.play_bpm * PPQ / 60)
        self.play_origin_tick = origin
        self.play_end_tick = total_end
        self._position_playhead(origin, reveal=True)
        self._caption(self.play_btn, 'Pausar', self._pixel('play'))
        if system_tracks and self.audio.handle is None:
            self.status_var.set("Reproduciendo SF2; pistas sin SF2 no sonarán: falta salida MIDI Windows")
        elif any(t.solo and not t.notes for t in self.project.tracks):
            self.status_var.set("Solo está activado en una pista sin notas. Desactívalo o elige otra pista.")
        elif self.channel_conflicts:
            self.status_var.set("Reproduciendo · Canales GM compartidos: Solo filtra notas, pero el mezclado no es independiente.")
        else:
            self.status_var.set("Reproduciendo · Mixer por pista · Espacio para pausar")
        self._transport_thread = threading.Thread(
            target=self._transport_worker, name='MIDI-Composer-Transport', daemon=True)
        self._transport_thread.start()
        self._play_step()

    def _dispatch_audio_event(self, event):
        """Only called under audio_lock from the timer thread."""
        _, _, track_id, kind, d1, d2 = event
        track = self.play_track_map[track_id]
        if kind == 'program':
            if not track.soundfont_path and is_audible(track, self.project.tracks):
                ch = self.play_channels.get(track_id)
                if ch is not None:
                    for message in program_messages(track, ch, reset_bank=True):
                        self.audio.send(*message)
        elif kind == 'on':
            if not is_audible(track, self.project.tracks) or track.volume <= 0:
                return
            if track.soundfont_path:
                self.sf_audio.note_on(track_id, d1, d2)
            else:
                channel = self.play_channels.get(track_id)
                if channel is None or self.audio.handle is None:
                    return
                if channel in self.channel_conflicts:
                    for message in program_messages(track, channel, reset_bank=True):
                        self.audio.send(*message)
                self.audio.send(0x90 | channel, d1, d2)
            key = (track_id, d1)
            self.active_notes[key] = self.active_notes.get(key, 0) + 1
            self.activity_peaks[track_id] = (d2, time.perf_counter())
        elif kind == 'off':
            key = (track_id, d1)
            if not self.active_notes.get(key, 0):
                return
            self.active_notes[key] -= 1
            if not self.active_notes[key]:
                del self.active_notes[key]
            if track.soundfont_path:
                self.sf_audio.note_off(track_id, d1)
            else:
                channel = self.play_channels.get(track_id)
                if channel is not None:
                    self.audio.send(0x80 | channel, d1, 0)

    def _transport_worker(self):
        """Schedule MIDI independently of the Tk draw/event loop.

        This reduces timing jumps when the mixer rerenders or a large MIDI file
        is being navigated. No Tk calls are allowed on this worker thread.
        """
        try:
            seconds_per_tick = 60.0 / (self.play_bpm * PPQ)
            for index, event in enumerate(self.play_events):
                target = self.play_start + (event[0] - self.play_origin_tick) * seconds_per_tick
                remaining = target - time.perf_counter()
                if remaining > 0 and self._transport_stop.wait(remaining):
                    return
                if self._transport_stop.is_set():
                    return
                with self._audio_lock:
                    if self._transport_stop.is_set():
                        return
                    self._dispatch_audio_event(event)
                self.play_index = index + 1
        except Exception as exc:
            self._transport_error = str(exc)
        finally:
            self._transport_finished = True

    def _play_step(self):
        if not self.playing:
            return
        elapsed = time.perf_counter()-self.play_start
        now_tick = self.play_origin_tick + int(elapsed * self.play_bpm * PPQ / 60)
        if self._transport_error:
            error = self._transport_error
            self.pause_play()
            self.status_var.set('Error de salida MIDI: ' + error)
            return
        if self.mixer_visible and self.mixer_panel is not None:
            if self._audio_lock.acquire(blocking=False):
                try:
                    peaks = dict(self.activity_peaks)
                    active = {tid for tid, pitch in self.active_notes}
                finally:
                    self._audio_lock.release()
                self.mixer_panel.update_activity(peaks, active, time.perf_counter())
        self._position_playhead(min(now_tick, self.play_end_tick), reveal=True)
        if self._transport_finished and now_tick >= self.play_total:
            self._halt_transport()
            self._position_playhead(self.play_end_tick)
            self.status_var.set("Reproducción finalizada")
        else:
            self._play_step_job = self.after(33, self._play_step)

    def pause_play(self):
        """Silence the output without moving the editor or resetting its time."""
        if not self.playing:
            return
        elapsed = max(0.0, time.perf_counter() - self.play_start)
        tick = min(self.play_end_tick,
                   self.play_origin_tick + int(elapsed * self.play_bpm * PPQ / 60))
        self._halt_transport()
        self._position_playhead(tick)
        self.status_var.set("Reproducción en pausa · Espacio para continuar")

    def stop_play(self):
        if self._time_editing:
            self._cancel_time_edit()
        self._halt_transport()
        self._position_playhead(0)
        if hasattr(self, 'canvas'):
            self._scroll_x('moveto', 0)
        self.status_var.set("Reproducción detenida")

    def _halt_transport(self):
        """Cancel producer before touching its shared state or playing again."""
        job = getattr(self, '_play_step_job', None)
        if job is not None:
            self.after_cancel(job)
            self._play_step_job = None
        self._transport_stop.set()
        thread = self._transport_thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join()  # Event.wait is interruptible; no old worker can race a new one.
        self._transport_thread = None
        if self.playing:
            self.playing = False
            with self._audio_lock:
                self.audio.all_off()
                self.sf_audio.all_off()
                self.active_notes = {}
            self._caption(self.play_btn, 'Reproducir', self._pixel('play'))
        self.active_notes = {}
        self.activity_peaks = {}
        if self.mixer_panel is not None:
            self.mixer_panel.clear_activity()

    def destroy(self):
        if getattr(self, "playing", False):
            self._halt_transport()
        # Prevent orphaned Tk callbacks when closing with a pending playhead,
        # tooltip, first-view positioning or buffered fader update.
        if self._export_cancel is not None:
            self._export_cancel.set()
        for name in ('_export_job', '_initial_view_job', '_initial_sash_job', '_fit_sash_job', '_toggle_sash_job', '_play_step_job', '_mix_update_job', '_redraw_job', '_transport_layout_job'):
            job = getattr(self, name, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, name, None)
        super().destroy()

    def on_exit(self):
        if self._export_cancel is not None:
            self._export_cancel.set()
            return  # let the worker clean up before closing
        if not self._confirm_unsaved():
            return
        self.stop_play()
        self.audio.close()
        self.sf_audio.close()
        self.destroy()


def main():
    app = Composer()
    app.mainloop()

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == '--installation-check':
        from install_check import run_check
        raise SystemExit(run_check(sys.argv[2], Composer))
    main()
