"""Appearance configuration, Tk palette transformer and accessible MIDI faders.

No third-party dependencies. Theme selection is deliberately kept outside the
MIDI project file, so preferences do not change other people's compositions.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
import tkinter as tk

LIGHT = {
    'background': '#eff3f8', 'panel': '#ffffff', 'heading': '#1a2b45',
    'text': '#24364f', 'muted': '#596c85', 'border': '#cbd7e8',
    'slider_track': '#b8cbe5', 'slider_knob': '#ffffff',
    'volume': '#3676e4', 'pan': '#c62942', 'reverb': '#a58200',
    'delay_mix': '#218044', 'delay_feedback': '#5144cb',
    'accent': '#386fda', 'selected': '#dceaff', 'sash': '#8197b5',
    'toolbar': '#e6ecf4', 'instrument_panel': '#e1eaf4', 'instrument_button': '#f1f5fa',
    'instrument_text': '#20344e', 'instrument_selected': '#c4e7ff',
    'instrument_edge': '#9eb4cc', 'instrument_focus': '#2468b6',
}
DARK = {
    'background': '#101b2d', 'panel': '#1f3047', 'heading': '#05070b',
    'text': '#f0f5ff', 'muted': '#afc0d6', 'border': '#405774',
    'slider_track': '#344b64', 'slider_knob': '#ecf5ff',
    'volume': '#70a8ff', 'pan': '#ff485f', 'reverb': '#f4d84e',
    'delay_mix': '#50d36a', 'delay_feedback': '#7464ff',
    'accent': '#649aff', 'selected': '#2b4569', 'sash': '#6585ad',
    'toolbar': '#1c2d43', 'instrument_panel': '#263b54', 'instrument_button': '#a5b9d1',
    'instrument_text': '#14283e', 'instrument_selected': '#d2efff',
    'instrument_edge': '#637e9e', 'instrument_focus': '#40c9ff',
}

# Exact shades from v0.5 widgets; used to recolor the existing layout without
# reconstructing it (which would interrupt editing or playback).
DARK_MAP = {
 '#eff3f8': DARK['background'], '#e8eef7': '#18263a',
 '#e6ecf4': DARK['toolbar'], '#ece8f4': DARK['instrument_panel'], '#e1eaf4': DARK['instrument_panel'],
 '#e1daee': DARK['instrument_button'], '#f5f7fb': '#304563',
 '#f1e5e8': '#503443', '#dce9fa': '#2c4b72', '#f6e3e6': '#523541',
 '#e0eaf8': '#2d4c73', '#e6e0f2': '#45385f',
 '#1a2b45': DARK['heading'], '#24364f': DARK['text'],
 '#718198': DARK['muted'], '#386fda': DARK['accent'],
 '#ffffff': DARK['panel'], '#e7edf5': '#283b52',
 '#cad5e4': '#425873', '#d9e1ec': DARK['border'],
 '#d5deeb': DARK['border'], '#1c324e': '#eaf3ff',
 '#245cbb': '#91b9ff', '#31445f': '#263c59',
 '#9fb2ce': '#637e9e', '#a1b4d3': '#c2d3e9',
 '#b4c0d1': '#657990', '#b4c4dc': '#57718f',
 '#cbd6e6': '#405975', '#cbdfff': '#294a70',
 '#cfdcf0': '#334c6b', '#d4e5ff': '#2d4c73',
 '#d5e0ef': '#405875', '#dbe5f1': '#2a4058',
 '#dbe8ff': '#345780', '#dfe8f3': '#2a3f58',
 '#dfeaff': '#334d6c', '#e0e7f2': '#39516d',
 '#e9eff7': '#1b2b3f', '#f0f4fa': '#2a3b52',
 '#f0f5fe': '#304768', '#f5f8fc': '#23374f',
 '#f8fafd': '#24364c', '#344968': '#294262',
 '#a8bedc': '#c3d6ed', '#d1e2fb': '#3a5576',
 '#d7e3f3': '#38536e', '#d9e5f5': '#203650',
 '#b8c9df': '#415b79', '#b8cbe5': '#405875',
 '#e2edff': '#2f517b', '#eaf0f8': '#314863',
 '#eaf0f9': '#314863', '#f1f5fa': '#2a3e56',
 '#ca5556': '#c75165', '#bb8b28': '#b8862e',
 '#eb6765': '#ff777c',
}
# Avoid recoloring note/timbre palette colours: those remain track identity.
OPTIONS = ('background', 'foreground', 'activebackground', 'activeforeground',
           'highlightbackground', 'selectcolor', 'troughcolor', 'insertbackground',
           'selectbackground', 'selectforeground', 'readonlybackground',
           'disabledforeground')


def shade(color, theme):
    return DARK_MAP.get(str(color).lower(), color) if theme == 'dark' else color


def apply_widget_tree(root: tk.Misc, theme: str):
    """Restyle native Tk widgets including entries; supports repeated toggles.

    Baseline colors are cached once per widget. Widgets created after a theme
    switch have their baseline captured on their first apply.
    """
    widgets = [root]
    while widgets:
        w = widgets.pop()
        widgets.extend(w.winfo_children())
        if isinstance(w, tk.Canvas) and getattr(w, 'is_colored_slider', False):
            continue  # custom slider paints itself with semantic colors
        original = getattr(w, '_theme_originals', None)
        if original is None:
            original = {}
            for opt in OPTIONS:
                try:
                    color = w.cget(opt)
                    if isinstance(color, str) and color.startswith('#'):
                        original[opt] = color
                except (tk.TclError, AttributeError):
                    pass
            w._theme_originals = original
        for opt, value in original.items():
            target = (DARK['text'] if theme == 'dark' and value.lower() == '#ffffff'
                      and opt in ('foreground', 'activeforeground', 'selectforeground')
                      else shade(value, theme))
            try:
                if w.cget(opt) != target:
                    w.configure(**{opt: target})
            except (tk.TclError, AttributeError):
                pass
        if isinstance(w, (tk.Entry, tk.Spinbox, tk.Listbox)):
            c = DARK if theme == 'dark' else LIGHT
            try:
                w.configure(insertbackground=c['text'])
                # Spinboxes frequently retain system-white defaults on Windows.
                if isinstance(w, tk.Spinbox):
                    w.configure(bg=c['panel'], fg=c['text'],
                                buttonbackground=c['border'])
            except tk.TclError:
                pass


def preferences_file() -> Path:
    if getattr(sys, 'frozen', False):
        base = Path(sys.executable).resolve().parent
        if (base / 'portable.flag').is_file():
            return base / 'config' / 'preferences.json'
    if os.name == 'nt':
        base = Path(os.environ.get('APPDATA') or Path.home())
    else:
        base = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    return base / 'MIDI_Composer' / 'preferences.json'


def load_theme() -> str:
    try:
        name = json.loads(preferences_file().read_text(encoding='utf-8')).get('theme')
        return name if name in ('light', 'dark') else 'light'
    except (OSError, ValueError, TypeError, AttributeError):
        return 'light'


def save_theme(name: str):
    if name not in ('light', 'dark'):
        raise ValueError('invalid theme')
    file = preferences_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({'theme': name}, indent=2) + '\n', encoding='utf-8')


class ColorSlider(tk.Canvas):
    """High-contrast, drawn fader with a distinctive track, fill and thumb.

    Clicking the trough positions the thumb immediately; keyboard arrows and
    Home/End also work after focusing the control.
    """
    def __init__(self, master, *, value=0, minimum=0, maximum=127,
                 field='volume', theme='light', vertical=False,
                 on_change=None, on_start=None, on_end=None, length=100):
        self.is_colored_slider = True
        self.minimum = minimum
        self.maximum = maximum
        self.value = max(minimum, min(maximum, int(value)))
        self.field = field
        self.theme = theme
        self.vertical = vertical
        self.on_change = on_change
        self.on_start = on_start
        self.on_end = on_end
        self._pressed = False
        self.strip_palette = None
        width, height = (30, length) if vertical else (length, 23)
        super().__init__(master, width=width, height=height, bd=0,
                         relief='flat', highlightthickness=1, takefocus=1,
                         cursor='hand2')
        self.configure_theme(theme)
        self.bind('<ButtonPress-1>', self._begin)
        self.bind('<B1-Motion>', self._drag)
        self.bind('<ButtonRelease-1>', self._finish)
        self.bind('<KeyPress-Left>', lambda e: self._step(-1))
        self.bind('<KeyPress-Down>', lambda e: self._step(-1))
        self.bind('<KeyPress-Right>', lambda e: self._step(1))
        self.bind('<KeyPress-Up>', lambda e: self._step(1))
        self.bind('<Home>', lambda e: self.set_value(self.minimum, notify=True))
        self.bind('<End>', lambda e: self.set_value(self.maximum, notify=True))
        self.bind('<Configure>', lambda e: self._draw())

    def configure_theme(self, theme):
        self.theme = theme
        c = DARK if theme == 'dark' else LIGHT
        panel = self.strip_palette['base'] if self.strip_palette else c['panel']
        self.configure(bg=panel, highlightbackground=panel, highlightcolor=c[self.field])
        self._draw()

    def set_strip_palette(self, palette):
        self.strip_palette = palette
        self.configure_theme(self.theme)

    def _fraction(self):
        return (self.value - self.minimum) / max(1, self.maximum - self.minimum)

    def _bounds(self):
        if self.vertical:
            return 16., max(17., float(self.winfo_height()) - 16.)
        return 11., max(12., float(self.winfo_width()) - 11.)

    def _draw(self):
        self.delete('all')
        c = DARK if self.theme == 'dark' else LIGHT
        accent = c[self.field]
        start, end = self._bounds()
        track = self.strip_palette['trough'] if self.strip_palette else c['slider_track']
        if self.vertical:
            x = self.winfo_width() / 2
            thumb_y = end - self._fraction() * (end-start)
            self.create_rectangle(x-4,start,x+4,end,fill=track,outline='')
            # Discrete 16-bit palette: blue at low values, red at high values.
            colors = ['#2044c9','#4534b6','#722e99','#a42b67','#cc303e','#f34c43']
            for i, color in enumerate(colors):
                y1 = end-(i+1)*(end-start)/len(colors)
                y2 = end-i*(end-start)/len(colors)
                if y2 >= thumb_y:
                    self.create_rectangle(x-4,max(y1,thumb_y),x+4,y2,fill=color,outline='')
            self.create_rectangle(x-10,thumb_y-6,x+10,thumb_y+6,fill=c['slider_knob'],outline='#879ab4',width=2)
        else:
            y = self.winfo_height()/2
            thumb_x = start + self._fraction() * (end-start)
            self.create_rectangle(start,y-3,end,y+3,fill=track,outline='')
            self.create_rectangle(start,y-3,thumb_x,y+3,fill=accent,outline='')
            # Squared-off octagonal thumb, no anti-aliased vector glow.
            x=thumb_x
            self.create_polygon(x-4,y-7,x+4,y-7,x+7,y-4,x+7,y+4,x+4,y+7,x-4,y+7,x-7,y+4,x-7,y-4,
                                fill=c['slider_knob'],outline=accent,width=2)

    def set_value(self, value, notify=False):
        value = max(self.minimum, min(self.maximum, int(round(value))))
        if value == self.value:
            return
        self.value = value
        self._draw()
        if notify and self.on_change:
            self.on_change(value)

    def _at(self, event):
        start, end = self._bounds()
        pos = event.y if self.vertical else event.x
        proportion = max(0.0, min(1.0, (pos-start)/(end-start)))
        if self.vertical:
            proportion = 1 - proportion
        return self.minimum + round(proportion*(self.maximum-self.minimum))

    def _begin(self, event):
        self.focus_set()
        self._pressed = True
        if self.on_start:
            self.on_start()
        self.set_value(self._at(event), notify=True)

    def _drag(self, event):
        if self._pressed:
            self.set_value(self._at(event), notify=True)

    def _finish(self, event):
        if self._pressed:
            self._drag(event)
            self._pressed = False
            if self.on_end:
                self.on_end()

    def _step(self, value):
        if self.on_start:
            self.on_start()
        self.set_value(self.value + value, notify=True)
        if self.on_end:
            self.on_end()
        return 'break'


class ToolTip:
    """Short descriptions for compact buttons; no persistent pop-up windows."""
    def __init__(self, widget, text):
        self.widget, self.text = widget, text
        self.job = self.window = None
        widget.bind('<Enter>', self.enter, add='+')
        widget.bind('<Leave>', self.leave, add='+')
        widget.bind('<ButtonPress>', self.leave, add='+')
        widget.bind('<Destroy>', self.leave, add='+')
    def enter(self, event=None):
        self.leave()
        self.job = self.widget.after(550,self.show)
    def show(self):
        self.job = None
        if not self.widget.winfo_exists(): return
        self.window = tk.Toplevel(self.widget)
        self.window.wm_overrideredirect(True)
        label = tk.Label(self.window,text=self.text,bg='#18253a',fg='#ffffff',padx=7,pady=4,relief='solid',bd=1,font=('Segoe UI',9))
        label.pack()
        self.window.update_idletasks()
        x = min(self.widget.winfo_rootx(), self.widget.winfo_screenwidth()-self.window.winfo_reqwidth()-4)
        y = self.widget.winfo_rooty()+self.widget.winfo_height()+3
        if y+self.window.winfo_reqheight()>self.widget.winfo_screenheight(): y=self.widget.winfo_rooty()-self.window.winfo_reqheight()-3
        self.window.geometry(f'+{max(0,x)}+{max(0,y)}')
    def leave(self, event=None):
        if self.job is not None:
            try: self.widget.after_cancel(self.job)
            except tk.TclError: pass
            self.job=None
        if self.window is not None:
            try: self.window.destroy()
            except tk.TclError: pass
            self.window=None


def mix_hex(a,b,amount):
    def rgb(x):
        try: return tuple(int(x[i:i+2],16) for i in (1,3,5)) if len(x)==7 and x[0]=='#' else (68,120,215)
        except (ValueError,TypeError): return (68,120,215)
    return '#'+''.join(f'{round(x*(1-amount)+y*amount):02x}' for x,y in zip(rgb(a),rgb(b)))


def strip_palette(color,theme):
    dark = theme=='dark'
    base=mix_hex('#172335' if dark else '#ffffff',color,.27 if dark else .15)
    head=mix_hex('#142238' if dark else '#ffffff',color,.53 if dark else .32)
    return {'base':base,'head':head,'border':mix_hex(color,'#ffffff' if dark else '#16243b',.12),
            'text':'#f3f6ff' if dark else '#18263b','muted':'#d0dfec' if dark else '#40546b',
            'trough':mix_hex(base,'#ffffff' if dark else '#24364f',.19),
            'entry':'#dce7f5' if dark else '#ffffff','entry_text':'#142238'}


class ActivityMeter(tk.Canvas):
    """MIDI velocity activity (not measured PCM/dB), with pan indication."""
    def __init__(self, master):
        super().__init__(master,width=21,height=82,bd=0,highlightthickness=0)
        self.levels=(-1,-1); self.base='#18263a'; self.segments=[]
        self.set_palette(self.base)
        ToolTip(self,'Actividad MIDI L/R estimada por velocidad, volumen y panorama; no es un medidor de audio ni de dB.')
    def set_palette(self,base):
        if base == self.base and self.segments:
            return
        self.base=base; self.configure(bg=base); self.delete('all');self.segments=[]
        for col in range(2):
            cells=[]
            for i in range(12):
                y=68-i*5
                cells.append(self.create_rectangle(2+col*10,y,9+col*10,y+3,outline='',fill='#34445a'))
            self.segments.append(cells)
        ink='#dce7f5' if sum(int(base[i:i+2],16) for i in (1,3,5))<420 else '#24364f'
        self.create_text(10,4,text='MIDI',fill=ink,font=('Segoe UI',5))
        self.create_text(5,78,text='L',fill=ink,font=('Segoe UI',6));self.create_text(15,78,text='R',fill=ink,font=('Segoe UI',6))
        self.levels=(-1,-1);self.set_levels(0,0)
    def set_levels(self,left,right):
        levels=tuple(max(0,min(12,round(v*12))) for v in (left,right))
        if levels==self.levels:return
        previous=self.levels
        self.levels=levels
        for col,n in enumerate(levels):
            for i,cell in enumerate(self.segments[col]):
                if previous[col] >= 0 and (i < previous[col]) == (i < n):
                    continue
                color=('#ee4851' if i>=10 else '#f1d34b' if i>=8 else '#4ad274') if i<n else mix_hex(self.base,'#a8b8ce',.18)
                self.itemconfigure(cell,fill=color)
