"""One modal picker for the complete GM list and each SoundFont's real presets."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from instruments import gm_search_name, normalized
from visual_theme import DARK, LIGHT, ToolTip, PixelButton


def fit_text(font, text, pixels):
    if font.measure(text) <= pixels:
        return text
    left, right = 0, len(text)
    while left < right:
        middle = (left + right + 1) // 2
        if font.measure(text[:middle] + '…') <= pixels:
            left = middle
        else:
            right = middle - 1
    return text[:left] + '…'


class InstrumentPicker(tk.Toplevel):
    def __init__(self, parent, track, source, presets, suggested, gm=False, recommendation=None):
        super().__init__(parent)
        self.withdraw()
        self.transient(parent)
        self.title(f'Instrumento · {track.name}')
        self.minsize(420, 350)
        self.result = None
        self.presets = presets
        self.terms = [normalized(p.name) for p in presets]
        if gm:
            self.terms = [term + ' ' + gm_search_name(-1 if p.bank == 128 else p.program)
                          for term, p in zip(self.terms, presets)]
        self.preferred = str(presets.index(suggested))
        self.palette = p = DARK if parent.theme_name == 'dark' else LIGHT
        self.configure(bg=p['background'], highlightthickness=2, highlightbackground=p['border'])
        fg, bg = p['text'], p['background']
        head = tk.Frame(self, bg=p['heading'])
        head.pack(fill='x')
        tk.Frame(head, bg=track.color, width=6).pack(side='left', fill='y')
        title = tk.Label(head, bg=p['heading'], fg='#ffffff', anchor='w',
                         font=parent._pixel_font('heading', True))
        parent._caption(title, 'ELEGIR INSTRUMENTO')
        title.pack(fill='x', padx=14, pady=(12, 0))
        subtitle = tk.Label(head, text=f'{track.name}  ·  {source}', font=('Segoe UI', -12),
                            anchor='w', bg=p['heading'], fg='#bed8fa')
        subtitle.pack(fill='x', padx=14, pady=(2, 12))
        ToolTip(subtitle, f'{track.name}\n{source}')

        content = tk.Frame(self, bg=bg)
        content.pack(fill='both', expand=True, padx=16, pady=14)
        if recommendation:
            recommendation_text = f'Sugerencia: {suggested.name} · {recommendation}'
            tip = tk.Label(content, text=recommendation_text, fg=p['text'],
                           bg=p['selected'], anchor='w', justify='left',
                           wraplength=450, padx=8, pady=5, font=('Segoe UI', -12))
            tip.pack(fill='x', pady=(0, 8))
            ToolTip(tip, 'Preset preseleccionado. Puedes elegir otro antes de aplicar.')
        filters = tk.Frame(content, bg=bg)
        filters.pack(fill='x', pady=(0, 10))
        self.query = tk.StringVar(self)
        self.bank = tk.StringVar(self, 'Todos')
        tk.Label(filters, text='Buscar', fg=fg, bg=bg).pack(side='left', padx=(0, 5))
        self.search = tk.Entry(filters, textvariable=self.query, width=12, relief='flat', bd=4,
                               bg=p['panel'], fg=fg, insertbackground=fg, highlightthickness=1,
                               highlightbackground=p['border'], highlightcolor=p['accent'])
        self.search.pack(side='left', expand=True, fill='x')
        ToolTip(self.search, 'Nombre o número de programa')
        if not gm:
            tk.Label(filters, text='Banco', fg=fg, bg=bg).pack(side='left', padx=(12, 5))
            banks = ['Todos', *map(str, sorted({x.bank for x in presets}))]
            self.banks = ttk.Combobox(filters, state='readonly', textvariable=self.bank,
                                      values=banks, width=7, style='Composer.TCombobox')
            self.banks.pack(side='right')
        footer = tk.Frame(content, bg=bg)
        footer.pack(side='bottom', fill='x', pady=(12, 0))
        self.counter = tk.Label(footer, text='', fg=p['muted'], bg=bg, font=('Segoe UI', -12))
        self.counter.pack(side='left')
        options = dict(bd=0, relief='flat', padx=14, pady=7, cursor='hand2',
                       font=('Segoe UI', -13, 'bold'), highlightthickness=1)
        self.apply_btn = PixelButton(footer, text='Aplicar', command=self.apply,
                                   fg='#ffffff', bg='#1458b3', activebackground='#104587',
                                   activeforeground='#ffffff', highlightbackground='#1458b3',
                                   disabledforeground='#96b7e9', **options)
        self.cancel_btn = PixelButton(footer, text='Cancelar', command=self.destroy, fg=fg, bg=p['panel'],
                                    activebackground=p['selected'], activeforeground=fg,
                                    highlightbackground=p['border'], **options)
        for button, caption, ink, margin in ((self.apply_btn, 'Aplicar', '#ffffff', 0),
                                             (self.cancel_btn, 'Cancelar', fg, 8)):
            parent._caption(button, caption, color=ink)
            if button.cget('image'):
                button.configure(width=102, height=34)
            else:
                button.configure(font=parent._pixel_font('action', True))
            button.pack(side='right', padx=margin)

        style = ttk.Style(self)
        style.configure('Presets.Treeview', rowheight=25, font=('Segoe UI', -13),
                        foreground=fg, fieldbackground=p['panel'], background=p['panel'],
                        bordercolor=p['border'], lightcolor=p['border'], darkcolor=p['border'])
        style.map('Presets.Treeview', background=[('selected', '#1458b3')],
                  foreground=[('selected', '#ffffff')])
        style.configure('Presets.Treeview.Heading', background=p['toolbar'], foreground=fg,
                        font=('Segoe UI', -12, 'bold'), padding=5, relief='flat')
        style.map('Presets.Treeview.Heading', background=[('active', p['selected'])])
        columns = ('instrument', 'program') if gm else ('instrument', 'bank', 'program')
        self.tree = ttk.Treeview(content, columns=columns, show='headings', selectmode='browse',
                                 style='Presets.Treeview', height=10)
        scrollbar = ttk.Scrollbar(content, orient='vertical', command=self.tree.yview,
                                  style='Composer.Vertical.TScrollbar')
        scrollbar.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=scrollbar.set)
        for key, title, size in (('instrument', 'Instrumento', 260), ('bank', 'Banco', 72),
                                 ('program', 'Programa', 100)):
            if key in columns:
                flexible = key == 'instrument'
                anchor = 'w' if flexible else 'center'
                self.tree.heading(key, text=title, anchor=anchor)
                self.tree.column(key, width=size, minwidth=110 if flexible else size,
                                 stretch=flexible, anchor=anchor)
        self.gm = gm
        self.tree.tag_configure('alt', background=p['toolbar'])
        self.tree.pack(fill='both', expand=True)
        self.tree.bind('<Double-Button-1>', self.double_click)
        self.search.bind('<Down>', self.enter_list)
        self.query.trace_add('write', self.filter_rows)
        self.bank.trace_add('write', self.filter_rows)
        self.bind('<Escape>', self.cancel)
        self.bind('<Return>', self.key_apply)
        self.bind('<Control-f>', self.focus_search)
        # Keep the editor's global shortcuts (Delete, Space, undo, etc.) out of this dialog.
        stack = [self]
        while stack:
            w = stack.pop()
            w.bindtags(tuple(tag for tag in w.bindtags() if tag != 'all'))
            stack.extend(w.winfo_children())
        width = min(535, self.winfo_screenwidth()-20)
        height = min(500, self.winfo_screenheight()-70)
        x = max(0, min(self.winfo_screenwidth()-width, parent.winfo_rootx()+(parent.winfo_width()-width)//2))
        y = max(0, min(self.winfo_screenheight()-height-45, parent.winfo_rooty()+(parent.winfo_height()-height)//2))
        self.geometry(f'{width}x{height}+{x}+{y}')
        self.deiconify()
        self.update_idletasks()
        self.filter_rows()
        self.grab_set()
        self.search.focus_set()

    def filter_rows(self, *_):
        query = self.query.get().strip()
        words = normalized(query).split()
        bank = self.bank.get()
        children = self.tree.get_children()
        selected = self.tree.selection()
        if children:
            self.tree.delete(*children)
        alternate = False
        for i, p in enumerate(self.presets):
            if bank != 'Todos' and str(p.bank) != bank:
                continue
            if query.isdecimal():
                if (self.gm and p.bank == 128) or query.lstrip('0') != str(p.program).lstrip('0'):
                    continue
            elif ':' in query and len(words) == 2 and all(word.isdecimal() for word in words):
                if any(a.lstrip('0') != str(b).lstrip('0') for a, b in zip(words, (p.bank, p.program))):
                    continue
            elif not all(word in self.terms[i] for word in words):
                continue
            cells = (p.name, 'Canal 10' if p.bank == 128 else f'{p.program:03d}') if self.gm else (
                p.name, str(p.bank), f'{p.program:03d}')
            self.tree.insert('', 'end', iid=str(i), values=cells, tags=('alt',) if alternate else ())
            alternate = not alternate
        visible = self.tree.get_children()
        if visible:
            key = next((k for k in (*selected, self.preferred) if self.tree.exists(k)), visible[0])
            self.tree.selection_set(key)
            self.tree.focus(key)
            self.tree.see(key)
        self.apply_btn.configure(state='normal' if visible else 'disabled')
        self.counter.configure(text=f'{len(visible)} de {len(self.presets)}' if visible else 'Sin resultados')

    def focus_search(self, _):
        self.search.focus_set()
        self.search.select_range(0, 'end')
        return 'break'

    def enter_list(self, _):
        self.tree.focus_set()
        return 'break'

    def cancel(self, _):
        self.destroy()
        return 'break'

    def double_click(self, event):
        row = self.tree.identify_row(event.y)
        if row and self.tree.identify_region(event.x, event.y) == 'cell':
            self.tree.selection_set(row)
            self.apply()
        return 'break'

    def key_apply(self, event):
        if isinstance(event.widget, tk.Button):
            event.widget.invoke()
        else:
            self.apply()
        return 'break'

    def apply(self):
        selected = self.tree.selection()
        if selected:
            self.result = self.presets[int(selected[0])]
            self.destroy()


def pick_instrument(parent, track, source, presets, suggested, gm=False, recommendation=None):
    dialog = InstrumentPicker(parent, track, source, presets, suggested, gm, recommendation)
    parent.wait_window(dialog)
    return dialog.result
