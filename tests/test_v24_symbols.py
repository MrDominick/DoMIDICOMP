"""Instrument identity, cross-bank selection and pixel-note regressions."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from midi_core import Note, Project, Track, PALETTE, load_project, save_project
from note_symbols import GLYPHS, symbol_for_track, sprite_scale, make_sprite
from sf2_reader import SFPreset, read_presets, suggest_preset, suggested_preset
from sound_identity import sound_name_program

FONT = Path(__file__).resolve().parents[1] / 'app/assets/soundfonts/TimGM6mb.sf2'


class PresetMatchingTests(unittest.TestCase):
    def test_all_128_gm_instruments_in_default_font(self):
        presets = read_presets(FONT)
        for program in range(128):
            with self.subTest(program=program):
                result = suggested_preset(Track(1,'GM',program=program), presets)
                self.assertEqual((result.bank,result.program),(0,program))

    def test_name_wins_over_wrong_numeric_slot_in_custom_bank(self):
        track = Track(1,'Melody',program=71)
        presets = [SFPreset(0,71,'Acoustic Grand Piano'),
                   SFPreset(7,3,'Studio Clarinet'),
                   SFPreset(0,70,'Bassoon')]
        result = suggest_preset(track,presets)
        self.assertEqual(result.preset, presets[1])
        self.assertIn('nombre', result.reason)

    def test_replace_sf2_uses_actual_selected_sound_not_original_gm(self):
        t = Track(1,'Piano',program=0,soundfont_path='old.sf2',
                  sf2_bank=7,sf2_preset=3,sf2_name='Studio Clarinet')
        presets = [SFPreset(7,3,'Acoustic Piano'),
                   SFPreset(0,0,'Piano'),
                   SFPreset(9,88,'Studio Clarinet'),
                   SFPreset(0,71,'Clarinet')]
        self.assertEqual(suggested_preset(t,presets,'new.sf2'),presets[2])
        self.assertEqual(suggested_preset(t,presets,'old.sf2'),presets[0])
        self.assertEqual(suggested_preset(t,presets[:2]+presets[3:],'new.sf2'),presets[3])
        self.assertEqual(t.program,0)

    def test_family_fallback_and_no_match_explanation(self):
        t = Track(1,'Violin',program=40)
        presets = [SFPreset(0,0,'Piano'), SFPreset(3,5,'Cello'),
                   SFPreset(0,40,'Trumpet'),SFPreset(0,48,'Strings')]
        result = suggest_preset(t,presets)
        self.assertEqual(result.preset,presets[1])
        self.assertIn('familia',result.reason)
        result = suggest_preset(t,presets[:1])
        self.assertIn('Sin coincidencia',result.reason)
        t = Track(1,'Oboe',program=68)
        result = suggest_preset(t,[SFPreset(0,0,'Piano'),SFPreset(1,2,'Clarinet')])
        self.assertEqual(result.preset.name,'Clarinet')

    def test_percussion_stays_separate_even_when_gm_differs(self):
        t=Track(1,'Drums',program=-1,drum_kit=8)
        presets=[SFPreset(0,8,'Celesta'),SFPreset(128,0,'Standard'),SFPreset(128,8,'Room')]
        self.assertEqual(suggested_preset(t,presets),presets[2])
        self.assertEqual(suggested_preset(t,presets[:2]),presets[1])
        self.assertIn('Sin coincidencia',suggest_preset(t,presets[:1]).reason)
        t.program=71
        t.soundfont_path='old.sf2'
        t.sf2_bank=128
        t.sf2_preset=8
        t.sf2_name='Room'
        self.assertEqual(suggested_preset(t,presets,'new.sf2'),presets[2])

    def test_unknown_gm_number_and_name_boundary(self):
        self.assertEqual(sound_name_program('BariSax (TB) v2.3'),67)
        self.assertEqual(sound_name_program('Studio Bassoon'),70)
        self.assertEqual(sound_name_program('Clarinete (solo)'),71)
        self.assertIsNone(sound_name_program('Opaque Patch ABC'))
        t=Track(1,'Clarinet',program=71)
        p=SFPreset(0,71,'Opaque Patch ABC')
        self.assertEqual(suggested_preset(t,[SFPreset(0,0,'Piano'),p]),p)


class GlyphTests(unittest.TestCase):
    def test_all_programs_have_distinct_family_shapes(self):
        self.assertGreaterEqual(len(GLYPHS),20)
        self.assertEqual(len(set(GLYPHS.values())),len(GLYPHS))
        for symbol, rows in GLYPHS.items():
            self.assertEqual(len(rows),9,symbol)
            self.assertTrue(all(len(row)==9 and set(row)<=set('.X#+') for row in rows),symbol)
            self.assertIn('#',''.join(rows),symbol)
        for program in range(-1,128):
            self.assertIn(symbol_for_track(Track(1,'T',program=program)),GLYPHS)
        kinds=[symbol_for_track(Track(1,'T',program=p)) for p in (0,24,32,40,65,73,80,-1)]
        self.assertEqual(len(set(kinds)),8)
        self.assertEqual(sprite_scale(28,23),2)
        self.assertEqual(sprite_scale(9,23),1)

    def test_effective_sf2_identity_and_roundtrip(self):
        t=Track(1,'Piano',program=0,soundfont_path='missing.sf2',sf2_bank=9,
                sf2_preset=2,sf2_name='Studio Clarinet',notes=[Note(1,0,240,64)])
        self.assertEqual(symbol_for_track(t),'reed')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.mcp'
            save_project(p,Project(tracks=[t]))
            restored=load_project(p).tracks[0]
            self.assertEqual(symbol_for_track(restored),'reed')
            self.assertEqual(restored.program,0)
        t.sf2_bank=128
        self.assertEqual(symbol_for_track(t),'drums')
        t.soundfont_path=''
        self.assertEqual(symbol_for_track(t),'piano')


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Needs Tk display')
class NoteSymbolGuiTests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        self.a=Composer()
        self.a.geometry('1350x774+0+0')
        self.a.project=Project(tracks=[
            Track(1,'Piano',program=0,notes=[Note(1,0,240,64),Note(2,480,480,64)]),
            Track(2,'Guitar',program=24,channel=1,color=PALETTE[2],notes=[Note(3,240,240,66)]),
            Track(3,'Clarinet',program=71,channel=2,color=PALETTE[4],notes=[Note(4,720,240,68)])])
        self.a._sync_from_project()
        self.a.update()

    def tearDown(self):
        self.a.destroy()

    def glyph_item(self,id):
        return next(i for i in self.a.canvas.find_withtag('note:'+str(id))
                    if self.a.canvas.type(i)=='image')

    def test_shape_color_cache_selection_and_roll(self):
        a=self.a
        a.mode.set('simple')
        a.redraw()
        c=a.canvas
        first=self.glyph_item(1)
        second=self.glyph_item(2)
        guitar=self.glyph_item(3)
        self.assertIn('symbol:piano',c.gettags(first))
        self.assertIn('symbol:guitar',c.gettags(guitar))
        self.assertEqual(c.itemcget(first,'image'),c.itemcget(second,'image'))
        self.assertNotEqual(c.itemcget(first,'image'),c.itemcget(guitar,'image'))
        self.assertEqual(a.mixer_panel._strip_state[2]['note_symbol'][0],'guitar')
        old=c.itemcget(first,'image')
        a.redraw()
        self.assertEqual(c.itemcget(self.glyph_item(1),'image'),old)
        self.assertTrue(a._find_note(a._tick_x(240)+7,a._pitch_y(66))[1].id==3)
        a.selected_note_id=1
        a.redraw()
        self.assertTrue(any(c.type(i)=='rectangle' for i in c.find_withtag('note:1')))
        a.mode.set('roll')
        a.change_mode()
        self.assertFalse(c.find_withtag('note_symbol'))
        self.assertTrue(any(c.type(i)=='rectangle' for i in c.find_withtag('note:1')))
        a.mode.set('simple');a.change_mode()
        self.assertTrue(c.find_withtag('symbol:piano'))

    def test_integer_pixel_scaling_and_dense_grid(self):
        a=self.a
        small=make_sprite(a,'guitar','#42c76a','#263950')
        big=make_sprite(a,'guitar','#42c76a','#263950',2)
        self.assertEqual((big.width(),big.height()),(18,18))
        for y in range(18):
            for x in range(18):
                self.assertEqual(big.transparency_get(x,y),small.transparency_get(x//2,y//2))
                self.assertEqual(big.get(x,y),small.get(x//2,y//2))
        a.grid_choice.set('1/16')
        a.zoom_var.set(36)
        a.redraw()
        img=a.canvas.itemcget(self.glyph_item(1),'image')
        self.assertEqual(int(a.tk.call('image','width',img)),9)
        self.assertEqual(int(a.tk.call('image','height',img)),9)

    def test_soundfont_recommendation_is_preselected_then_updates_symbols(self):
        a=self.a
        t=a.project.tracks[0]
        # Simulate the real SF2 file reading while exercising the actual dialog.
        presets=[SFPreset(0,0,'Trumpet'),SFPreset(7,9,'Studio Grand Piano'),
                 SFPreset(7,10,'Studio Clarinet')]
        original=a.project.to_dict()
        def choose(dialog):
            self.assertEqual(dialog.tree.item(dialog.tree.selection()[0],'values')[0],'Studio Grand Piano')
            dialog.query.set('Studio Clarinet')
            dialog.apply()
        with patch('app.read_presets',return_value=presets), patch.object(a,'wait_window',side_effect=choose):
            a._select_soundfont(t,'custom.sf2')
        self.assertEqual(t.sf2_name,'Studio Clarinet')
        self.assertEqual(t.program,0)
        self.assertIn('symbol:reed',a.canvas.gettags(self.glyph_item(1)))
        self.assertEqual(a.mixer_panel._strip_state[1]['note_symbol'][0],'reed')
        a.undo()
        self.assertEqual(a.project.to_dict(),original)
        self.assertIn('symbol:piano',a.canvas.gettags(self.glyph_item(1)))
