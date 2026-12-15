import os
import struct
import tempfile
import unittest
from pathlib import Path

from midi_core import (Project, Note, Track, PPQ, chunk, midi_track_write,
                       export_midi, import_midi)


class TrackVisibilityTests(unittest.TestCase):
    def test_preserve_empty_and_named_tracks_in_import(self):
        # Conductor, one musical track, a program-only track, one empty track.
        conductor = midi_track_write([(0, 0, b'\xff\x03\x09Conductor')])
        melody = midi_track_write([(0, 0, b'\xff\x03\x06Melody'),
                                   (0, 1, bytes([0xC0, 0])),
                                   (0, 2, bytes([0x90, 60, 90])),
                                   (PPQ, 1, bytes([0x80, 60, 0]))])
        mute = midi_track_write([(0, 0, b'\xff\x03\x04Bass'),
                                 (0, 1, bytes([0xC1, 32]))])
        empty = midi_track_write([(0, 0, b'\xff\x03\x05Empty')])
        head = chunk(b'MThd', struct.pack('>HHH', 1, 4, PPQ))
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/'four.mid'
            f.write_bytes(head + conductor + melody + mute + empty)
            p = import_midi(str(f))
        self.assertEqual(len(p.tracks), 4)
        self.assertEqual([t.name for t in p.tracks],
                         ['Conductor', 'Melody', 'Bass', 'Empty'])
        self.assertEqual([len(t.notes) for t in p.tracks], [0, 1, 0, 0])

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'No graphical Tk display')
    def test_docked_mixer_populates_and_toggles(self):
        from app import Composer
        app = Composer()
        try:
            app.update()
            self.assertEqual(len(app.workspace.panes()), 2)
            self.assertEqual(len(app.mixer_panel._strip_widgets), 1)
            self.assertEqual(app.mixer_panel.master, app.workspace)
            app.project.tracks.append(Track(id=2, name='Pista 2', channel=1))
            app.project.tracks.append(Track(id=3, name='Pista 3', channel=2))
            app._sync_from_project()
            self.assertEqual(len(app.mixer_panel._strip_widgets), 3)
            app.toggle_mixer()
            self.assertEqual(len(app.workspace.panes()), 1)
            app.toggle_mixer()
            self.assertEqual(len(app.workspace.panes()), 2)
            self.assertEqual(len(app.mixer_panel._strip_widgets), 3)
            app.active_track_id = 2
            app._update_tracks()
            app.mixer_panel.focus_track(3)
            self.assertEqual(app.active_track_id, 3)
        finally:
            app.audio.close()
            app.sf_audio.close()
            app.destroy()


if __name__ == '__main__':
    unittest.main()
