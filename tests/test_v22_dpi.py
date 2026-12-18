"""Regression coverage for native physical pixels at fractional Windows DPI."""
import ctypes
import os
import tkinter as tk
from tkinter import font
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

from dpi_support import (_request_windows_dpi, configure_tk_pixel_scaling,
                         DESIGN_TK_SCALING, calculate_window_fit)


class NativeDpiTests(unittest.TestCase):
    def test_prefer_per_monitor_v2(self):
        process = Mock(return_value=1)
        thread = Mock(return_value=1)
        user32 = SimpleNamespace(SetProcessDpiAwarenessContext=process,
                                 SetThreadDpiAwarenessContext=thread)
        self.assertEqual(_request_windows_dpi(user32), 'per-monitor-v2')
        self.assertEqual(process.call_args.args[0].value, ctypes.c_void_p(-4).value)
        thread.assert_not_called()

    def test_existing_process_context_uses_ui_thread(self):
        process = Mock(return_value=0)
        thread = Mock(return_value=ctypes.c_void_p(-1).value)
        user32 = SimpleNamespace(SetProcessDpiAwarenessContext=process,
                                 SetThreadDpiAwarenessContext=thread)
        with patch.object(ctypes, 'get_last_error', return_value=5, create=True):
            self.assertEqual(_request_windows_dpi(user32), 'per-monitor-v2-thread')
        self.assertEqual(process.call_count, 1)
        self.assertEqual(thread.call_args.args[0].value, ctypes.c_void_p(-4).value)

    def test_older_context_fallback(self):
        process = Mock(side_effect=[0, 1])
        with patch.object(ctypes, 'get_last_error', return_value=87, create=True):
            self.assertEqual(_request_windows_dpi(SimpleNamespace(
                SetProcessDpiAwarenessContext=process)), 'per-monitor')
        self.assertEqual(process.call_args.args[0].value, ctypes.c_void_p(-3).value)

    def test_legacy_api_fallback(self):
        legacy=Mock(return_value=1)
        with patch.object(ctypes, 'WinDLL', side_effect=OSError, create=True):
            self.assertEqual(_request_windows_dpi(SimpleNamespace(
                SetProcessDPIAware=legacy)), 'system-aware-legacy')
        legacy.assert_called_once_with()

    def test_1080p_physical_work_area_does_not_depend_on_dpi(self):
        for dpi, height in ((96,1040),(120,1030),(144,1020)):
            with self.subTest(dpi=dpi):
                fit=calculate_window_fit(1920,1080,work_area=(0,0,1920,height))
                self.assertEqual((fit.screen_width,fit.screen_height),(1920,1080))
                self.assertEqual((fit.width,fit.height),(1350,860))
                self.assertFalse(fit.compact)


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'Needs Tk display')
class DpiPixelLayoutTests(unittest.TestCase):
    def _measure(self, dpi):
        # Simulate the incoming Tk point scale from Windows before constructing
        # any controls, while the DPI-aware client keeps physical coordinates.
        import app
        def incoming_scale(root, mode):
            root.tk.call('tk','scaling', dpi / 72.0)
            return configure_tk_pixel_scaling(root,mode)

        with patch('app.configure_windows_dpi_compatibility',return_value='per-monitor-v2'), \
             patch('app.configure_tk_pixel_scaling',side_effect=incoming_scale), \
             patch('app.get_primary_work_area',return_value=(0,0,1920,1030)):
            root=app.Composer()
        try:
            root.geometry('1920x1000+0+0')
            root.update()
            root.update()
            self.assertAlmostEqual(root.ui_scaling,DESIGN_TK_SCALING,delta=.03)
            self.assertEqual(root._large_accessory_scale(),1)
            self.assertEqual(root._pixel('moon',1).width(),48)
            self.assertEqual(root.mixer_panel._strip_widgets[1].winfo_width(),204)
            self.assertGreaterEqual(root.canvas.winfo_height(),300)
            self.assertLessEqual(root.mixer_panel.winfo_height(),333)
            self.assertGreaterEqual(root.mixer_panel.canvas.winfo_height(),
                                    root.mixer_panel._strip_widgets[1].winfo_height())
            self.assertFalse(root._transport_wrapped)
            self.assertFalse(root._track_wrapped)
            self.assertEqual(root.theme_button.winfo_width(),82)
            self.assertLessEqual(root.transport_frame.winfo_height(),84)
            sizes = (root.header_frame.winfo_height(),root.transport_frame.winfo_height(),
                     root.instrument_pane.winfo_height(),root.tracks_bar.winfo_height(),
                     root.canvas.winfo_height(),root.mixer_panel.winfo_height(),
                     root.mode_buttons[0].winfo_width(),root.mode_buttons[0].winfo_height(),
                     root.moon_button.winfo_width(),root.moon_button.winfo_height(),
                     font.Font(root,font=root.create_track_button.cget('font')).metrics('linespace'))
            # Existing splitter and controls remain functional after scaling.
            root.toggle_mixer();root.update()
            self.assertGreater(root.canvas.winfo_height(),sizes[4])
            root.toggle_mixer();root.update()
            root.mode_buttons[1].invoke()
            self.assertEqual(root.mode.get(),'roll')
            return sizes
        finally:
            root.on_exit()

    def test_100_125_150_percent_keep_same_layout(self):
        baseline=self._measure(96)
        for dpi in (120,144):
            with self.subTest(dpi=dpi):
                self.assertEqual(self._measure(dpi),baseline)
