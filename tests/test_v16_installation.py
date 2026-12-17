import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import audio_export
import sf2_audio
import install_check

ROOT = Path(__file__).resolve().parents[1]

class InstallLayoutTests(unittest.TestCase):
    def test_root_is_clean_and_source_assets_are_available(self):
        self.assertEqual(list(ROOT.glob('*.py')), [])
        self.assertEqual(list(ROOT.glob('*.bat')), [])
        for name in ('app/app.py','app/assets/soundfonts/TimGM6mb.sf2','ejemplos/ejemplo.mcp','build_tools/build_release.ps1','build_tools/setup.iss'):
            self.assertTrue((ROOT/name).is_file(), name)
    def test_source_roots_include_installation_directory(self):
        self.assertIn(ROOT, sf2_audio._application_dirs())
        self.assertIn(ROOT/'app', sf2_audio._application_dirs())
    def test_frozen_local_runtime_preferred(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(sys, 'frozen', True, create=True), patch.object(sys,'executable',str(root/'DoMIDICOMP.exe')):
                self.assertEqual(sf2_audio._application_dirs()[0],root)
                ff = root/'runtime/ffmpeg/bin'/('ffmpeg.exe' if os.name=='nt' else 'ffmpeg')
                ff.parent.mkdir(parents=True); ff.touch()
                with patch.dict(os.environ, {'DOMIDICOMP_FFMPEG':''}):
                    self.assertEqual(audio_export.find_ffmpeg(),str(ff.resolve()))
                name='libfluidsynth-3.dll' if sys.platform=='win32' else 'libfluidsynth.so.3'
                dll=root/'runtime/fluidsynth/nested/bin'/name
                dll.parent.mkdir(parents=True);dll.touch()
                with patch.dict(os.environ, {'MIDI_COMPOSER_FLUIDSYNTH_DLL':''}):
                    self.assertEqual(next(sf2_audio._library_candidates()),str(dll))
    def test_wizard_is_offline_and_build_checks_before_publish(self):
        setup=(ROOT/'build_tools/setup.iss').read_text(encoding='utf-8-sig')
        worker=(ROOT/'build_tools/build_release.ps1').read_text(encoding='utf-8-sig')
        self.assertIn('PrivilegesRequired=lowest',setup)
        self.assertIn('WizardStyle=modern',setup)
        self.assertNotIn('Download',setup)
        self.assertNotIn('[Code]',setup)
        self.assertIn("'--onedir'",worker)
        self.assertLess(worker.index("--installation-check"),worker.index('Compress-Archive'))
    def test_install_check_reports_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(install_check,'check_installation',side_effect=RuntimeError('test error')):
            dest=Path(tmp)/'result.json'
            self.assertEqual(install_check.run_check(dest),1)
            self.assertIn('test error',dest.read_text())
    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Needs Tk display')
    def test_real_install_check_source_mode(self):
        if not audio_export.find_ffmpeg(): self.skipTest('FFmpeg unavailable')
        synth=sf2_audio.SoundFontSynth(enable_audio=False)
        try: synth.initialize()
        except sf2_audio.SoundFontError as e: self.skipTest(str(e))
        finally: synth.close()
        result=install_check.check_installation(require_local=False)
        self.assertEqual(result['formats'],['WAV','MP3','FLAC'])
        self.assertTrue(result['mixer_ok'])
        self.assertTrue(result['ok'])
