"""Tests for per-track Smart Scale, Smart View and note correction."""
import os
import tempfile
import unittest
from pathlib import Path

from midi_core import Note, Track, Project, save_project, load_project
from music_scales import (PITCH_CLASSES, SCALE_NAMES, allowed_pitch_classes,
                          is_pitch_in_scale, snap_pitch)


class ScaleMathTests(unittest.TestCase):
    def test_major_scale_pitch_classes(self):
        self.assertEqual(allowed_pitch_classes(0, "Major"), frozenset({0, 2, 4, 5, 7, 9, 11}))

    def test_minor_pentatonic_and_root_transposition(self):
        self.assertEqual(allowed_pitch_classes(9, "Minor Pentatonic"),
                         frozenset({9, 0, 2, 4, 7}))

    def test_snap_pitch_nearest_and_downward_tie_break(self):
        self.assertEqual(snap_pitch(61, 0, "Major"), 60)
        self.assertEqual(snap_pitch(63, 0, "Major"), 62)
        self.assertEqual(snap_pitch(60, 0, "Major"), 60)

    def test_snap_respects_midi_boundaries(self):
        self.assertEqual(snap_pitch(0, 1, "Major", minimum=0, maximum=127), 0)
        self.assertEqual(snap_pitch(127, 1, "Major", minimum=0, maximum=127), 126)

    def test_scale_api_rejects_unknown_values(self):
        with self.assertRaises(ValueError):
            allowed_pitch_classes(12, "Major")
        with self.assertRaises(ValueError):
            allowed_pitch_classes(0, "Made Up")
        self.assertIn("Major", SCALE_NAMES)
        self.assertEqual(PITCH_CLASSES[9], "A")


class SmartScaleProjectTests(unittest.TestCase):
    def test_per_track_scale_settings_roundtrip(self):
        project = Project(tracks=[
            Track(id=1, name="Piano", scale_root=2, scale_type="Dorian",
                  smart_view=True, snap_to_scale=True,
                  notes=[Note(id=1, start=0, length=240, pitch=61)]),
            Track(id=2, name="Bass", scale_root=9, scale_type="Minor Pentatonic",
                  smart_view=True, snap_to_scale=False),
        ])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scale.mcp"
            save_project(str(path), project)
            restored = load_project(str(path))
        self.assertEqual(restored.to_dict(), project.to_dict())

    def test_legacy_project_gets_chromatic_defaults(self):
        raw = {"bpm": 120, "numerator": 4, "denominator": 4,
               "tracks": [{"id": 1, "name": "Old", "notes": []}]}
        project = Project.from_dict(raw)
        track = project.tracks[0]
        self.assertEqual(track.scale_root, 0)
        self.assertEqual(track.scale_type, "Chromatic")
        self.assertFalse(track.smart_view)
        self.assertFalse(track.snap_to_scale)

    def test_invalid_scale_config_rejected(self):
        raw = {"tracks": [{"id": 1, "name": "Bad", "scale_root": 0,
                           "scale_type": "Not a scale", "notes": []}]}
        with self.assertRaises(ValueError):
            Project.from_dict(raw)


@unittest.skipUnless(os.environ.get("DISPLAY") or os.name == "nt", "Needs graphical display")
class SmartScaleGuiTests(unittest.TestCase):
    def make_app(self):
        from app import Composer
        app = Composer()
        app.update()
        return app

    def close_app(self, app):
        try:
            app.stop_play()
            app.audio.close()
            app.sf_audio.close()
        finally:
            app.destroy()

    def test_track_scale_controls_and_snap_are_independent(self):
        app = self.make_app()
        try:
            first = app.track()
            first.scale_root = 0
            first.scale_type = "Major"
            first.smart_view = True
            first.snap_to_scale = True
            app.add_track(program=24, name="Guitarra")
            second = app.track()
            self.assertEqual((second.scale_type, second.smart_view, second.snap_to_scale),
                             ("Chromatic", False, False))
            app.scale_root_var.set("D")
            app.scale_type_var.set("Dórica")
            app.smart_view_var.set(True)
            app.snap_to_scale_var.set(True)
            app._on_scale_control_changed()
            self.assertEqual((second.scale_root, second.scale_type, second.smart_view,
                              second.snap_to_scale), (2, "Dorian", True, True))
            self.assertEqual((first.scale_root, first.scale_type, first.smart_view,
                              first.snap_to_scale), (0, "Major", True, True))
            self.assertEqual(app._snap_track_pitch(second, 61), 60)  # tie between C and D resolves downward
            app.redraw()
        finally:
            self.close_app(app)

    def test_apply_scale_to_selected_note_and_whole_track(self):
        app = self.make_app()
        try:
            track = app.track()
            track.scale_root = 0
            track.scale_type = "Major"
            track.notes = [Note(id=1, start=0, length=120, pitch=61),
                           Note(id=2, start=120, length=120, pitch=66)]
            app.selected_note_id = 1
            app.apply_selected_note_scale()
            self.assertEqual(track.notes[0].pitch, 60)
            app.apply_track_scale()
            self.assertTrue(all(is_pitch_in_scale(n.pitch, 0, "Major") for n in track.notes))
        finally:
            self.close_app(app)


if __name__ == "__main__":
    unittest.main()
