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
                    color = w.normal_color(opt) if isinstance(w, _ButtonFeedback) else w.cget(opt)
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
                current = w.normal_color(opt) if isinstance(w, _ButtonFeedback) else w.cget(opt)
                if current != target:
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


class _ButtonFeedback:
    """Pixel-sharp pointer feedback; keep Tk's native bindings and commands.

    Base colors stay independent of temporary mouse states so a theme change,
    strip recolor or selection update cannot accidentally retain a hover shade.
    All states have the same geometry; only colors are repainted.
    """
    _visual_options = ('background', 'activebackground', 'foreground',
                       'activeforeground', 'highlightbackground',
                       'highlightcolor', 'selectcolor')
    _aliases = {'bg': 'background', 'fg': 'foreground'}

    def __init__(self, master=None, **options):
        super().__init__(master, **options)
        self._idle_colors = {k: self.cget(k) for k in self._visual_options if k in self.keys()}
        self._pointer_inside = False
        self._pointer_down = False
        self._selection_glow = None
        self._feedback_colors = None
        self._shade_cache = None
        for seq, fn in (
            ('<Enter>', self._enter_button), ('<Leave>', self._leave_button),
            ('<Motion>', self._enter_button), ('<ButtonPress-1>', self._press_button),
            ('<ButtonRelease-1>', self._release_button), ('<Unmap>', self._reset_button),
        ):
            self.bind(seq, fn, add='+')
        self._paint_feedback()

    def normal_color(self, option):
        return self._idle_colors.get(option, self.cget(option))

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, str) or (cnf is None and not kw):
            return super().configure(cnf, **kw)
        options = dict(cnf or {}, **kw)
        result = super().configure(**options)
        if hasattr(self, '_idle_colors'):
            rel = {self._aliases.get(k, k) for k in options}
            if rel.intersection(self._visual_options) or 'state' in rel:
                for k in rel.intersection(self._idle_colors):
                    self._idle_colors[k] = self.cget(k)
                self._feedback_colors = None
                if str(self.cget('state')) == 'disabled':
                    self._pointer_inside = self._pointer_down = False
                self._paint_feedback()
        return result

    config = configure

    def set_selected(self, selected, glow='#72c9ff'):
        self._selection_glow = glow if selected else None
        self._paint_feedback()

    def _enter_button(self, event):
        if str(self.cget('state')) == 'disabled':
            return
        self._pointer_inside = True
        if not (event.state & 0x100):
            self._pointer_down = False
        self._paint_feedback()

    def _leave_button(self, event):
        self._pointer_inside = False
        self._paint_feedback()

    def _press_button(self, event):
        if str(self.cget('state')) != 'disabled':
            self._pointer_inside = self._pointer_down = True
            self._paint_feedback()

    def _release_button(self, event):
        self._pointer_down = False
        self._pointer_inside = (0 <= event.x < self.winfo_width() and
                                0 <= event.y < self.winfo_height())
        self._paint_feedback()

    def _reset_button(self, event):
        self._pointer_inside = self._pointer_down = False
        self._paint_feedback()

    def _paint_feedback(self):
        base = self._idle_colors['background']
        if self._shade_cache is None or self._shade_cache[0] != base:
            r, g, b = (v // 257 for v in self.winfo_rgb(base))
            rgb = f'#{r:02x}{g:02x}{b:02x}'
            # A cool highlight also makes the change visible on almost-white faces.
            hover = mix_hex(rgb, '#ffffff', .14) if max(r, g, b) < 225 else mix_hex(rgb, '#a5d6ff', .27)
            pressed = mix_hex(rgb, '#000000', .20)
            self._shade_cache = (base, hover, pressed)
        _, hover, pressed = self._shade_cache
        disabled = str(self.cget('state')) == 'disabled'
        face = (pressed if self._pointer_down else hover) if self._pointer_inside and not disabled else base
        edge = self._selection_glow if not disabled else None
        options = {
            'background': face,
            'activebackground': face if self._pointer_inside else hover,
            'activeforeground': self._idle_colors['foreground'],
            'highlightbackground': edge or self._idle_colors['highlightbackground'],
            'highlightcolor': edge or self._idle_colors['highlightcolor'],
        }
        if isinstance(self, tk.Radiobutton) and not self.cget('indicatoron'):
            options['selectcolor'] = face
        if options != self._feedback_colors:
            super().configure(**options)
            self._feedback_colors = options


class PixelButton(_ButtonFeedback, tk.Button):
    pass


class PixelRadio(_ButtonFeedback, tk.Radiobutton):
    pass


class PixelCheck(_ButtonFeedback, tk.Checkbutton):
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
            return 7, max(8, self.winfo_height()-7)
        return 8, max(9, self.winfo_width()-8)

    def _pixel_rect(self,x,y,w,h,color):
        if w>0 and h>0:
            self.create_rectangle(x,y,x+w,y+h,fill=color,outline='')

    def _pixel_disc(self,x,y,widths,color):
        # Integer scanlines: no antialiasing, outlines or fractional positions.
        for i,w in enumerate(widths):
            self._pixel_rect(x-w//2,y-len(widths)//2+i,w,1,color)

    def _draw(self):
        self.delete('all')
        if self.winfo_width()<3 or self.winfo_height()<3:
            return
        c = DARK if self.theme == 'dark' else LIGHT
        accent = {'pan':'#e83b46','reverb':'#f5d84b','delay_mix':'#289a3d',
                  'delay_feedback':'#393ee2','volume':'#e43b43'}[self.field]
        start,end = self._bounds()
        track = self.strip_palette['trough'] if self.strip_palette else c['slider_track']
        if self.vertical:
            x=self.winfo_width()//2
            thumb_y=round(end-self._fraction()*(end-start))
            self._pixel_rect(x-3,start,7,end-start+1,track)
            self._pixel_rect(x-2,start-1,5,1,track)
            self._pixel_rect(x-2,end+1,5,1,track)
            # Discrete gradient, from deep blue to red, clipped at the fader.
            colors=['#083bb5','#1937b7','#3430ae','#4d2ba0','#67258e','#80217b','#981c65','#af174e','#c21337','#d51026','#e20e20']
            for i,color in enumerate(colors):
                y1=end-round((i+1)*(end-thumb_y)/len(colors))
                y2=end-round(i*(end-thumb_y)/len(colors))
                self._pixel_rect(x-3,y1,7,y2-y1,color)
            self._pixel_rect(x-8,thumb_y-6,17,12,'#8e9b97')
            self._pixel_rect(x-7,thumb_y-5,15,10,'#c7cecb')
            self._pixel_rect(x-6,thumb_y-4,13,8,'#ffffff')
        else:
            y=self.winfo_height()//2
            x=round(start+self._fraction()*(end-start))
            self._pixel_rect(start-2,y-3,end-start+5,6,track)
            self._pixel_rect(start-3,y-2,1,4,track)
            self._pixel_rect(end+3,y-2,1,4,track)
            if x>start:
                self._pixel_rect(start-2,y-3,x-start+2,6,accent)
                self._pixel_rect(start-3,y-2,1,4,accent)
            self._pixel_disc(x,y,(5,9,11,13,15,15,15,15,15,15,15,13,11,9,5),accent)
            self._pixel_disc(x,y,(5,7,9,11,11,11,11,11,9,7,5),'#a5aca9')
            self._pixel_disc(x,y,(3,5,7,9,9,9,7,5,3),'#ffffff')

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
    """Track-hued palette, calibrated to the supplied green channel strip."""
    dark=theme=='dark'
    base=mix_hex('#0b0b0b' if dark else '#ffffff',color,.32 if dark else .13)
    head=mix_hex('#141414' if dark else '#ffffff',color,.59 if dark else .35)
    border=mix_hex(color,'#ffffff' if dark else '#17251e',.08 if dark else .20)
    control=mix_hex(base,color,.38 if dark else .23)
    if dark:control=mix_hex(control,'#528e86',.16)
    trough=mix_hex(base,'#b1d6c6' if dark else '#314d43',.19)
    # Choose foregrounds based on luminance, including user-selected colors.
    def ink(bg):
        rgb=[int(bg[i:i+2],16)/255 for i in (1,3,5)]
        l=sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),rgb))
        return '#ffffff' if l<.179 else '#000000'
    return {'base':base,'head':head,'border':border,'inactive_border':mix_hex(base,color,.56),
            'text': '#f4fff8' if dark else '#16251d',
            'muted': '#c5dcd1' if dark else '#344b40',
            'head_text':ink(head),'accent_text':ink(border),
            'control':control,'control_text':ink(control),'line':mix_hex(base,'#ffffff' if dark else '#17251e',.68 if dark else .48),
            'trough':trough,'entry':mix_hex('#ffffff',color,.15 if dark else .07),
            'entry_text':'#12271a'}


