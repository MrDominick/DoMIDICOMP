"""Optional developer helper: compile fixed interface captions from local font ZIPs.

Run with Python and Pillow, passing the four ZIP or TTF paths. The finished
application reads only full phrases and does not require Pillow or the fonts.
"""
from pathlib import Path
import json
import sys
import tempfile

from PIL import ImageFont

APP = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP))
from pixel_fonts import FONTS, import_fonts

CAPTIONS = {
    'Qager': (16, ('Nuevo proyecto', 'Abrir archivo', 'Guardar proyecto', 'Exportar',
                   'Nuevo', 'Abrir', 'Guardar', 'Reproducir', 'Pausar', 'Detener', 'CLARO', 'OSCURO', 'Aplicar', 'Cancelar')),
    'Qaroxe': (16, ('Aa', 'INSTRUMENTOS', 'NOTA', 'PISTAS', 'MOSTRAR MIXER', 'OCULTAR MIXER', 'ELEGIR INSTRUMENTO')),
    'Tiny Islanders': (28, ('Mario Paint', 'Piano Roll')),
    "Wayfarer's Toy Box": (14, ('v0.20',)),
}


def phrase(font, text):
    mask = font.getmask(text, mode='1')
    x0, y0, x1, y1 = mask.getbbox()
    width, height = mask.size
    rows = []
    for y in range(y0, y1):
        bits = ''.join('1' if mask[y*width+x] else '0' for x in range(x0, x1))
        rows.append(format(int(bits, 2), 'x'))
    return {'width': x1-x0, 'rows': rows}


def compile_captions(paths):
    with tempfile.TemporaryDirectory() as tmp:
        imported = import_fonts(paths, tmp)
        if set(imported) != set(CAPTIONS):
            raise SystemExit('Faltan fuentes originales: ' + ', '.join(sorted(set(CAPTIONS)-set(imported))))
        output = {}
        for file, (family, _) in FONTS.items():
            size, labels = CAPTIONS[family]
            font = ImageFont.truetype(str(Path(tmp)/file), size)
            for label in labels:
                output[label] = {'family': family, **phrase(font, label)}
        dest = APP / 'assets' / 'ui_captions.json'
        dest.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    compile_captions(sys.argv[1:])
