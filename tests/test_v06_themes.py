"""Regression tests for contrast, live theme switching, user prefs and faders."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from midi_core import Note, Track
from visual_theme import ColorSlider, DARK, LIGHT, load_theme, save_theme


class ThemePreferencesTests(unittest.TestCase):
    def test_theme_round_trip_and_invalid_value(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'theme.json'
            with patch('visual_theme.preferences_file', return_value=path):
                self.assertEqual(load_theme(), 'light')
                save_theme('dark')
                self.assertEqual(load_theme(), 'dark')
                save_theme('light')
                self.assertEqual(load_theme(), 'light')
                path.write_text('{not valid json', encoding='utf-8')
                self.assertEqual(load_theme(), 'light')
                with self.assertRaises(ValueError):
                    save_theme('neon')


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'Needs graphical display')
class ThemeGuiTests(unittest.TestCase):
    def make_app(self):
        from app import Composer
        app = Composer()
        app.update()
        return app

    def close_app(self, app):
        app.stop_play()
        app.audio.close()
        app.sf_audio.close()
        app.destroy()

    def test_switch_preserves_project_and_editor(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch('visual_theme.preferences_file', return_value=Path(folder)/'prefs.json'):
                app = self.make_app()
                try:
                    app.project.tracks[0].notes.append(Note(id=1,start=0,length=240,pitch=60))
                    app.project.tracks.append(Track(id=2,name='Pista dos',program=12))
                    app._sync_from_project()
                    original = app.project.to_dict()
                    self.assertEqual(app.theme_name, 'light')
                    app.toggle_theme()
                    app.update()
                    self.assertEqual(app.theme_name,'dark')
                    self.assertEqual(app.cget('bg'), DARK['background'])
                    self.assertEqual(app.canvas.cget('bg'), DARK['panel'])
                    self.assertIn('OSCURO',app.theme_button.cget('text'))
                    self.assertEqual(app.project.to_dict(), original)
                    self.assertEqual(len(app.mixer_panel._strip_widgets),2)
                    app.change_mode()
                    app.mixer_panel.refresh()
                    self.assertTrue(all(sl.theme == 'dark' for sl in app.mixer_panel._sliders))
                    app.toggle_theme()
                    app.update()
                    self.assertEqual(app.cget('bg'), LIGHT['background'])
                    self.assertEqual(app.project.to_dict(), original)
                    self.assertEqual(load_theme(), 'light')
                finally:
                    self.close_app(app)

    def test_independent_colored_fader_changes_track_value(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch('visual_theme.preferences_file', return_value=Path(folder)/'prefs.json'):
                app = self.make_app()
                try:
                    mixer = app.mixer_panel
                    self.assertEqual(len(mixer._sliders),5)
                    by_name = {sl.field:sl for sl in mixer._sliders}
                    self.assertEqual(set(by_name),
                                     {'volume','pan','reverb','delay_mix','delay_feedback'})
                    vol = by_name['volume']
                    vol.on_start()
                    vol.set_value(74,notify=True)
                    vol.on_end()
                    self.assertEqual(app.project.tracks[0].volume,74)
                    rev = by_name['reverb']
                    rev.on_start()
                    rev.set_value(66,notify=True)
                    rev.on_end()
                    self.assertEqual(app.project.tracks[0].reverb,66)
                    self.assertEqual(app.project.tracks[0].pan,64)
                    app.toggle_theme()
                    self.assertEqual(vol.theme, 'dark')
                    from visual_theme import strip_palette
                    self.assertEqual(vol.cget('bg'), strip_palette(app.project.tracks[0].color,'dark')['base'])
                    app.toggle_theme()
                    self.assertEqual(vol.theme, 'light')
                finally:
                    self.close_app(app)


if __name__ == '__main__':
    unittest.main()
