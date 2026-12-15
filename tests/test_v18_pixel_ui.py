"""Pixel-perfect runtime scaling, local typography and contrast regressions."""
import hashlib
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from visual_theme import DARK, LIGHT
from pixel_fonts import import_fonts, FONTS, valid_font

ROOT = Path(__file__).resolve().parents[1]


def luminance(color):
    rgb = [int(color[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),rgb))


def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)


class LocalFontTests(unittest.TestCase):
    def test_no_font_binaries_distributed(self):
        self.assertFalse(list((ROOT/'app/assets').rglob('*.ttf')))
        self.assertFalse(list((ROOT/'app/assets').rglob('*.otf')))
        self.assertEqual(len(FONTS),4)

    def test_import_only_known_hash_and_safe_destination(self):
        data=b'local font test';name='Example.ttf'
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);archive=base/'font.zip';dest=base/'fonts'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('../../'+name,data)
                z.writestr('../../evil.exe',b'no')
                z.writestr('other.ttf',b'no')
            with patch('pixel_fonts.FONTS',{name:('Example',hashlib.sha256(data).hexdigest())}):
                self.assertEqual(import_fonts([archive],dest),['Example'])
                self.assertEqual((dest/name).read_bytes(),data)
                self.assertEqual(list(dest.iterdir()),[dest/name])
                self.assertFalse(valid_font(name,b'bad'))
            self.assertFalse((base/'evil.exe').exists())

    def test_instrument_label_contrast(self):
        for p in (LIGHT,DARK):
            for k in ('instrument_button','instrument_selected'):
                self.assertGreaterEqual(contrast(p['instrument_text'],p[k]),4.5)


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Needs Tk display')
class PixelUI18Tests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        with patch('app.get_primary_work_area',return_value=(0,0,1536,832)):
            self.a=Composer()
        self.addCleanup(self.a.destroy);self.a.update()

    def test_exact_2x_rgba_for_all_original_icons(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            for name in self.a._double_icons:
                with self.subTest(name=name):
                    source=Image.open(ROOT/'app/assets/pixel'/f'{name}.png').convert('RGBA')
                    scaled=self.a._pixel(name);self.assertIs(scaled,self.a._pixel(name))
                    self.assertEqual((scaled.width(),scaled.height()),(source.width*2,source.height*2))
                    file=Path(tmp)/'scaled.png';scaled.write(str(file),format='png')
                    actual=Image.open(file).convert('RGBA')
                    expected=source.resize(actual.size,Image.Resampling.NEAREST)
                    # Transparent RGB values are immaterial; Tk may normalize them.
                    self.assertEqual(actual.getchannel('A').tobytes(),expected.getchannel('A').tobytes())
                    self.assertEqual(Image.alpha_composite(Image.new('RGBA',actual.size,'#ffffff'),actual).tobytes(),Image.alpha_composite(Image.new('RGBA',expected.size,'#ffffff'),expected).tobytes())

    def test_header_buttons_visible_at_common_and_compact_width(self):
        a=self.a
        for w,h in ((1350,774),(920,680)):
            a.geometry(f'{w}x{h}+0+0');a.update()
            for b in a._header_buttons+[a.font_button]:
                self.assertTrue(b.winfo_ismapped())
                self.assertEqual(b.winfo_width(),b.winfo_reqwidth())
            self.assertTrue(a.theme_button.winfo_ismapped())
        self.assertTrue(a._transport_wrapped)

    def test_theme_instrument_colors_and_project_preserved(self):
        a=self.a;before=a.project.to_dict()
        for theme,p in (('dark',DARK),('light',LIGHT),('dark',DARK)):
            a.theme_name=theme;a._apply_theme(False);a.update()
            for btn,prog in a.preset_buttons:
                self.assertEqual(btn.cget('bg'),p['instrument_selected'] if prog==a.track().program else p['instrument_button'])
                self.assertEqual(btn.cget('fg'),p['instrument_text'])
            self.assertEqual(a.project.to_dict(),before)

    def test_font_import_cancel_preserves_project(self):
        a=self.a;before=a.project.to_dict()
        with patch('app.filedialog.askopenfilenames',return_value=()),patch('app.import_fonts') as imp:
            a.font_button.invoke();imp.assert_not_called()
        self.assertEqual(a.project.to_dict(),before)
