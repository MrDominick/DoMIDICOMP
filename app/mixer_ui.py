"""Resizable integrated bottom-dock mixer for every project/MIDI track.

A deliberately compact channel strip keeps the note editor visible while exposing
SF2 selection, volume, pan, reverb and rhythmic MIDI echo per track.
"""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import ttk
from visual_theme import ColorSlider, LIGHT, DARK, apply_widget_tree, shade, strip_palette, ToolTip, ActivityMeter

NAV = '#1a2b45'
BG = '#e8eef7'
WHITE = '#ffffff'
TEXT = '#24364f'
MUTED = '#718198'
BLUE = '#386fda'
BORDER = '#d5deeb'


class MixerPanel(tk.Frame):
    """Embedded panel, never a Toplevel; app owns its show/hide and pane sash."""
    STRIP_WIDTH = 230

    def __init__(self, parent, app):
        super().__init__(parent, bg=BG, highlightbackground=BORDER, highlightthickness=1)
        self.app = app
        self._dragging = set()
        self._strip_widgets = {}
        self._strip_titles = {}
        self._toggle_buttons = {}
        self._scroll_job = None
        self._sliders = []
        self._meters = {}
        self._strip_bases = {}
        self._strip_state = {}
        self._last_range = None
        self._active_key = None
        self._toggle_state = {}

        # The top-level header already contains the Mixer visibility control.
        # Keep only the track navigator here, matching the compact reference UI
        # and returning the old 36px heading to the channel strips/editor.
        # Persistent navigation stays directly above the strips.
        nav = tk.Frame(self, bg='#d9e5f5', height=52)
        nav.pack(side='top', fill='x')
        nav.pack_propagate(False)
        tk.Label(nav, text='PISTAS', bg='#d9e5f5', fg=TEXT,
                 font=app._pixel_font('heading', True)).pack(side='left', padx=(12, 7))
        self.left_button = tk.Button(nav, text='◀', command=lambda: self.scroll_tracks(-1),
                  bg=WHITE, fg=TEXT, relief='flat', bd=0, width=3,
                  cursor='hand2')
        self.left_button.pack(side='left', padx=(0, 4), pady=5)
        self.hide_button = tk.Button(nav,text='OCULTAR MIXER',image=app._pixel('mixer', 1),compound='left',command=app.toggle_mixer,bg='#7626a9',fg=WHITE,activebackground='#5e1c88',activeforeground=WHITE,bd=0,font=app._pixel_font('heading', True),padx=5,pady=1,cursor='hand2')
        self.hide_button.pack(side='right',padx=5,pady=2)
        ToolTip(self.hide_button,'Ocultar el Mixer (Ctrl+M)')
        self.nav_bar = ttk.Scrollbar(nav, orient='horizontal', command=self._xscroll)
        self.nav_bar.pack(side='left', fill='x', expand=True, pady=8)
        self.right_button = tk.Button(nav, text='▶', command=lambda: self.scroll_tracks(1),
                  bg=WHITE, fg=TEXT, relief='flat', bd=0, width=3,
                  cursor='hand2')
        self.right_button.pack(side='left', padx=(4, 6), pady=5)
        self.range_label = tk.Label(nav, text='', width=16, anchor='e',
                                    bg='#d9e5f5', fg=TEXT, font=('Segoe UI', 9))
        self.range_label.pack(side='right', padx=(0, 10))

        content = tk.Frame(self, bg=BG)
        content.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(content, bg=BG, bd=0, highlightthickness=0,
                                xscrollincrement=1, yscrollincrement=1, confine=True)
        self.vbar = ttk.Scrollbar(content, orient='vertical', command=self._yscroll, style='Composer.Vertical.TScrollbar')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.configure(yscrollcommand=self._on_yscroll)
        # Navigator stays visible above the channel strips, including in a
        # shallow dock; both arrow buttons and thumb adjust the SAME canvas.
        self.canvas.configure(xscrollcommand=self._on_xscroll)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self.inner_window = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', self._queue_scroll_region)
        self.canvas.bind('<Configure>', self._queue_scroll_region)
        self.canvas.bind('<Map>', self._queue_scroll_region)
        # A local bindtag runs before native widget bindings (including comboboxes).
        self._wheel_tag = 'MixerWheel' + str(id(self))
        for sequence in ('<MouseWheel>', '<Shift-MouseWheel>', '<Button-4>', '<Button-5>'):
            self.bind_class(self._wheel_tag, sequence, self._wheel)
        self._bind_wheel_tree(self)
        self.refresh()

    def _bind_wheel_tree(self, widget):
        tags = widget.bindtags()
        if self._wheel_tag not in tags:
            widget.bindtags((self._wheel_tag, *tags))
        for child in widget.winfo_children():
            self._bind_wheel_tree(child)

    def _yscroll(self, *args):
        self.canvas.yview(*args)
    def _on_yscroll(self, first, last):
        self.vbar.set(first, last)

    def _update_vertical(self):
        if not self.canvas.winfo_ismapped():
            return
        if self.inner.winfo_reqheight() > self.canvas.winfo_height():
            if not self.vbar.winfo_manager():
                self.vbar.pack(side='right', fill='y', before=self.canvas)
        elif self.vbar.winfo_manager():
            self.vbar.pack_forget()
            self.canvas.yview_moveto(0)

    def _horizontal_limits(self):
        width = max(1, self.canvas.winfo_width())
        total = max(width, self.inner.winfo_reqwidth())
        return total, max(0, total - width)

    def _set_x(self, pixel):
        total, limit = self._horizontal_limits()
        pixel = max(0, min(limit, round(pixel)))
        self.canvas.xview_moveto(pixel / total)
        self._update_range()

    def _xscroll(self, *args):
        total, limit = self._horizontal_limits()
        if args[0] == 'moveto':
            self._set_x(float(args[1]) * total)
        elif args[0] == 'scroll':
            step = self.STRIP_WIDTH + 14 if args[2] == 'units' else max(1, self.canvas.winfo_width() - 24)
            self._set_x(self.canvas.canvasx(0) + int(args[1]) * step)

    def _on_xscroll(self, first, last):
        self.nav_bar.set(first, last)
        self._update_range()

    def scroll_tracks(self, step):
        self._set_x(self.canvas.canvasx(0) + step * (self.STRIP_WIDTH + 14))

    def _wheel(self, event):
        if not self.canvas.winfo_ismapped():
            return 'break'
        delta = getattr(event, 'delta', 0)
        num = getattr(event, 'num', None)
        if delta or num in (4, 5):
            direction = -1 if delta > 0 or num == 4 else 1
            self.scroll_tracks(direction * max(1, abs(delta) // 120))
        return 'break'

    def _update_range(self):
        if not hasattr(self, 'range_label'):
            return
        n = len(self.app.project.tracks)
        x = max(0, self.canvas.canvasx(0))
        right_edge = x + max(1, self.canvas.winfo_width())
        visible = []
        for index, track in enumerate(self.app.project.tracks):
            strip = self._strip_widgets.get(track.id)
            if strip is not None and strip.winfo_x() < right_edge and strip.winfo_x() + strip.winfo_width() > x:
                visible.append(index + 1)
        text = f'{visible[0]}–{visible[-1]} de {n}' if visible else (f'1–{n} de {n}' if n else '0 pistas')
        if text != self._last_range:
            self.range_label.configure(text=text)
            self._last_range = text
        _, limit = self._horizontal_limits()
        states = ('normal' if x > 0 and limit else 'disabled', 'normal' if x < limit else 'disabled')
        for button, state in zip((self.left_button, self.right_button), states):
            if button.cget('state') != state:
                button.configure(state=state)
        if bool(limit) == self.nav_bar.instate(['disabled']):
            self.nav_bar.state(['!disabled'] if limit else ['disabled'])

    def _queue_scroll_region(self, event=None):
        if self._scroll_job is None:
            self._scroll_job = self.after_idle(self._update_scroll_region)

    def _update_scroll_region(self, event=None):
        self._scroll_job = None
        if not self.canvas.winfo_ismapped():
            return
        x = self.canvas.canvasx(0)
        total, limit = self._horizontal_limits()
        height = max(self.canvas.winfo_height(), self.inner.winfo_reqheight())
        region = (0, 0, total, height)
        if tuple(map(int, self.canvas.cget('scrollregion').split())) != region:
            self.canvas.configure(scrollregion=region)
        self._set_x(min(x, limit))
        self._update_vertical()

    def destroy(self):
        if self._scroll_job is not None:
            self.after_cancel(self._scroll_job)
            self._scroll_job = None
        for sequence in ('<MouseWheel>', '<Shift-MouseWheel>', '<Button-4>', '<Button-5>'):
            self.unbind_class(self._wheel_tag, sequence)
        super().destroy()

    def _text(self, parent, caption, color=MUTED, bold=False, size=8, **kwargs):
        return tk.Label(parent, text=caption, bg=WHITE, fg=color,
                        font=('Segoe UI Semibold' if bold else 'Segoe UI', size), **kwargs)

    def _button(self, parent, caption, callback, primary=False, width=None):
        return tk.Button(parent, text=caption, command=callback, relief='flat', bd=0,
                         bg=BLUE if primary else '#eaf0f9',
                         fg=WHITE if primary else TEXT, activebackground='#d1e2fb',
                         cursor='hand2', font=('Segoe UI', 8), padx=4, pady=3, width=width)

    def _remove_strip(self, tid):
        # Remove only a deleted track or a track whose SF2 controls changed.
        self._strip_widgets.pop(tid).destroy()
        self._strip_titles.pop(tid, None)
        self._strip_bases.pop(tid, None)
        self._meters.pop(tid, None)
        state = self._strip_state.pop(tid)
        removed = {slider for slider, _ in state['sliders'].values()}
        self._sliders[:] = [slider for slider in self._sliders if slider not in removed]
        for field in ('mute', 'solo'):
            self._toggle_buttons.pop((tid, field), None)
            self._toggle_state.pop((tid, field), None)
        self._dragging = {key for key in self._dragging if key[0] != tid}
        self._active_key = None

    def refresh(self):
        """Reconcile by track ID; update values without recreating controls."""
        if not self.winfo_exists():
            return
        tracks = self.app.project.tracks
        by_id = {t.id: t for t in tracks}
        geometry_changed = False
        for tid in tuple(self._strip_widgets):
            if tid not in by_id or self._strip_state[tid]['sf'] != by_id[tid].soundfont_path:
                self._remove_strip(tid)
                geometry_changed = True
        for index, t in enumerate(tracks):
            tid = t.id
            if tid not in self._strip_widgets:
                self._create_strip(index, t)
                self._recolor_strip(tid, t, self.app.theme_name)
                geometry_changed = True
                continue
            state = self._strip_state[tid]
            if state['index'] != index:
                self._strip_widgets[tid].grid_configure(column=index)
                self._strip_titles[tid][1].configure(text=f'●  {index+1:02d}')
                state['index'] = index
                geometry_changed = True
            height = 253 if self.app.compact_layout else 260
            if int(self._strip_bases[tid].cget('height')) != height:
                self._strip_bases[tid].configure(height=height)
                geometry_changed = True
            meta = f'Ch {t.channel+1} · {len(t.notes)} notas'
            if state['meta'].cget('text') != meta:
                state['meta'].configure(text=meta)
            if state['model_name'] != t.name:
                state['name'].set(t.name)
                state['model_name'] = t.name
            if state['division'].get() != t.delay_division:
                state['division'].set(t.delay_division)
            for field, (slider, label) in state['sliders'].items():
                value = getattr(t, field)
                if slider.value != value:
                    slider.set_value(value)
                    label.configure(text=str(value))
            if state['palette'] != (t.color, self.app.theme_name):
                self._recolor_strip(tid, t, self.app.theme_name)
        if geometry_changed:
            # Geometry notifications update the scrollregion; no forced nested
            # update_idletasks() on every refresh or on every note edit.
            self._active_key = None
            self._queue_scroll_region()
        self.set_active(self.app.active_track_id, by_id)
        self.update_toggles(by_id)
        self._update_range()

    def set_active(self, track_id, tracks=None):
        tracks = tracks if tracks is not None else {t.id:t for t in self.app.project.tracks}
        key = (track_id, self.app.theme_name, tuple((tid,t.color) for tid,t in tracks.items()))
        if key == self._active_key:
            return
        self._active_key = key
        for tid, outer in self._strip_widgets.items():
            t = tracks.get(tid)
            if t is None:
                continue
            pal = strip_palette(t.color,self.app.theme_name)
            outer.configure(bg=pal['border'], highlightthickness=1,
                            highlightbackground='#f4f8ff' if tid==track_id and self.app.theme_name=='dark' else '#263e62' if tid==track_id else pal['border'])

    def ensure_visible(self, track_id):
        """Reveal a track selected with the editor's top track combobox."""
        strip = self._strip_widgets.get(track_id)
        if strip is None or not self.canvas.winfo_ismapped():
            return
        start = strip.winfo_x()
        end = start + strip.winfo_width()
        visible_start = self.canvas.canvasx(0)
        visible_end = visible_start + max(1, self.canvas.winfo_width())
        if start < visible_start:
            self._set_x(0 if track_id == self.app.project.tracks[0].id else start)
        elif end > visible_end:
            self._set_x(self._horizontal_limits()[1] if track_id == self.app.project.tracks[-1].id else end - self.canvas.winfo_width())

    def update_toggles(self, tracks=None):
        """Refresh just M/S button colors instead of rebuilding the whole mixer."""
        tracks = tracks if tracks is not None else {t.id:t for t in self.app.project.tracks}
        for (tid, field), button in self._toggle_buttons.items():
            t = tracks.get(tid)
            if t is None:
                continue
            active = bool(getattr(t, field))
            color = '#ca5556' if field == 'mute' else '#bb8b28'
            pal = strip_palette(t.color,self.app.theme_name)
            inactive_bg = pal['head']
            inactive_fg = pal['text']
            key = (active, inactive_bg, inactive_fg)
            if self._toggle_state.get((tid, field)) != key:
                button.configure(bg=color if active else inactive_bg,
                                 fg=WHITE if active else inactive_fg)
                self._toggle_state[(tid, field)] = key

    def focus_track(self, track_id):
        if track_id == self.app.active_track_id:
            return
        self.app.active_track_id = track_id
        self.app.selected_note_id = None
        self.app._update_tracks(refresh_mixer=False)
        self.set_active(track_id)
        self.app.redraw()

    def _create_strip(self, ix, t):
        tid = t.id
        selected = tid == self.app.active_track_id
        outer = tk.Frame(self.inner, bg=t.color if selected else BORDER, padx=2, pady=2)
        outer.grid(row=0, column=ix, sticky='n', padx=4, pady=4)
        strip_height = 253 if self.app.compact_layout else 260
        volume_length = 88
        base = tk.Frame(outer, bg=WHITE, width=self.STRIP_WIDTH, height=strip_height)
        base.pack()
        base.pack_propagate(False)
        self._strip_widgets[tid] = outer
        self._strip_bases[tid] = base
        state = self._strip_state[tid] = dict(index=ix, sf=t.soundfont_path, sliders={}, palette=None, model_name=t.name)

        title = tk.Frame(base, bg='#e2edff' if selected else '#f1f5fa', height=24)
        title.pack(fill='x')
        title.pack_propagate(False)
        title_btn = tk.Button(title, text=f'●  {ix+1:02d}', command=lambda id=tid: self.focus_track(id),
                              bg=title['bg'], fg=t.color, relief='flat', bd=0, cursor='hand2',
                              font=('Segoe UI Semibold', 9))
        title_btn.pack(side='left', padx=2)
        color_btn = tk.Button(title,text='■',command=lambda id=tid:self.app.choose_track_color(id),font=('Segoe UI',9),bd=0,relief='flat',cursor='hand2')
        color_btn._color_picker = True
        color_btn.pack(side='left')
        ToolTip(color_btn,'Cambiar el color de esta pista y sus notas')
        self._strip_titles[tid] = (title, title_btn)
        state['meta'] = tk.Label(title, text=f'Ch {t.channel+1} · {len(t.notes)} notas',
                 bg=title['bg'], fg=MUTED, font=('Segoe UI', 8))
        state['meta'].pack(side='right', padx=6)

        name = state['name'] = tk.StringVar(value=t.name)
        entry = tk.Entry(base, textvariable=name, relief='flat', bd=0,
                         highlightbackground=BORDER, highlightthickness=1,
                         font=('Segoe UI Semibold', 9), fg=TEXT, bg='#ffffff')
        entry.pack(fill='x', padx=7, pady=(5, 3), ipady=2)
        entry.bind('<Return>', lambda e, id=tid, v=name: self._rename(id, v.get(), e.widget))
        entry.bind('<FocusOut>', lambda e, id=tid, v=name: self._rename(id, v.get(), e.widget))

        sfrow = tk.Frame(base, bg=WHITE)
        sfrow.pack(fill='x', padx=7)
        sfname = Path(t.soundfont_path).name if t.soundfont_path else 'GM · Windows (compartido)'
        self._text(sfrow, sfname[:22] + ('…' if len(sfname)>22 else ''), TEXT,
                   size=8, anchor='w').pack(side='left', fill='x', expand=True)
        self._button(sfrow, 'SF2', lambda id=tid: self.app.choose_soundfont(id), True).pack(side='right', padx=(3, 0))
        if t.soundfont_path:
            self._button(sfrow, '×', lambda id=tid: self.app.clear_soundfont(id)).pack(side='right', padx=1)
            self._button(sfrow, 'Preset', lambda id=tid: self.app.choose_sf2_preset(id)).pack(side='right', padx=1)
        else:
            self._text(sfrow, 'GM', size=8).pack(side='right', padx=3)

        # Compact control strip: volume vertical, pan/reverb/delay on the right.
        control = tk.Frame(base, bg=WHITE)
        control.pack(fill='x', padx=7, pady=(4, 0))
        left = tk.Frame(control, bg=WHITE, width=54)
        left.pack(side='left', fill='y')
        self._text(left, 'VOL', TEXT, True, 8).pack()
        fader_row = tk.Frame(left,bg=WHITE)
        fader_row.pack()
        self._scale(fader_row, tid, 'volume', t.volume, 0, 127, length=volume_length, vertical=True)
        meter = ActivityMeter(fader_row)
        meter.pack(side='left',padx=(1,0))
        self._meters[tid]=meter

        right = tk.Frame(control, bg=WHITE)
        right.pack(side='left', fill='both', expand=True, padx=(4, 0))
        toggles = tk.Frame(right, bg=WHITE)
        toggles.pack(fill='x', pady=(0, 1))
        for field, letter, color in (('mute', 'M', '#ca5556'), ('solo', 'S', '#bb8b28')):
            active = getattr(t, field)
            btn = tk.Button(toggles, text=letter, command=lambda id=tid, f=field: self._toggle(id, f),
                            bg=color if active else ('#314863' if self.app.theme_name == 'dark' else '#eaf0f8'),
                            fg=WHITE if active else ('#f0f5ff' if self.app.theme_name == 'dark' else TEXT),
                            relief='flat', bd=0, width=3, font=('Segoe UI Semibold', 8),
                            cursor='hand2')
            btn.pack(side='left', padx=(0, 3))
            self._toggle_buttons[(tid, field)] = btn
        self._mini_slider(right, tid, 'pan', 'PAN', t.pan, 0, 127)
        self._mini_slider(right, tid, 'reverb', 'REV', t.reverb, 0, 127)
        self._mini_slider(right, tid, 'delay_mix', 'ECO', t.delay_mix, 0, 100)
        self._mini_slider(right, tid, 'delay_feedback', 'COLA', t.delay_feedback, 0, 85)

        delayrow = tk.Frame(base, bg=WHITE)
        delayrow.pack(fill='x', padx=8, pady=(4, 1))
        self._text(delayrow, 'Delay:', TEXT, size=8).pack(side='left')
        division = state['division'] = tk.StringVar(value=t.delay_division)
        combo = ttk.Combobox(delayrow, textvariable=division, state='readonly', width=6,
                             font=('Segoe UI', 8), values=('Off', '1/16', '1/8', '1/4', '1/2'))
        combo.pack(side='left', padx=(5, 0))
        combo.bind('<<ComboboxSelected>>', lambda e, id=tid, v=division:
                   self.app.set_track_mix(id, 'delay_division', v.get()))
        self._text(delayrow, 'eco MIDI', size=8).pack(side='right')

        self._bind_wheel_tree(outer)

    def apply_theme(self, theme):
        apply_widget_tree(self, theme)
        self.hide_button.configure(bg='#7626a9',fg='#ffffff',activeforeground='#ffffff')
        tracks = {t.id:t for t in self.app.project.tracks}
        for tid in self._strip_bases:
            if tid in tracks:
                self._recolor_strip(tid, tracks[tid], theme)
        self._active_key = None
        self.set_active(self.app.active_track_id, tracks)
        self.update_toggles(tracks)

    def _recolor_strip(self, tid, t, theme):
        base = self._strip_bases[tid]
        pal = strip_palette(t.color, theme)
        title, _ = self._strip_titles[tid]
        self._strip_state[tid]['palette'] = (t.color, theme)
        for field in ('mute', 'solo'):
            self._toggle_state.pop((tid, field), None)
        def recolor(w, is_head=False):
            is_head=is_head or w is title
            if isinstance(w,ColorSlider):
                w.theme=theme; w.set_strip_palette(pal);return
            if isinstance(w,ActivityMeter):
                w.set_palette(pal['base']);return
            if isinstance(w,tk.Entry) and not isinstance(w,ttk.Widget):
                w.configure(bg=pal['entry'],fg=pal['entry_text'],insertbackground=pal['entry_text'],highlightbackground=pal['border']);return
            if isinstance(w,(tk.Frame,tk.Label,tk.Button)):
                bg=pal['head'] if is_head or isinstance(w,tk.Button) else pal['base']
                opts={'bg':bg}
                if isinstance(w,(tk.Label,tk.Button)):opts['fg']=pal['text']
                if isinstance(w,tk.Button):opts.update(activebackground=pal['head'],activeforeground=pal['text'])
                if getattr(w,'_color_picker',False):opts['fg']=pal['border']
                w.configure(**opts)
            for child in w.winfo_children():recolor(child,is_head)
        recolor(base)

    def update_activity(self,peaks,active,now):
        # Display estimated MIDI activity only; no claim of audio metering.
        solo = any(t.solo for t in self.app.project.tracks)
        tracks = {t.id:t for t in self.app.project.tracks}
        for tid,meter in self._meters.items():
            t=tracks.get(tid)
            if t is None:
                continue
            vel,stamp=peaks.get(tid,(0,0))
            decay=1 if tid in active else max(0,1-(now-stamp)/.32)
            level=(vel/127)*(t.volume/127)*decay if not t.mute and (not solo or t.solo) else 0
            pan=t.pan/127
            meter.set_levels(level*min(1,2*(1-pan)),level*min(1,2*pan))
    def clear_activity(self):
        for meter in self._meters.values():meter.set_levels(0,0)

    def _mini_slider(self, parent, tid, field, label, value, minimum, maximum):
        row = tk.Frame(parent, bg=WHITE, height=25)
        row.pack(fill='x')
        row.pack_propagate(False)
        self._text(row, label, TEXT, size=7, width=4, anchor='w').pack(side='left')
        num = self._text(row, str(value), TEXT, size=7, width=3, anchor='e')
        num.pack(side='right')
        slider = ColorSlider(row, value=value, minimum=minimum, maximum=maximum,
                             field=field, theme=self.app.theme_name, length=100,
                             on_start=lambda id=tid, f=field: self._start(id, f),
                             on_end=lambda id=tid, f=field: self._end(id, f),
                             on_change=lambda n, id=tid, f=field, lab=num:
                                 self._move_scale(id, f, n, lab))
        slider.pack(side='left', fill='x', expand=True)
        self._sliders.append(slider)
        self._strip_state[tid]['sliders'][field] = (slider, num)

    def _move_scale(self, tid, field, value, label):
        n = int(float(value))
        label.configure(text=str(n))
        self.app.set_track_mix(tid, field, n, dragging=(tid, field) in self._dragging)

    def _scale(self, parent, tid, field, value, minimum, maximum, length, vertical=False):
        holder = tk.Frame(parent, bg=WHITE)
        holder.pack(side='left' if vertical else 'top')
        slider = ColorSlider(holder, value=value, minimum=minimum, maximum=maximum,
                             field=field, theme=self.app.theme_name, length=length,
                             vertical=vertical,
                             on_start=lambda id=tid, f=field: self._start(id, f),
                             on_end=lambda id=tid, f=field: self._end(id, f),
                             on_change=lambda n, id=tid, f=field:
                                 self.app.set_track_mix(id, f, n,
                                    dragging=(id, f) in self._dragging))
        slider.pack()
        self._sliders.append(slider)
        value_text = tk.Label(holder, text=str(value), bg=WHITE, fg=TEXT,
                              font=('Segoe UI Semibold', 9))
        value_text.pack()
        self._strip_state[tid]['sliders'][field] = (slider, value_text)
        old_change = slider.on_change
        def update_num(n):
            value_text.configure(text=str(n))
            old_change(n)
        slider.on_change = update_num

    def _start(self, tid, field):
        self._dragging.add((tid, field))
        self.app.push_undo()

    def _end(self, tid, field):
        self._dragging.discard((tid, field))

    def _toggle(self, tid, field):
        t = self.app.get_track(tid)
        self.app.set_track_mix(tid, field, not getattr(t, field))
        self.update_toggles()

    def _rename(self, tid, value, entry):
        value = value.strip()[:64]
        try:
            t = self.app.get_track(tid)
        except StopIteration:
            return  # deletion can destroy the focused entry
        if value and value != t.name:
            self.app.set_track_mix(tid, 'name', value)
        elif not value:
            entry.delete(0, 'end')
            entry.insert(0, t.name)