class ActivityMeter(tk.Canvas):
    """MIDI velocity activity (not measured PCM/dB), with pan indication."""
    def __init__(self, master):
        super().__init__(master,width=19,height=95,bd=0,highlightthickness=0)
        self.levels=(-1,-1);self.base='#18263a';self.segments=[];self._palette=None
        self.set_palette(self.base)
        ToolTip(self,'Actividad MIDI L/R estimada por velocidad, volumen y panorama; no es un medidor de audio ni de dB.')
    def set_palette(self,base,trough=None,ink=None):
        trough=trough or mix_hex(base,'#a8b8ce',.18)
        ink=ink or ('#dce7f5' if sum(int(base[i:i+2],16) for i in (1,3,5))<420 else '#24364f')
        palette=(base,trough,ink)
        if palette==self._palette and self.segments:return
        previous=self.levels
        self._palette=palette;self.base=base;self.trough=trough
        self.configure(bg=base);self.delete('all');self.segments=[]
        for col in range(2):
            cells=[]
            for i in range(12):
                y=80-round(i*6.4)
                cells.append(self.create_rectangle(1+col*9,y,8+col*9,y+5,outline='',fill=trough))
            self.segments.append(cells)
        self.create_text(9,3,text='MIDI',fill=ink,font=('Segoe UI',-7,'bold'))
        self.create_text(4,90,text='L',fill=ink,font=('Segoe UI',-8));self.create_text(13,90,text='R',fill=ink,font=('Segoe UI',-8))
        self.levels=(-1,-1);self.set_levels(max(0,previous[0])/12,max(0,previous[1])/12)
    def set_levels(self,left,right):
        levels=tuple(max(0,min(12,round(v*12))) for v in (left,right))
        if levels==self.levels:return
        previous=self.levels
        self.levels=levels
        for col,n in enumerate(levels):
            for i,cell in enumerate(self.segments[col]):
                if previous[col] >= 0 and (i < previous[col]) == (i < n):
                    continue
                color=('#ee4851' if i>=10 else '#f1d34b' if i>=8 else '#4ad274') if i<n else self.trough
                self.itemconfigure(cell,fill=color)
