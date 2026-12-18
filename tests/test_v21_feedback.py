"""Pointer feedback, persistent selections and fixed theme geometry."""
import os
import tkinter as tk
import unittest
from unittest.mock import patch

from app import Composer
from visual_theme import PixelButton, PixelRadio, LIGHT, DARK


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'Needs Tk display')
class FeedbackTests(unittest.TestCase):
    def setUp(self):
        with patch('app.get_primary_work_area', return_value=(0,0,1536,832)), patch('app.load_theme', return_value='light'):
            self.app = Composer()
        self.addCleanup(self.close_app)
        self.app.update()

    def close_app(self):
        self.app.dirty = False
        self.app.on_exit()

    def event(self, button, event, **options):
        button.event_generate(event, x=3, y=3, **options)
        self.app.update_idletasks()

    def test_action_and_mixer_buttons_hover_press_release_leave(self):
        a = self.app
        for b in (a._action_buttons[0], a.preset_buttons[4][0],
                  a.mixer_panel.hide_button, a.mixer_panel._toggle_buttons[(1,'mute')]):
            # Prevent testing destructive action commands; keep native dispatch.
            clicked = []
            command = b.cget('command')
            b.configure(command=lambda: clicked.append(1))
            try:
                self.event(b, '<Leave>')
                rest = b.cget('bg')
                geom = b.winfo_reqwidth(), b.winfo_reqheight()
                self.event(b, '<Enter>')
                hover = b.cget('bg')
                self.assertNotEqual(hover, rest)
                self.event(b, '<ButtonPress-1>')
                self.assertNotEqual(b.cget('bg'), hover)
                self.assertNotEqual(b.cget('bg'), rest)
                self.event(b, '<ButtonRelease-1>')
                self.assertEqual(b.cget('bg'), hover)
                self.assertEqual(clicked, [1])
                self.event(b, '<Leave>')
                self.assertEqual(b.cget('bg'), rest)
                self.assertEqual(geom, (b.winfo_reqwidth(), b.winfo_reqheight()))
            finally:
                b.configure(command=command)

    def test_cancel_drag_and_disabled(self):
        a = self.app
        calls=[]
        b=PixelButton(a, text='test', bg='#2455a3', command=lambda: calls.append(1))
        b.place(x=20,y=90)
        a.update_idletasks()
        self.event(b,'<Enter>')
        self.event(b,'<ButtonPress-1>')
        self.event(b,'<Leave>',state=0x100)
        self.assertEqual(b.cget('bg'),'#2455a3')
        b.event_generate('<ButtonRelease-1>',x=-2,y=-2)
        a.update_idletasks()
        self.assertEqual(calls,[])
        b.configure(state='disabled')
        self.event(b,'<Enter>')
        self.event(b,'<ButtonPress-1>')
        self.event(b,'<ButtonRelease-1>')
        self.assertEqual(b.cget('bg'),'#2455a3')
        self.assertEqual(calls,[])
        b.destroy()

    def test_radio_selection_moves_glow_without_resizing(self):
        a=self.app
        simple, roll=a.mode_buttons
        geometry=[(b.winfo_reqwidth(),b.winfo_reqheight()) for b in (simple,roll)]
        self.assertEqual(simple.cget('highlightbackground'),'#72c9ff')
        self.assertNotEqual(roll.cget('highlightbackground'),'#72c9ff')
        roll.invoke()
        self.assertEqual(a.mode.get(),'roll')
        self.assertEqual(roll.cget('highlightbackground'),'#72c9ff')
        self.assertNotEqual(simple.cget('highlightbackground'),'#72c9ff')
        self.event(roll,'<Enter>')
        self.event(roll,'<ButtonPress-1>')
        self.event(roll,'<ButtonRelease-1>')
        self.event(roll,'<Leave>')
        self.assertEqual(roll.cget('highlightbackground'),'#72c9ff')
        self.assertEqual(geometry,[(b.winfo_reqwidth(),b.winfo_reqheight()) for b in (simple,roll)])

    def test_theme_label_fixed_in_both_caption_modes(self):
        a=self.app
        for width,height in ((1350,774),(920,680),(1536,832)):
            a.geometry(f'{width}x{height}+0+0')
            a.update()
            for fonts in ({}, {'Qager':'Liberation Sans'}):
                a.typography.captions.active=fonts
                sizes=[]
                for theme,label in (('light','CLARO'),('dark','OSCURO'),('light','CLARO')):
                    a.theme_name=theme
                    a._apply_theme(False)
                    a.update()
                    self.assertEqual(a.theme_button.cget('text'),label)
                    self.assertTrue(a.theme_button.winfo_ismapped())
                    self.assertEqual(a.sun_button._selection_glow is not None,theme=='light')
                    self.assertEqual(a.moon_button._selection_glow is not None,theme=='dark')
                    sizes.append((a.theme_button.winfo_width(), a.theme_button.winfo_height()))
                    self.assertGreaterEqual(a.theme_button.winfo_width(), a.theme_button.winfo_reqwidth())
                self.assertEqual(sizes, [sizes[0]]*3)

    def test_hover_retheme_and_new_track_inherit_feedback(self):
        a=self.app
        b=a.preset_buttons[4][0]
        self.event(b,'<Enter>')
        a.theme_name='dark'
        a._apply_theme(False)
        self.event(b,'<Leave>')
        self.assertEqual(b.cget('bg'), DARK['instrument_button'])
        a.theme_name='light'
        a._apply_theme(False)
        self.assertEqual(b.normal_color('background'), LIGHT['instrument_button'])
        a.add_track()
        b=a.mixer_panel._toggle_buttons[(a.track().id,'solo')]
        self.assertIsInstance(b,PixelButton)
        b.invoke()
        self.assertTrue(a.track().solo)
        self.assertEqual(b.cget('highlightbackground'),'#ffe28a')
        b.invoke()
        self.assertFalse(a.track().solo)
        self.assertNotEqual(b.cget('highlightbackground'),'#ffe28a')
        a.dirty=False
