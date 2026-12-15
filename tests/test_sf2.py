import json
import shutil
import tempfile
import unittest
from pathlib import Path
from midi_core import Project, Track, Note, load_project, save_project
from sf2_audio import SoundFontSynth, SoundFontError
from sf2_reader import read_presets


class SoundFontTests(unittest.TestCase):
    def test_soundfont_assignment_project_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            font_dir = folder / 'soundfonts'
            font_dir.mkdir()
            fake_font = font_dir / 'Piano Special.sf2'
            fake_font.write_bytes(b'fake')
            project = Project(tracks=[
                Track(id=1, name='Piano', program=0, soundfont_path=str(fake_font),
                      sf2_bank=3, sf2_preset=4, notes=[Note(1,0,480,60)]),
                Track(id=2, name='Guitarra', program=24, channel=1,
                      soundfont_path=str(fake_font), sf2_bank=0, sf2_preset=24),
            ])
            project_path = folder / 'test.mcp'
            save_project(str(project_path), project)
            stored = json.loads(project_path.read_text(encoding='utf-8'))
            self.assertFalse(Path(stored['tracks'][0]['soundfont_path']).is_absolute())
            loaded = load_project(str(project_path))
            self.assertEqual(loaded.tracks[0].soundfont_path, str(fake_font))
            self.assertEqual(loaded.tracks[0].sf2_bank, 3)
            self.assertEqual(loaded.tracks[0].sf2_preset, 4)
            self.assertEqual(loaded.tracks[1].sf2_preset, 24)

    def test_legacy_project(self):
        path = Path(__file__).resolve().parents[1] / 'ejemplos/ejemplo.mcp'
        p = load_project(str(path))
        self.assertTrue(all(not t.soundfont_path for t in p.tracks))

    def test_missing_soundfont(self):
        with self.assertRaises(FileNotFoundError):
            read_presets('/no/such/file.sf2')

    def test_invalid_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'invalid.sf2'
            path.write_bytes(b'nonsense')
            with self.assertRaises(ValueError):
                read_presets(path)

    def test_real_sf2_independent_channels_if_available(self):
        candidates = ['/usr/share/sounds/sf2/TimGM6mb.sf2']
        path = next((p for p in candidates if Path(p).is_file()), None)
        if not path:
            self.skipTest('Test de sonido real: no hay una SF2 libre disponible en el sistema de pruebas')
        presets = read_presets(path)
        self.assertTrue(any(p.bank == 0 and p.program == 0 for p in presets))
        self.assertTrue(any(p.bank == 0 and p.program == 24 for p in presets))
        self.assertTrue(any(p.bank == 128 for p in presets))
        with tempfile.TemporaryDirectory() as tmp:
            # Two actual library loads, not merely two references to the same SF2 ID.
            alt = Path(tmp) / 'other.sf2'
            shutil.copyfile(path, alt)
            synth = SoundFontSynth(enable_audio=False)
            tracks = [
                Track(id=1,name='Piano',soundfont_path=path,sf2_bank=0,sf2_preset=0),
                Track(id=2,name='Guitarra',soundfont_path=str(alt),sf2_bank=0,sf2_preset=24),
                Track(id=3,name='Drums A',program=-1,soundfont_path=path,sf2_bank=128,sf2_preset=0),
                Track(id=4,name='Drums B',program=-1,soundfont_path=str(alt),sf2_bank=128,sf2_preset=0),
            ]
            try:
                synth.prepare(tracks)
                self.assertEqual(len(set(synth.font_ids.values())),2)
                self.assertEqual(len(set(synth.track_channels.values())),4)
                self.assertEqual(synth.track_channels[3],9)
                self.assertEqual(synth.track_channels[4],25)
                synth.note_on(1,60,90)
                left,right=synth.render_audio_for_test(16000)
                self.assertGreater(max(abs(x) for x in left),0.001)
                self.assertGreater(max(abs(x) for x in right),0.001)
            finally:
                synth.close()

if __name__=='__main__':
    unittest.main()
