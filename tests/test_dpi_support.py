"""Pure tests for DPI-aware sizing and compact layout calculations."""
import unittest

from dpi_support import (
    calculate_window_fit,
    configure_windows_dpi_compatibility,
    mixer_heights,
)


class DpiWindowFitTests(unittest.TestCase):
    def test_1080p_125_percent_uses_virtual_work_area(self):
        # Windows exposes an approximately 1536x864 desktop to a DPI-unaware
        # process on a 1920x1080 monitor at 125%; taskbar is excluded here.
        fit = calculate_window_fit(1536, 864, work_area=(0, 0, 1536, 832))
        self.assertTrue(fit.compact)
        self.assertEqual((fit.width, fit.height), (1350, 774))
        self.assertGreaterEqual(fit.x, 0)
        self.assertGreaterEqual(fit.y, 0)
        self.assertLessEqual(fit.x + fit.width + 16, 1536)
        self.assertLessEqual(fit.y + fit.height + 30, 832)

    def test_1080p_100_percent_keeps_normal_density(self):
        fit = calculate_window_fit(1920, 1080, work_area=(0, 0, 1920, 1040))
        self.assertFalse(fit.compact)
        self.assertEqual(fit.width, 1350)
        self.assertEqual(fit.height, 860)
        self.assertLessEqual(fit.x + fit.width + 16, 1920)
        self.assertLessEqual(fit.y + fit.height + 30, 1040)

    def test_small_effective_desktop_fits_and_uses_compact_density(self):
        fit = calculate_window_fit(1280, 720, work_area=(0, 0, 1280, 688))
        self.assertTrue(fit.compact)
        self.assertLessEqual(fit.width, 1280)
        self.assertLessEqual(fit.width + fit.x + 16, 1280)
        self.assertLessEqual(fit.height + fit.y + 30, 688)
        self.assertGreaterEqual(fit.min_width, 480)
        self.assertGreaterEqual(fit.min_height, 340)

    def test_fallback_without_work_area_is_safe(self):
        fit = calculate_window_fit(1536, 864)
        self.assertTrue(fit.compact)
        self.assertLessEqual(fit.width, 1536)
        self.assertLessEqual(fit.height, 864)
        self.assertGreaterEqual(fit.width, fit.min_width)
        self.assertGreaterEqual(fit.height, fit.min_height)

    def test_mixer_sizes_scale_with_available_height(self):
        small = mixer_heights(636)
        medium = mixer_heights(774)
        large = mixer_heights(860)
        for default, min_mixer, min_editor in (small, medium, large):
            self.assertGreater(default, min_mixer)
            self.assertGreater(default, min_editor)
            self.assertGreaterEqual(min_mixer, 96)
            self.assertGreaterEqual(min_editor, 72)
        self.assertLessEqual(small[0], medium[0])
        self.assertLessEqual(medium[0], large[0])

    def test_optional_manifest_uses_the_correct_windows_settings_namespaces(self):
        from pathlib import Path
        import xml.etree.ElementTree as ET
        manifest_path = Path(__file__).resolve().parents[1] / "build_tools/midi_composer.manifest"
        root = ET.parse(manifest_path).getroot()
        ns2005 = "http://schemas.microsoft.com/SMI/2005/WindowsSettings"
        ns2017 = "http://schemas.microsoft.com/SMI/2017/WindowsSettings"
        dpi_aware = root.find(f".//{{{ns2005}}}dpiAware")
        gdi_scaling = root.find(f".//{{{ns2017}}}gdiScaling")
        self.assertIsNotNone(dpi_aware)
        self.assertEqual(dpi_aware.text, "false")
        self.assertIsNotNone(gdi_scaling)
        self.assertEqual(gdi_scaling.text, "true")

    def test_exe_builder_uses_pyinstaller_default_manifest(self):
        from pathlib import Path
        script = (Path(__file__).resolve().parents[1] / "build_tools/build_release.ps1").read_text(encoding="utf-8-sig")
        command = next(line for line in script.splitlines() if "'PyInstaller'" in line and "--onedir" in line)
        self.assertIn("--clean", command)
        self.assertIn("--onedir", command)
        self.assertNotIn("--manifest", command.lower())

    def test_dpi_mode_setup_is_safe_off_windows(self):
        # In the Linux test environment this should be a no-op; on Windows
        # the function deliberately returns the actual mode/status instead.
        import os
        if os.name != "nt":
            self.assertEqual(configure_windows_dpi_compatibility(), "native")


