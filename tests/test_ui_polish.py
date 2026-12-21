"""Regression tests for the v0.11 icon refresh."""
from pathlib import Path
import unittest


class VisualAssetBuildTests(unittest.TestCase):
    def test_original_editor_symbols_are_bundled(self):
        base = Path(__file__).resolve().parents[1] / "app"
        mario = base / "assets" / "mario_paint_icon.png"
        piano = base / "assets" / "piano_roll_icon.png"
        self.assertTrue(mario.is_file())
        self.assertTrue(piano.is_file())
        self.assertGreater(mario.stat().st_size, 100)
        self.assertGreater(piano.stat().st_size, 100)

    def test_pyinstaller_includes_complete_assets_folder(self):
        script = (Path(__file__).resolve().parents[1] / "build_tools/build_release.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("'--add-data', \"$assetsDir;assets\"", script)
        self.assertIn('Resolve-Path -LiteralPath', script)

    def test_action_and_instrument_icons_are_bundled(self):
        base = Path(__file__).resolve().parents[1] / "app/assets"
        actions = ("new_project.png", "open_file.png", "save_project.png", "export_midi.png")
        self.assertTrue(all((base / name).is_file() for name in actions))
        instrument_dir = base / "instruments"
        self.assertGreaterEqual(len(list(instrument_dir.glob("*.png"))), 13)

    def test_mario_icon_is_square_and_source_is_retained(self):
        from PIL import Image
        base = Path(__file__).resolve().parents[1] / "app/assets"
        with Image.open(base / "mario_paint_icon.png") as icon_file, \
             Image.open(base / "mario_paint_source.png") as source_file:
            icon = icon_file.copy()
            source = source_file.copy()
        self.assertEqual(icon.size, (48, 48))
        self.assertEqual(source.size, (320, 320))
        expected = source.resize((48, 48), Image.Resampling.NEAREST)
        from PIL import ImageChops
        self.assertIsNone(ImageChops.difference(icon, expected).getbbox())


class VisualRefinementGuiTests(unittest.TestCase):
    def setUp(self):
        import app
        self.root = app.Composer()
        self.root.update_idletasks()
        self.root.update()

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    @staticmethod
    def _font_size(widget):
        font_value = widget.cget("font")
        if isinstance(font_value, tuple):
            return int(font_value[-1])
        return int(str(font_value).split()[-1])

    def test_reference_editor_icons_are_loaded_and_visible(self):
        self.assertIn("simple", self.root._ui_icon_refs)
        self.assertIn("roll", self.root._ui_icon_refs)
        # On narrow windows the transport uses the exact original 32 px
        # sprites to make room for the clock and zoom; otherwise exact 2x.
        size = 32 if self.root._transport_dense else 64
        self.assertEqual(self.root._ui_icon_refs["simple"].width(), size)
        self.assertEqual(self.root._ui_icon_refs["roll"].height(), size)
        self.assertTrue(self.root.mode_buttons[0].cget("image"))
        self.assertTrue(self.root.mode_buttons[1].cget("image"))

    def test_track_create_delete_labels_and_buttons_are_larger(self):
        for button, label in ((self.root.create_track_button,'Crear pista'),(self.root.delete_track_button,'Eliminar pista')):
            self.assertEqual(button.cget('text'),label)
            self.assertGreaterEqual(self._font_size(button),10)
            self.assertTrue(button.cget('image'))
            self.assertGreater(button.winfo_width(),70)
            self.assertGreater(button.winfo_height(),24)

    def test_smart_scale_action_buttons_use_white_text_in_both_themes(self):
        self.assertEqual(self.root.adjust_note_button.cget("fg"), "#ffffff")
        self.assertEqual(self.root.adjust_track_button.cget("fg"), "#ffffff")
        self.root.theme_name = "dark"
        self.root._apply_theme(persist=False)
        self.root.update_idletasks()
        self.assertEqual(self.root.adjust_note_button.cget("fg"), "#ffffff")
        self.assertEqual(self.root.adjust_track_button.cget("fg"), "#ffffff")
        self.assertEqual(self.root.create_track_button.cget("fg"), "#ffffff")
        self.assertEqual(self.root.delete_track_button.cget("fg"), "#ffffff")

    def test_instrument_buttons_use_flat_color_images(self):
        self.assertTrue(self.root.preset_buttons)
        self.assertEqual(len(self.root._instrument_icon_refs), 16)
        for button, _program in self.root.preset_buttons:
            self.assertTrue(button.cget("image"))
            self.assertGreaterEqual(self._font_size(button), 9)

    def test_top_action_buttons_use_reference_symbols_and_labels(self):
        expected = (['Nuevo','Abrir','Guardar','Exportar'] if self.root._header_layout_mode == 'micro' else
                    ['','','',''] if self.root._header_layout_mode in ('icons','tiny') else
                    ['Nuevo proyecto','Abrir archivo','Guardar proyecto','Exportar'])
        self.assertEqual([button.cget('text') for button in self.root._action_buttons], expected)
        self.assertEqual(len(self.root._action_icon_refs), 4)
        self.assertTrue(all(button.cget("image") for button in self.root._action_buttons))


if __name__ == "__main__":
    unittest.main()
