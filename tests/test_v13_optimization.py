"""Pixel-grid and mixer reuse regression tests."""
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from midi_core import Track, Note, PALETTE

class PixelPerfectTests(unittest.TestCase):
    def test_all_14_icons_are_exact_original_pixel_blocks(self):
        from PIL import Image
        root=Path(__file__).resolve().parents[1]/'app/assets/pixel'
        source=Image.open(root/'icon_sheet_original.png').convert('RGBA')
        boxes={}
        for row,names in enumerate((('new','open','save','export','zoom'),('mario','roll','undo','redo'),('moon','moon_inactive','sun','sun_inactive'))):
            for col,name in enumerate(names):
                boxes[name]=(col*256+64,row*256+64,col*256+192,row*256+192) if row<2 else (col*256+64,576,col*256+256,768)
        boxes['mixer']=(1024,256,1216,448)
        for name,box in boxes.items():
            with self.subTest(name=name):
                original=source.crop(box)
                icon=Image.open(root/(name+'.png')).convert('RGBA')
                self.assertEqual(icon.size,(original.width//4,original.height//4))
                self.assertEqual(icon.resize(original.size,Image.Resampling.NEAREST).tobytes(),original.tobytes())

@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Needs Tk display')
class MixerReuseTests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        with patch('app.get_primary_work_area',return_value=(0,0,1536,832)):
            self.a=Composer()
        self.addCleanup(self.a.destroy)
        self.a.update()
        self.a.project.tracks=[Track(id=i+1,name=f'Pista {i+1}',channel=i%16,color=PALETTE[i%len(PALETTE)]) for i in range(12)]
        self.a._sync_from_project(); self.a.update()
        self.m=self.a.mixer_panel
    def test_reopen_does_not_refresh_or_create_strips(self):
        a,m=self.a,self.m
        m.canvas.xview_moveto(.7);a.update()
        x=m.canvas.xview()[0]; before=dict(m._strip_widgets)
        a.workspace.sash_place(0,0,150);a.update()
        h=m.winfo_height()
        with patch.object(m,'refresh',side_effect=AssertionError('refresh on reopen')), patch.object(m,'_create_strip',side_effect=AssertionError('strip rebuilt')):
            for _ in range(4):
                a.toggle_mixer();a.update();a.toggle_mixer();a.update()
        self.assertEqual(before,m._strip_widgets)
        self.assertAlmostEqual(m.canvas.xview()[0],x,places=2)
        self.assertLessEqual(abs(m.winfo_height()-h),5)
    def test_hidden_changes_and_undo_reuse_existing_widgets(self):
        a,m=self.a,self.m
        before=dict(m._strip_widgets)
        a.toggle_mixer();a.update()
        a.push_undo();t=a.get_track(3);t.name='Nuevo nombre';t.volume=17;t.pan=120;t.notes.append(Note(42,0,240,64));t.delay_division='1/8';t.mute=True
        a._sync_from_project();a.update()
        a.toggle_mixer();a.update()
        self.assertEqual(before,m._strip_widgets)
        state=m._strip_state[3]
        self.assertEqual(state['name'].get(),'Nuevo nombre')
        self.assertEqual(state['meta'].cget('text'),'Ch 3 · 1 notas')
        self.assertEqual(state['sliders']['volume'][0].value,17)
        self.assertEqual(state['sliders']['pan'][1].cget('text'),'120')
        self.assertEqual(state['division'].get(),'1/8')
        self.assertEqual(m._toggle_buttons[(3,'mute')].cget('bg'),'#ca5556')
        a.undo();a.update()
        self.assertEqual(before,m._strip_widgets)
        self.assertEqual(state['sliders']['volume'][0].value,100)
        self.assertEqual(state['name'].get(),'Pista 3')
    def test_only_affected_strip_rebuilt_on_soundfont_change(self):
        a,m=self.a,self.m;before=dict(m._strip_widgets)
        a.get_track(2).soundfont_path='test.sf2';a.refresh_mixer();a.update()
        self.assertNotEqual(before[2],m._strip_widgets[2])
        self.assertTrue(all(before[k] is m._strip_widgets[k] for k in before if k!=2))
        self.assertEqual(len(m._sliders),60)
        a.project.tracks.pop(1);a.project.tracks.append(Track(id=25,name='New'))
        a._sync_from_project();a.update()
        self.assertNotIn(2,m._strip_widgets);self.assertIn(25,m._strip_widgets)
        self.assertEqual(m._strip_state[3]['index'],1)
        self.assertEqual(len(m._sliders),60)
    def test_theme_uses_active_and_inactive_original_icons(self):
        a=self.a
        for theme in ('light','dark'):
            a.theme_name=theme;a._apply_theme(False);a.update()
            self.assertEqual(a.moon_button.cget('image'),str(a._pixel('moon' if theme=='dark' else 'moon_inactive', a._large_accessory_scale())))
            self.assertEqual(a.sun_button.cget('image'),str(a._pixel('sun' if theme=='light' else 'sun_inactive', a._large_accessory_scale())))
            self.assertEqual(a.zoom_icon.cget('image'),str(a._pixel('zoom')))
    def test_activity_meter_updates_only_changed_cells(self):
        meter=self.m._meters[1];meter.set_levels(0,0)
        with patch.object(meter,'itemconfigure',wraps=meter.itemconfigure) as update:
            meter.set_levels(1/12,0)
            self.assertEqual(update.call_count,1)
            meter.set_levels(1/12,0)
            self.assertEqual(update.call_count,1)
