"""Optional, local-only UI fonts supplied by the user. No network or global install."""
from __future__ import annotations
import ctypes
import ctypes.util
import hashlib
import os
import sys
import zipfile
from pathlib import Path
from tkinter import font as tkfont
from visual_theme import preferences_file

# Exact supplied versions. Only these files are accepted, not arbitrary archive paths.
FONTS = {
    'Qager-zrlmw.ttf': ('Qager', '4f4328634d0dcb9c064c0854dc64d0e0b73feeacc5c9c451ac7626cc0f915be9'),
    'Qaroxe-zrllw.ttf': ('Qaroxe', '1318d9aac47c7adf8fc99996afaf0271d1a4f2d0882f3cbb2cb8c0880fb1ed49'),
    'TinyIslanders-nOYg.ttf': ('Tiny Islanders', '2881ac5905848a2e2092636100a338e53ee83fe79b16640754cf69e30b26d10f'),
    'WayfarersToyBoxRegular-gxxER.ttf': ("Wayfarer's Toy Box", 'a512dfda3776b74847a30af28f2b05140b064fca70817472b4d2fab438e7e0e2'),
}
ROLES = {'action': ('Qager', 18), 'heading': ('Qaroxe', 18),
         'mode': ('Tiny Islanders', 23), 'version': ("Wayfarer's Toy Box", 12)}
_registered = set()


def font_directory():
    return preferences_file().parent / 'ui_fonts'


def valid_font(name, data):
    return name in FONTS and len(data) <= 100_000 and hashlib.sha256(data).hexdigest() == FONTS[name][1]


def import_fonts(paths, destination=None):
    """Import known user-owned font files; never extract an archive wholesale."""
    dest = Path(destination) if destination is not None else font_directory()
    imported = set()
    for path in map(Path, paths):
        if path.suffix.lower() == '.zip':
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    name = Path(member.filename).name
                    if name in FONTS and member.file_size <= 100_000:
                        data = archive.read(member)
                        if valid_font(name, data):
                            dest.mkdir(parents=True, exist_ok=True)
                            (dest / name).write_bytes(data)
                            imported.add(FONTS[name][0])
        elif path.name in FONTS and path.stat().st_size <= 100_000:
            data = path.read_bytes()
            if valid_font(path.name, data):
                dest.mkdir(parents=True, exist_ok=True)
                (dest / path.name).write_bytes(data)
                imported.add(FONTS[path.name][0])
    return sorted(imported)


def register_local_fonts():
    """Register before Tk starts. Windows FR_PRIVATE; Linux process fontconfig."""
    for name in FONTS:
        path = font_directory() / name
        try:
            if path in _registered or not path.is_file() or path.stat().st_size > 100_000:
                continue
            if not valid_font(name, path.read_bytes()):
                continue
            if sys.platform == 'win32':
                add = ctypes.WinDLL('gdi32').AddFontResourceExW
                add.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
                add.restype = ctypes.c_int
                ok = add(str(path), 0x10, None)  # FR_PRIVATE, not global
            elif sys.platform.startswith('linux'):
                library = ctypes.util.find_library('fontconfig')
                if not library:
                    continue
                add = ctypes.CDLL(library).FcConfigAppFontAddFile
                add.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
                add.restype = ctypes.c_int
                ok = add(None, os.fsencode(path))
            else:
                ok = False
            if ok:
                _registered.add(path)
        except (OSError, AttributeError, ValueError):
            continue


class PixelTypography:
    def __init__(self, root):
        self.root = root
        self.families = {name.casefold(): name for name in tkfont.families(root)}
        self.active = {}
        for family, _ in ROLES.values():
            # Some Windows Tk builds do not list private fonts but can select them.
            try:
                actual = tkfont.Font(root=root, family=family, size=12).actual('family')
                if actual.casefold() == family.casefold():
                    self.active[family] = actual
                elif family.casefold() in self.families:
                    self.active[family] = self.families[family.casefold()]
            except Exception:
                pass
        self.fallback = self.families.get('fixedsys', tkfont.nametofont('TkFixedFont', root=root).actual('family'))

    def font(self, role, compact=False):
        family, px = ROLES[role]
        if family in self.active:
            return (self.active[family], -(px - (2 if compact and role != 'version' else 0)))
        # Readable system fallback, no downloaded fonts required.
        return (self.fallback, -(12 if role == 'version' or compact else 14))
