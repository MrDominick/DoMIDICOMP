import json
import tempfile
import unittest
from pathlib import Path
from midi_core import Project, Track, Note, save_project, load_project, export_midi, import_midi
from playback import schedule, audible_volume, echo_notes
from sf2_audio import SoundFontSynth


class MixerTests(unittest.TestCase):
    def sample(self):
        return Project(tracks=[
            Track(id=1, name='Piano 1', program=0, channel=0, volume=112, pan=0, reverb=100,
                  delay_division='1/8', delay_mix=50, delay_feedback=50,
                  notes=[Note(1, 0, 120, 60, 100)]),
            Track(id=2, name='Piano 2', program=0, channel=1, volume=20, pan=127, reverb=10,
                  notes=[Note(2, 480, 240, 64, 127)])])

    def test_independent_tracks_same_instrument(self):
        p=self.sample()
        self.assertEqual(p.tracks[0].program, p.tracks[1].program)
        self.assertNotEqual(p.tracks[0].volume, p.tracks[1].volume)
        self.assertNotEqual(p.tracks[0].pan, p.tracks[1].pan)
        self.assertEqual(echo_notes(p.tracks[1],p.tracks[1].notes[0]),[])
        ev,_=schedule(p)
        self.assertTrue(any(x[2]==1 and x[4]==60 and x[0]==240 and x[5]==50 for x in ev))
        self.assertFalse(any(x[2]==2 and x[0]>720 for x in ev))

    def test_mix_solo_mute(self):
        p=self.sample()
        self.assertEqual(audible_volume(p.tracks[0],p.tracks),112)
        p.tracks[1].solo=True
        self.assertEqual(audible_volume(p.tracks[0],p.tracks),0)
        self.assertEqual(audible_volume(p.tracks[1],p.tracks),20)
        p.tracks[1].mute=True
        self.assertEqual(audible_volume(p.tracks[1],p.tracks),0)

    def test_serialize_mixer_and_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'mix.mcp'
            p=self.sample()
            p.tracks[1].solo=True
            save_project(str(path),p)
            raw=json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(raw['version'],4)
            self.assertEqual(load_project(str(path)).to_dict(),p.to_dict())
            # Prior projects without mixer fields fall back to sensible defaults.
            raw['tracks'][0].pop('delay_feedback')
            raw['tracks'][0].pop('volume')
            path.write_text(json.dumps(raw),encoding='utf8')
            fallback=load_project(str(path))
            self.assertEqual(fallback.tracks[0].volume,100)
            self.assertEqual(fallback.tracks[0].delay_feedback,40)

    def test_midi_export_controllers(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'mix.mid'
            p=self.sample()
            export_midi(str(path),p)
            q=import_midi(str(path))
            self.assertEqual(len(q.tracks),3)  # includes empty conductor MTrk
            self.assertEqual([(t.volume,t.pan,t.reverb) for t in q.tracks[1:]],[(112,0,100),(20,127,10)])
            # Proprietary delay settings remain in .mcp, not raw MIDI.
            self.assertEqual(q.tracks[1].delay_division,'Off')

    def test_invalid_mix_values(self):
        p=self.sample()
        raw=p.to_dict()
        raw['tracks'][0]['pan']=128
        with self.assertRaises(ValueError): Project.from_dict(raw)

    def test_fluidsynth_cc_if_available(self):
        from ctypes import c_void_p, c_int, byref
        s=SoundFontSynth(enable_audio=False)
        try:
            s.initialize()
        except Exception as exc:
            self.skipTest(f'FluidSynth no disponible: {exc}')
        try:
            # No soundfont necessary: assign a free MIDI channel and read back CC.
            s.track_channels[1]=0
            t=self.sample().tracks[0]
            s.apply_track_mix(t,volume=77)
            getcc=s.lib.fluid_synth_get_cc
            getcc.argtypes=[c_void_p,c_int,c_int, c_void_p]
            getcc.restype=c_int
            for cc,expected in ((7,77),(10,0),(91,100)):
                out=c_int()
                self.assertEqual(getcc(s.synth,0,cc,byref(out)),0)
                self.assertEqual(out.value,expected)
        finally:
            s.close()


if __name__=='__main__':
    unittest.main()
