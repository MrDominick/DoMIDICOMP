"""Regression tests for the time display, seek and pause/resume."""
import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from midi_core import Note, Project, Track
from playback import duration_ticks, schedule
from transport_time import format_time, parse_time


class TransportMathTests(unittest.TestCase):
    def test_seek_retriggers_only_crossing_and_future_notes(self):
        track = Track(id=1, name='Piano', notes=[
            Note(1, 0, 480, 60), Note(2, 480, 960, 64),
            Note(3, 1440, 480, 67)])
        p = Project(tracks=[track])
        ev, end = schedule(p, 960)
        self.assertEqual(end, 1920)
        self.assertEqual(ev, [(960, 0, 1, 'program', 0, 0),
                              (960, 2, 1, 'on', 64, 95),
                              (1440, 1, 1, 'off', 64, 0),
                              (1440, 2, 1, 'on', 67, 95),
                              (1920, 1, 1, 'off', 67, 0)])

    def test_echo_duration_and_seek(self):
        track = Track(id=1, name='Piano', notes=[Note(1, 0, 100, 60)],
                      delay_division='1/4', delay_mix=100, delay_feedback=50)
        project = Project(tracks=[track])
        ev, total = schedule(project)
        self.assertEqual(duration_ticks(project), total)
        ev, total2 = schedule(project, 500)
        self.assertEqual(total, total2)
        self.assertTrue(any(e[0] == 500 and e[3] == 'on' for e in ev))
        self.assertTrue(any(e[0] == 580 and e[3] == 'off' for e in ev))
        self.assertTrue(all(e[0] >= 500 for e in ev))

    def test_display_and_typed_formats(self):
        self.assertEqual(format_time(0, 120), '00:00.00')
        self.assertEqual(format_time(960, 120), '00:01.00')
        self.assertEqual(format_time(960*3661, 120), '61:01.00')
        for s in ('90.5','1:30.50','1:30,5','0:01:30.5'):
            self.assertEqual(parse_time(s, 120), 86880)
        for s in ('', '1:60', '-2', 'NaN', '1e99', '1:60:00', '1:2.3.4'):
            with self.subTest(s=s), self.assertRaises(ValueError):
                parse_time(s, 120)
        self.assertEqual(parse_time('1:00', 60), 28800)


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt', 'Needs Tk display')
class TransportGuiTests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        from test_v05_regressions import FakeOutput
        self.a = Composer()
        self.a.audio.close()
        self.a.audio = FakeOutput()
        self.a.geometry('1350x774+0+0')
        self.a.update()
        self.a.project = Project(tracks=[Track(id=1, name='Piano', notes=[
            Note(1, 0, 480, 60), Note(2, 4800, 9600, 64),
            Note(3, 48000, 480, 67)])])
        self.a._sync_from_project()
        self.a.update()

    def tearDown(self):
        self.a.stop_play()
        self.a.sf_audio.close()
        self.a.destroy()

    def test_pause_resume_and_stop_preserve_position(self):
        a = self.a
        a._seek_to_tick(6000)
        a.start_play()
        a.update()
        time.sleep(.025)
        a.update()
        a._scroll_x('moveto', .04)
        a.update()
        before = (a.canvas.xview(), a.canvas.yview())
        a.toggle_play()
        tick = a.playhead_tick
        self.assertGreaterEqual(tick,6000)
        self.assertFalse(a.playing)
        self.assertEqual((a.canvas.xview(), a.canvas.yview()), before)
        self.assertEqual(a.time_var.get(), format_time(tick, 120))
        self.assertEqual(a.play_btn.cget('text'), 'Reproducir')
        time.sleep(.02)
        a.update()
        self.assertEqual(a.playhead_tick, tick)
        a.audio.messages.clear()
        a.toggle_play()
        time.sleep(.025)
        self.assertEqual(a.play_origin_tick, tick)
        self.assertTrue(any(m[0]&0xf0==0x90 and m[1]==64 for m in a.audio.messages))
        self.assertFalse(any(m[0]&0xf0==0x90 and m[1]==60 for m in a.audio.messages))
        a.stop_play()
        self.assertEqual(a.time_var.get(),'00:00.00')
        self.assertEqual(a.playhead_tick,0)
        self.assertEqual(a.canvas.xview()[0],0.0)

    def test_editable_clock_and_seek_while_running(self):
        a = self.a
        self.assertEqual(a.duration_var.get(), '/ 00:50.50')
        a._begin_time_edit()
        a.time_var.set('0:06.25')
        a._finish_time_edit()
        self.assertEqual(a.playhead_tick, 6000)
        a.start_play()
        a._begin_time_edit()
        a.time_var.set('0:07.5')
        a._refresh_clock()
        self.assertEqual(a.time_var.get(), '0:07.5')
        a._finish_time_edit()
        self.assertTrue(a.playing)
        self.assertEqual(a.play_origin_tick, 7200)
        a.pause_play()
        original = a.playhead_tick
        a._begin_time_edit()
        a.time_var.set('1:99')
        a._finish_time_edit()
        self.assertEqual(a.playhead_tick,original)
        self.assertIn('Tiempo no válido',a.status_var.get())
        a.tempo_var.set('60')
        a.update_tempo()
        self.assertEqual(a.duration_var.get(), '/ 01:41.00')
        self.assertEqual(a.time_var.get(),format_time(original,60))

    def test_ruler_note_and_duration(self):
        a = self.a
        a.ruler_click(SimpleNamespace(x=112))
        self.assertEqual(a.time_var.get(), '00:01.00')
        a.project.tracks[0].notes.pop()
        a._mark_dirty()
        a.redraw()
        self.assertEqual(a.duration_var.get(), '/ 00:15.00')
        self.assertGreaterEqual(int(a.zoom_scale.cget('length')),100)
        self.assertTrue(a.time_entry.winfo_ismapped())
        self.assertGreaterEqual(a.canvas.winfo_height(), 3 * a.row_h)
        self.assertFalse(a._transport_wrapped)
        from visual_theme import DARK, LIGHT
        for theme, colors in [('dark',DARK),('light',LIGHT)]:
            a.set_theme(theme)
            self.assertEqual(a.time_entry.cget('fg'),colors['text'])
            self.assertEqual(a.time_entry.cget('bg'),colors['panel'])

    def test_natural_completion_retains_end(self):
        a = self.a
        a.project.tracks[0].notes = [Note(1,0,20,60)]
        a.project.tracks[0].reverb = 0
        a._sync_from_project()
        a.start_play()
        time.sleep(.40)
        a.update()
        self.assertFalse(a.playing)
        self.assertEqual(a.playhead_tick,20)
        self.assertEqual(a.time_var.get(),format_time(20,120))
        a.toggle_play()
        self.assertEqual(a.play_origin_tick,0)