class DpiResponsiveGuiTests(unittest.TestCase):
    def _make_app(self, work_area):
        from unittest.mock import patch
        import app
        patcher = patch.object(app, "get_primary_work_area", return_value=work_area)
        patcher.start()
        self.addCleanup(patcher.stop)
        root = app.Composer()
        self.addCleanup(root.destroy)
        root.update_idletasks()
        root.update()
        return root

    def test_1080p_125_layout_keeps_mixer_strip_fully_visible(self):
        root = self._make_app((0, 0, 1536, 832))
        self.assertTrue(root.compact_layout)
        self.assertTrue(root.mixer_visible)
        self.assertEqual((root.winfo_width(), root.winfo_height()), (1350, 774))
        outer = root.mixer_panel.inner.winfo_children()[0]
        self.assertGreaterEqual(root.mixer_panel.canvas.winfo_height(), outer.winfo_height())
        self.assertLessEqual(outer.winfo_height(), 274)
        self.assertGreater(root.editor_frame.winfo_height(), 90)
        # v0.11 retains the combined toolbar and enlarges the original editor symbols.
        self.assertEqual(root.scale_bar, root.tracks_bar)
        self.assertEqual(root.mode_buttons[0].master, root.modes_frame)
        self.assertEqual(root.mixer_panel.nav_bar.winfo_manager(), "pack")
        self.assertTrue(root._toolbar_compact_active)
        self.assertLessEqual(root.tracks_bar.winfo_reqwidth(), root.tracks_bar.winfo_width())
        self.assertGreater(root.adjust_note_button.winfo_width(), 10)
        self.assertGreater(root.adjust_track_button.winfo_width(), 10)
        self.assertLessEqual(
            root.adjust_track_button.winfo_x() + root.adjust_track_button.winfo_width(),
            root.tracks_bar.winfo_width())

    def test_wide_window_restores_full_toolbar_captions(self):
        root = self._make_app((0, 0, 1536, 832))
        root.geometry("1650x928+0+0")
        root.update_idletasks()
        root.update()
        self.assertEqual(root._toolbar_compact_active, "wide")
        self.assertEqual(root.duration_label.cget("text"), "Duración:")
        self.assertEqual(root.snap_check.cget("text"), "Ajustar escala")
        self.assertEqual(root.adjust_note_button.cget("text"), "♫ Nota")

    def test_very_short_desktop_starts_with_dock_collapsed(self):
        root = self._make_app((0, 0, 1024, 540))
        self.assertTrue(root.compact_layout)
        self.assertFalse(root.mixer_visible)
        self.assertEqual(root.mixer_panel.winfo_manager(), "")
        self.assertIn("MOSTRAR", root.mixer_button.cget("text"))
        self.assertEqual(root.shortcuts_label.cget("text"), "Ctrl+0 ajustar")

    def test_ctrl0_reflows_and_auto_docks_for_display_changes(self):
        from unittest.mock import patch
        root = self._make_app((0, 0, 1536, 832))
        root.winfo_screenwidth = lambda: 1024
        root.winfo_screenheight = lambda: 576
        with patch("app.get_primary_work_area", return_value=(0, 0, 1024, 540)):
            root.fit_window_to_screen()
            root.update_idletasks()
            root.update()
        self.assertFalse(root.mixer_visible)
        self.assertTrue(root.narrow_layout)
        self.assertEqual(root.shortcuts_label.cget("text"), "Ctrl+0 ajustar")

        root.winfo_screenwidth = lambda: 1536
        root.winfo_screenheight = lambda: 864
        with patch("app.get_primary_work_area", return_value=(0, 0, 1536, 832)):
            root.fit_window_to_screen()
            root.update_idletasks()
            root.update()
        self.assertTrue(root.mixer_visible)
        self.assertFalse(root.narrow_layout)
        self.assertIn("Ctrl+S guardar", root.shortcuts_label.cget("text"))


if __name__ == "__main__":
    unittest.main()
