import os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from midi_core import Track, Note, PALETTE, save_project, load_project
from visual_theme import strip_palette

@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Needs Tk display')
class PixelGuiTests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        with patch('app.get_primary_work_area',return_value=(0,0,1536,832)):
            self.app=Composer()
        self.addCleanup(self.app.destroy)
        self.app.update()
        self.app.project.tracks.extend([Track(id=2,name='Bajo',channel=1,color=PALETTE[1]),Track(id=3,name='Metales',channel=2,color=PALETTE[2])])
        self.app._sync_from_project(); self.app.update()
    def test_brand_actions_and_mode(self):
        a=self.app
        self.assertIn('DoMIDICOMP',a.title())
        self.assertTrue(a.brand_title_label.cget('image'))
        self.assertEqual(len({b.cget('bg') for b in a._action_buttons}),4)
        self.assertTrue(all(b.cget('compound')=='top' for b,_ in a.preset_buttons))
        a.mode.set('roll');a.change_mode();self.assertEqual(a.mode_buttons[1].cget('bg'),'#124d9f')
    def test_color_independent_and_saved_undoable(self):
        a=self.app;a.theme_name='dark';a._apply_theme(False)
        m=a.mixer_panel
        self.assertEqual(len({w.cget('bg') for w in m._strip_bases.values()}),3)
        old=a.get_track(2).color
        with patch('app.colorchooser.askcolor',return_value=((170,70,100),'#aa4664')):
            a.choose_track_color(2)
        self.assertEqual(a.get_track(2).color,'#aa4664')
        self.assertEqual(m._strip_bases[2].cget('bg'),strip_palette('#aa4664','dark')['base'])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'colors.mcp';save_project(str(f),a.project)
            self.assertEqual(load_project(str(f)).tracks[1].color,'#aa4664')
        a.undo();self.assertEqual(a.get_track(2).color,old)
    def test_activity_pan_mute_solo_decay(self):
        a=self.app;m=a.mixer_panel;t=a.get_track(2);t.pan=0;t.volume=127
        now=time.perf_counter();m.update_activity({2:(127,now)},{2},now)
        self.assertEqual(m._meters[2].levels,(12,0));self.assertEqual(m._meters[1].levels,(0,0))
        t.mute=True;m.update_activity({2:(127,now)},{2},now);self.assertEqual(m._meters[2].levels,(0,0))
        t.mute=False;t.pan=127;m.update_activity({2:(127,now)},{2},now);self.assertEqual(m._meters[2].levels,(0,12))
        a.get_track(1).solo=True;m.update_activity({2:(127,now)},{2},now);self.assertEqual(m._meters[2].levels,(0,0))
        a.get_track(1).solo=False;m.update_activity({2:(127,now)},set(),now+1);self.assertEqual(m._meters[2].levels,(0,0))
        m.update_activity({2:(127,now)},{2},now);a.stop_play();self.assertEqual(m._meters[2].levels,(0,0))
    def test_reflow_and_show_button(self):
        a=self.app;a.geometry('920x680+0+0');a.update()
        self.assertTrue(a._track_wrapped);self.assertTrue(a._transport_wrapped)
        for b in (a.adjust_track_button,a.adjust_note_button,a.theme_button,a.create_track_button,a.delete_track_button):self.assertTrue(b.winfo_ismapped())
        a.toggle_mixer();a.update();self.assertTrue(a.mixer_button.winfo_ismapped())
        a.mixer_button.invoke();a.update();self.assertTrue(a.mixer_panel.hide_button.winfo_ismapped())
        a.geometry('1350x774+0+0');a.update();self.assertFalse(a._track_wrapped)
    def test_both_themes_preserve_project(self):
        a=self.app;data=a.project.to_dict()
        for theme in ('light','dark'):
            a.theme_name=theme;a._apply_theme(False);a.update()
            self.assertEqual(a.project.to_dict(),data)
            self.assertEqual(a.mixer_panel._strip_bases[2].cget('bg'),strip_palette(PALETTE[1],theme)['base'])
            self.assertEqual(a.adjust_note_button.cget('fg'),'#ffffff')

class PixelAssetTests(unittest.TestCase):
    def test_integer_mushroom(self):
        from PIL import Image,ImageChops
        p=Path(__file__).resolve().parents[1]/'app/assets';source=Image.open(p/'pixel/icon_sheet_original.png').convert('RGBA').crop((64,320,192,448))
        actual=Image.open(p/'pixel/mario.png').convert('RGBA')
        self.assertEqual(actual.size,(32,32));self.assertEqual(actual.tobytes(),source.resize((32,32),Image.Resampling.NEAREST).tobytes())

    def test_inactive_note_keeps_track_hue(self):
        from visual_theme import mix_hex,DARK
        from app import Composer
        a=Composer()
        try:
            a.theme_name='dark';a._apply_theme(False)
            t=Track(id=2,name='Bajo',color=PALETTE[1],notes=[Note(20,0,240,64)])
            a.project.tracks.append(t);a._sync_from_project()
            items=a.canvas.find_withtag('note:20')
            symbol=next(i for i in items if a.canvas.type(i)=='image')
            name=a.canvas.itemcget(symbol,'image')
            sprite=next(image for image in a._note_sprites.values() if str(image)==name)
            rgb=tuple(int(x/257) for x in a.winfo_rgb(mix_hex(t.color,DARK['panel'],.30)))
            self.assertIn(rgb,[sprite.get(x,y) for x in range(sprite.width())
                               for y in range(sprite.height()) if not sprite.transparency_get(x,y)])
        finally:a.destroy()
