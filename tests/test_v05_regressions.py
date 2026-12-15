"""Regressions for the user's 0.4 mixer scroll / silence / slow UI reports."""
import os
import time
import unittest

from midi_core import Note, Project, Track
from routing import is_audible, plan_windows_channels, system_channel_controls


class RoutingTests(unittest.TestCase):
    def sample(self):
        return [
            Track(id=1, name='1', channel=0, volume=100, notes=[Note(1, 0, 180, 60)]),
            Track(id=2, name='2', channel=0, volume=30, notes=[Note(2, 0, 180, 65)]),
        ]

    def test_clashing_source_channels_are_reassigned_before_playback(self):
        tracks = self.sample()
        channels, shared = plan_windows_channels(tracks)
        self.assertNotEqual(channels[1], channels[2])
        self.assertEqual(shared, set())
        self.assertEqual([t.channel for t in tracks], [0, 0])  # non-destructive

    def test_solo_is_track_not_channel_and_has_audible_controller(self):
        tracks = self.sample()
        tracks[0].solo = True
        channels, shared = plan_windows_channels(tracks)
        self.assertTrue(is_audible(tracks[0], tracks))
        self.assertFalse(is_audible(tracks[1], tracks))
        controls = system_channel_controls(tracks, channels)
        self.assertEqual(controls[channels[1]][0], 100)
        self.assertEqual(controls[channels[2]][0], 0)

    def test_overflow_same_channel_does_not_mutate_solo_volume(self):
        tracks = [Track(id=i+1, name=f'P{i}', channel=0, volume=40+i,
                        notes=[Note(i+1, 0, 80, 60)]) for i in range(18)]
        channels, shared = plan_windows_channels(tracks)
        self.assertTrue(shared)
        tracks[0].solo = True
        controls = system_channel_controls(tracks, channels)
        self.assertEqual(controls[channels[1]][0], tracks[0].volume)

    def test_silent_conductor_track_is_not_assigned_a_play_channel(self):
        tracks = [Track(id=1, name='Conductor', notes=[]),
                  Track(id=2, name='Music', notes=[Note(1,0,100,60)])]
        channels, shared = plan_windows_channels(tracks)
        self.assertEqual(list(channels), [2])


class FakeOutput:
    def __init__(self):
        self.handle = 1234
        self.error = None
        self.messages = []

    def send(self, *args):
        self.messages.append(tuple(args))

    def all_off(self):
        pass

    def close(self):
        pass


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'Needs graphical display')
class GraphicAndPlaybackTests(unittest.TestCase):
    def make_app(self):
        from app import Composer
        app = Composer()
        app.audio.close()
        app.audio = FakeOutput()
        app.update()
        return app

    def test_arrow_and_thumb_can_reach_last_of_24_tracks(self):
        app = self.make_app()
        try:
            app.project.tracks = [Track(id=i+1, name=f'Pista {i+1}', channel=i%15,
                                        notes=[Note(i+1,0,80,60)]) for i in range(24)]
            app._sync_from_project()
            app.update()
            mixer = app.mixer_panel
            self.assertEqual(len(mixer._strip_widgets), 24)
            self.assertTrue(mixer.nav_bar.winfo_ismapped())
            self.assertLess(mixer.canvas.xview()[0], 0.01)
            mixer.scroll_tracks(1)
            self.assertGreater(mixer.canvas.xview()[0], 0)
            mixer._xscroll('moveto', 1)
            self.assertAlmostEqual(mixer.canvas.xview()[1], 1.0)
            self.assertIn('24', mixer.range_label.cget('text'))
            mixer.focus_track(24)
            self.assertEqual(app.active_track_id,24)
            self.assertAlmostEqual(mixer.canvas.xview()[1],1.0) # no reset on focus
        finally:
            app.on_exit = lambda: None
            app.stop_play(); app.sf_audio.close(); app.destroy()

    def test_grid_objects_remain_while_notes_are_edited(self):
        app = self.make_app()
        try:
            a = app.canvas.find_all()[0]
            app.project.tracks[0].notes.append(Note(1,0,480,60))
            app.redraw()
            self.assertEqual(a, app.canvas.find_all()[0])
            note_count = len(app.canvas.find_withtag('note'))
            self.assertGreater(note_count, 0)
            app.project.tracks[0].notes[0].pitch = 62
            app.redraw()
            self.assertEqual(a, app.canvas.find_all()[0])
            self.assertEqual(note_count, len(app.canvas.find_withtag('note')))
        finally:
            app.stop_play(); app.sf_audio.close(); app.destroy()

    def test_playback_solo_of_same_source_channel_audible(self):
        app = self.make_app()
        try:
            app.project = Project(tracks=[
                Track(id=1, name='A', channel=0, notes=[Note(1,0,80,60)]),
                Track(id=2, name='B', channel=0, notes=[Note(2,0,80,65)], solo=True)])
            app.active_track_id = 1
            app._sync_from_project()
            app.start_play()
            time.sleep(.10)  # timing thread runs without relying on tkinter.update()
            events = app.audio.messages
            on_pitches = [m[1] for m in events if (m[0]&0xf0)==0x90]
            self.assertIn(65, on_pitches)
            self.assertNotIn(60, on_pitches)
        finally:
            app.stop_play(); app.sf_audio.close(); app.destroy()


if __name__ == '__main__':
    unittest.main()
