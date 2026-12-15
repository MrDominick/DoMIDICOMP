import tempfile
import unittest
from pathlib import Path
from midi_core import Note, Track, Project, save_project, load_project, export_midi, import_midi, vlq_encode, vlq_decode

class MidiCoreTests(unittest.TestCase):
    def test_vlq(self):
        for n in (0,1,127,128,255,16383,16384,0x0FFFFFFF):
            val,pos=vlq_decode(vlq_encode(n),0)
            self.assertEqual(val,n)
            self.assertEqual(pos,len(vlq_encode(n)))

    def example(self):
        return Project(bpm=135, numerator=6, denominator=8, tracks=[
            Track(id=1,name='Piano',program=0,channel=0,notes=[
                Note(id=1,start=0,length=240,pitch=60,velocity=90),
                Note(id=2,start=240,length=480,pitch=64,velocity=100),
                Note(id=3,start=360,length=1020,pitch=67,velocity=80)]),
            Track(id=2,name='Guitarra',program=24,channel=1,notes=[
                Note(id=4,start=0,length=900,pitch=52,velocity=105)]),
            Track(id=3,name='Percusión',program=-1,channel=9,notes=[
                Note(id=5,start=0,length=120,pitch=36,velocity=127)]),
        ])

    def test_project_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'prueba.mcp'
            original=self.example()
            save_project(str(path),original)
            restored=load_project(str(path))
            self.assertEqual(original.to_dict(),restored.to_dict())

    def test_midi_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'prueba.mid'
            original=self.example()
            export_midi(str(path),original)
            restored=import_midi(str(path))
            self.assertEqual(restored.bpm,135)
            self.assertEqual((restored.numerator,restored.denominator),(6,8))
            # The first MTrk of a standard MIDI type-1 file is its conductor:
            # the embedded mixer preserves even this otherwise-empty track.
            self.assertEqual(len(restored.tracks),4)
            self.assertEqual(len(restored.tracks[0].notes),0)
            for orig, imported in zip(original.tracks,restored.tracks[1:]):
                self.assertEqual(orig.program,imported.program)
                self.assertEqual(orig.channel,imported.channel)
                self.assertEqual(sorted((n.start,n.length,n.pitch,n.velocity) for n in orig.notes),
                                 sorted((n.start,n.length,n.pitch,n.velocity) for n in imported.notes))

    def test_read_rejects_invalid_header(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'bad.mid'
            path.write_bytes(b'invalid')
            with self.assertRaises(ValueError): import_midi(str(path))

if __name__=='__main__':
    unittest.main()

# Test cases added for SoundFont support live in test_sf2.py.
