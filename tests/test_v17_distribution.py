"""Source-level distribution regressions; real Windows builds are checked by CI."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from visual_theme import preferences_file, save_theme, load_theme

ROOT = Path(__file__).resolve().parents[1]

class DistributionTests(unittest.TestCase):
    def test_portable_preferences_local_and_persistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / 'portable.flag').touch()
            with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', str(base / 'DoMIDICOMP.exe')):
                self.assertEqual(preferences_file(), base / 'config' / 'preferences.json')
                save_theme('dark')
                self.assertEqual(load_theme(), 'dark')
                self.assertTrue(preferences_file().is_file())

    def test_installed_preferences_keep_old_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', str(base / 'DoMIDICOMP.exe')), patch.dict(os.environ, {'APPDATA': str(base / 'profile'), 'XDG_CONFIG_HOME': str(base / 'profile')}):
                self.assertEqual(preferences_file(), base / 'profile' / 'MIDI_Composer' / 'preferences.json')

    def test_installer_copies_only_local_files(self):
        s = (ROOT / 'build_tools/setup.iss').read_text()
        for token in ('PrivilegesRequired=lowest', 'WizardStyle=modern', 'Compression=lzma2/max', 'DefaultDirName={src}\\DoMIDICOMP', 'portable.flag', 'uninstall', 'desktopicon'):
            self.assertIn(token, s)
        for token in ('http:', 'https:', 'powershell', 'pip ', '[Code]'):
            self.assertNotIn(token, s)

    def test_audio_build_has_only_needed_codecs_and_no_network(self):
        s = (ROOT / 'build_tools/build_ffmpeg.sh').read_text()
        for token in ('--disable-everything', '--disable-network', '--disable-ffplay', '--disable-ffprobe', '--enable-encoder=pcm_s16le,libmp3lame,flac', '--enable-protocol=file,pipe'):
            self.assertIn(token, s)

    def test_windows_builder_enforces_size_and_tests_both_editions(self):
        s = (ROOT / 'build_tools/build_release.ps1').read_text(encoding='utf-8-sig')
        for token in ('--onedir', 'recursos', '1000000000', 'check-installed.json', 'check-portable-marker.json', 'Fuentes_FFmpeg_LAME.zip', 'release-report.json', 'SHA256SUMS.txt'):
            self.assertIn(token, s)
        self.assertNotIn('--onefile', s)
        self.assertIn('clean_offline_machine_verified=$false', s)

    def test_ci_builds_windows_and_uploads_artifacts(self):
        s = (ROOT / '.github/workflows/windows-release.yml').read_text()
        for token in ('workflow_dispatch:', 'windows-2022', 'build_ffmpeg.sh', 'build_release.ps1', 'actions/upload-artifact@v4'):
            self.assertIn(token, s)
