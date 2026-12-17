"""Regression tests for the mixed v0.18 theme / v0.20 mixer installation."""
import os
import unittest
from unittest.mock import patch, Mock

from install_check import check_interface
from visual_theme import strip_palette


class MixerStartupTests(unittest.TestCase):
    def test_incomplete_theme_fails_before_creating_window(self):
        def old_palette(color, theme):
            palette = strip_palette(color, theme)
            if theme == 'dark':
                del palette['head_text']
            return palette

        window = Mock()
        with patch('visual_theme.strip_palette', old_palette):
            with self.assertRaisesRegex(RuntimeError, r'app/visual_theme\.py.*head_text'):
                check_interface(window)
        window.assert_not_called()

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'Needs Tk display')
    def test_real_startup_does_not_save_test_theme(self):
        from app import Composer
        with patch('app.save_theme') as save:
            check_interface(Composer)
            save.assert_not_called()
