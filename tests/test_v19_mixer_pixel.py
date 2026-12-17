"""Reference strip geometry, interaction, colors and reserved expansion area."""
import os
import unittest
from unittest.mock import patch
from midi_core import Track, PALETTE
from visual_theme import strip_palette
from test_v18_pixel_ui import contrast


class PaletteTests(unittest.TestCase):
    def test_reference_green_and_contrast(self):
        p=strip_palette(PALETTE[1],'dark')
        for key,ref in [('base','#1e482a'),('head','#2f7b3f'),('border','#45d771')]:
            rgb=lambda c: [int(c[i:i+2],16) for i in (1,3,5)]
            self.assertLessEqual(max(abs(a-b) for a,b in zip(rgb(p[key]),rgb(ref))),22)
        for theme in ('light','dark'):
            for color in PALETTE+['#ffffff','#000000','#ff0000']:
                p=strip_palette(color,theme)
                for fg,bg in [('text','base'),('muted','base'),('head_text','head'),('accent_text','border'),('control_text','control'),('entry_text','entry')]:
                    with self.subTest(theme=theme,color=color,fg=fg):
                        self.assertGreaterEqual(contrast(p[fg],p[bg]),4.5)


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Needs Tk display')
class PixelMixerTests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        with patch('app.get_primary_work_area',return_value=(0,0,1536,832)):
            self.a=Composer()
        self.addCleanup(self.a.destroy)
        self.a.project.tracks=[Track(1,'Piano',color=PALETTE[1]),Track(2,'Bajo',channel=1,color=PALETTE[0])]
        self.a._sync_from_project();self.a.update();self.m=self.a.mixer_panel
        self.s=self.m._strip_state[1]

    def test_exact_strip_geometry_and_empty_middle(self):
        m,s=self.m,self.s;outer=m._strip_widgets[1];base=m._strip_bases[1]
        self.assertEqual((outer.winfo_width(),outer.winfo_height()),(204,264))
        self.assertEqual((base.winfo_width(),base.winfo_height()),(200,260))
        self.assertEqual((s['entry'].winfo_x(),s['entry'].winfo_y()),(4,22))
        self.assertEqual((s['combo'].winfo_x(),s['combo'].winfo_y()),(36,241))
        self.assertEqual(m._meters[1].winfo_x(),41)
        for i,field in enumerate(('pan','reverb','delay_mix','delay_feedback')):
            w,n=s['sliders'][field]
            self.assertEqual((w.winfo_x(),w.winfo_y()),(92,89+19*i))
            self.assertLessEqual(w.winfo_x()+w.winfo_width(),n.winfo_x())
        for w in base.winfo_children():
            self.assertTrue(w.winfo_y()+w.winfo_height()<=164 or w.winfo_y()>=241)
            self.assertLessEqual(w.winfo_x()+w.winfo_width(),200)
            self.assertLessEqual(w.winfo_y()+w.winfo_height(),260)
        self.assertEqual(m._strip_widgets[2].winfo_x()-outer.winfo_x(),m.STRIP_STEP)

    def test_pixel_faders_and_model_mouse_keyboard(self):
        t=self.a.get_track(1)
        for field,(slider,label) in self.s['sliders'].items():
            for item in slider.find_all():
                self.assertEqual(slider.type(item),'rectangle')
                self.assertTrue(all(v==int(v) for v in slider.coords(item)))
            start,end=slider._bounds()
            x,y=(slider.winfo_width()//2,start) if slider.vertical else (end,slider.winfo_height()//2)
            slider.event_generate('<ButtonPress-1>',x=x,y=y)
            slider.event_generate('<ButtonRelease-1>',x=x,y=y);self.a.update()
            self.assertEqual(getattr(t,field),slider.maximum)
            self.assertEqual(label.cget('text'),str(slider.maximum))
            slider._step(-1)
            self.assertEqual(getattr(t,field),slider.maximum-1)
        self.a.undo();self.a.update()
        self.assertEqual(self.a.get_track(1).delay_feedback,85)

    def test_color_select_rename_and_delay(self):
        a,m,s=self.a,self.m,self.s
        with patch.object(a,'choose_track_color') as choose:
            s['dot'].invoke();choose.assert_called_once_with(1)
        m._strip_titles[2][1].invoke();self.assertEqual(a.active_track_id,2)
        s['name'].set('Piano nuevo');m._rename(1,s['name'].get(),s['entry']);a.update()
        self.assertEqual(a.get_track(1).name,'Piano nuevo')
        s['combo'].set('1/8');s['combo'].event_generate('<<ComboboxSelected>>');a.update()
        self.assertEqual(a.get_track(1).delay_division,'1/8')
        m._toggle_buttons[(1,'mute')].invoke();self.assertTrue(a.get_track(1).mute)
        m._toggle_buttons[(1,'solo')].invoke();self.assertTrue(a.get_track(1).solo);self.assertFalse(a.get_track(1).mute)

    def test_gm_sf2_and_preset_actions(self):
        a,m,s=self.a,self.m,self.s
        self.assertEqual(s['gm'].cget('state'),'disabled')
        with patch.object(a,'choose_soundfont') as choose:
            s['sf2'].invoke();choose.assert_called_once_with(1)
        a.get_track(1).soundfont_path='example.sf2';m.refresh();a.update()
        s=m._strip_state[1];self.assertEqual(s['gm'].cget('state'),'normal')
        with patch.object(a,'choose_sf2_preset') as preset:
            s['preset'].invoke();preset.assert_called_once_with(1)
        s['gm'].invoke();a.update();self.assertEqual(a.get_track(1).soundfont_path,'')
        self.assertEqual(m._strip_state[1]['gm'].cget('state'),'disabled')

    def test_theme_keeps_geometry_levels_and_selection(self):
        a,m=self.a,self.m;before=dict(m._strip_widgets)
        m._meters[1].set_levels(.5,.75)
        for theme in ('dark','light','dark'):
            a.theme_name=theme;a._apply_theme(False);a.update()
            self.assertEqual(before,m._strip_widgets)
            self.assertEqual(m._meters[1].levels,(6,9))
            pal=strip_palette(a.get_track(1).color,theme)
            self.assertEqual(m._strip_widgets[1].cget('bg'),pal['border'])
            self.assertEqual(m._strip_bases[1].cget('bg'),pal['base'])
            self.assertEqual(m._strip_state[1]['combo'].winfo_y(),241)

    def test_shallow_dock_footer_reachable_by_vertical_scroll(self):
        a,m=self.a,self.m
        x,y=a.workspace.sash_coord(0)
        a.workspace.sash_place(0,x,y+90);a.update()
        self.assertTrue(m.vbar.winfo_ismapped())
        m._yscroll('moveto',1);a.update()
        self.assertAlmostEqual(m.canvas.yview()[1],1.)
        self.assertEqual(m._strip_state[1]['combo'].winfo_y(),241)
