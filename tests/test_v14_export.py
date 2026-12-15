"""Regression tests for the three v0.14 changes and real offline audio."""
import array
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

from midi_core import Note, Project, Track, next_track_name, import_midi
from audio_export import (AudioExportError, ExportCancelled, export_audio,
                          needs_default_font, prepare_render_project, find_ffmpeg)
from sf2_audio import SoundFontSynth, SoundFontError


class NamingTests(unittest.TestCase):
    def test_numeric_suffixes_no_chains(self):
        tracks = [Track(1, 'Piano')]
        for n in range(2, 6):
            name = next_track_name(tracks[-1].name, tracks)
            self.assertEqual(name, f'Piano ({n})')
            tracks.append(Track(n, name))
        tracks.pop(1)
        self.assertEqual(next_track_name('Piano', tracks), 'Piano (6)')

    def test_legacy_and_custom_names(self):
        tracks = [Track(1, 'Piano'), Track(2, 'Piano (Nueva)'), Track(3, 'Piano (nueva) (nueva)')]
        self.assertEqual(next_track_name(tracks[-1].name, tracks), 'Piano (4)')
        self.assertEqual(next_track_name('Lead (Live)', [Track(1, 'Lead (Live)')]), 'Lead (Live) (2)')
        self.assertEqual(next_track_name('piano', [Track(1, 'PIANO (5)')]), 'piano (6)')
        self.assertEqual(next_track_name('Bajo', tracks), 'Bajo')


class AudioPlanTests(unittest.TestCase):
    def test_presets_and_mix_and_snapshot(self):
        p = Project(tracks=[Track(1, 'Piano', notes=[Note(1, 0, 480, 60)], volume=72, pan=20, reverb=34),
                            Track(2, 'Drums', program=-1, notes=[Note(2, 0, 240, 36)]),
                            Track(3, 'Custom', soundfont_path='custom.sf2', sf2_bank=2, sf2_preset=3,
                                  notes=[Note(3, 0, 480, 67)], delay_division='1/8', delay_mix=30),
                            Track(4, 'Muted', notes=[Note(4, 0, 480, 60)], mute=True),
                            Track(5, 'Empty'), Track(6, 'Silent', notes=[Note(6, 0, 480, 60)], volume=0)])
        before = p.to_dict()
        self.assertTrue(needs_default_font(p))
        r = prepare_render_project(p, 'gm.sf2')
        self.assertEqual([t.id for t in r.tracks], [1,2,3])
        self.assertEqual((r.tracks[0].volume, r.tracks[0].pan, r.tracks[0].reverb), (72,20,34))
        self.assertEqual((r.tracks[1].sf2_bank, r.tracks[1].sf2_preset), (128,0))
        self.assertEqual((r.tracks[2].soundfont_path, r.tracks[2].sf2_bank, r.tracks[2].sf2_preset, r.tracks[2].delay_mix), ('custom.sf2',2,3,30))
        self.assertEqual(p.to_dict(), before)
        p.tracks[2].solo = True
        self.assertFalse(needs_default_font(p))
        self.assertEqual([t.id for t in prepare_render_project(p).tracks], [3])

    def test_no_audible_notes_or_missing_gm(self):
        with self.assertRaises(AudioExportError):
            prepare_render_project(Project(tracks=[Track(1, 'Empty')]))
        with patch('audio_export.find_default_gm_font', return_value=None), self.assertRaises(AudioExportError):
            prepare_render_project(Project(tracks=[Track(1, 'Piano', notes=[Note(1,0,480,60)])]))

    def test_cancel_and_error_preserve_existing_file(self):
        p = Project(tracks=[Track(1,'Piano',notes=[Note(1,0,480,60)])])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'song.wav'; path.write_bytes(b'old')
            cancel = threading.Event(); cancel.set()
            with self.assertRaises(ExportCancelled):
                export_audio(path, p, cancel=cancel)
            with patch('audio_export.find_default_gm_font', return_value=None), self.assertRaises(AudioExportError):
                export_audio(path, p)
            self.assertEqual(path.read_bytes(), b'old')
            self.assertEqual(list(Path(d).iterdir()), [path])


class RealAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.font = os.environ.get('DOMIDICOMP_TEST_SF2', '/usr/share/sounds/sf2/TimGM6mb.sf2')
        if not Path(cls.font).is_file():
            raise unittest.SkipTest('Needs real GM SF2 (DOMIDICOMP_TEST_SF2)')
        synth = SoundFontSynth(enable_audio=False)
        try:
            synth.initialize()
        except (OSError, SoundFontError) as e:
            raise unittest.SkipTest(str(e))
        finally:
            synth.close()

    def project(self):
        return Project(bpm=120, tracks=[Track(1,'Piano',pan=0,notes=[Note(1,480,480,60,100)])])

    def test_wav_real_pcm_timing_and_pan(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'canción.wav'
            p = self.project(); original = p.to_dict()
            export_audio(path,p,self.font)
            self.assertEqual(p.to_dict(), original)
            with wave.open(str(path),'rb') as w:
                self.assertEqual((w.getnchannels(),w.getsampwidth(),w.getframerate()),(2,2,44100))
                self.assertEqual(w.getnframes(), 4*44100)
                data = array.array('h', w.readframes(w.getnframes()))
            # FluidSynth may dither silence by one LSB.
            self.assertLessEqual(max(abs(v) for v in data[:20000]), 2)
            left = sum(v*v for v in data[44100:88200:2]); right = sum(v*v for v in data[44101:88200:2])
            self.assertGreater(left, 100000)
            self.assertGreater(left, right*4)

    def test_mp3_flac_real_encoders(self):
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.skipTest('Needs FFmpeg')
        with tempfile.TemporaryDirectory() as d:
            for ext in ('.mp3','.flac'):
                with self.subTest(ext=ext):
                    path = Path(d)/('audio'+ext)
                    export_audio(path,self.project(),self.font,ffmpeg)
                    self.assertGreater(path.stat().st_size,1000)
                    import subprocess
                    subprocess.run([ffmpeg,'-v','error','-i',str(path),'-f','null','-'],check=True,capture_output=True)
                    if ext == '.flac':
                        self.assertEqual(path.read_bytes()[:4],b'fLaC')

    def test_custom_soundfonts_and_midi_echo_extend_duration(self):
        with tempfile.TemporaryDirectory() as d:
            other = Path(d)/'other.sf2'; shutil.copyfile(self.font,other)
            p = Project(tracks=[Track(1,'Piano',soundfont_path=self.font,notes=[Note(1,0,480,60)],reverb=40),
                                Track(2,'Guitar',program=24,soundfont_path=str(other),sf2_preset=24,
                                      notes=[Note(2,0,480,67)],delay_division='1/4',delay_mix=80,delay_feedback=0)])
            path = Path(d)/'mix.wav'; export_audio(path,p)
            with wave.open(str(path),'rb') as w:
                self.assertEqual(w.getnframes(), round((480+336)*44100/960)+3*44100)
                data = array.array('h',w.readframes(w.getnframes()))
                self.assertGreater(max(abs(v) for v in data),100)

    def test_cancel_during_render_preserves_destination(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'song.wav'; path.write_bytes(b'original')
            cancel = threading.Event()
            def report(fraction, message):
                if fraction > .1:
                    cancel.set()
            with self.assertRaises(ExportCancelled):
                export_audio(path,self.project(),self.font,progress=report,cancel=cancel)
            self.assertEqual(path.read_bytes(),b'original')
            self.assertEqual(list(Path(d).iterdir()),[path])


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Needs Tk display')
class GuiV14Tests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        self.a = Composer(); self.a.update(); self.addCleanup(self.a.destroy)

    def test_grid_consistent_from_start_and_after_switch(self):
        a=self.a
        self.assertEqual(a.mode.get(),'simple'); self.assertEqual(a.grid_choice.get(),'1/8')
        for subdivision in ('1/8','1/4','1/16'):
            a.grid_choice.set(subdivision); a.redraw()
            key=a._grid_cache_key
            def lines():
                return [a.canvas.coords(i) for i in a.canvas.find_all() if a.canvas.type(i)=='line' and 'head' not in a.canvas.gettags(i)]
            initial=lines()
            for mode in ('roll','simple','roll','simple'):
                a.mode.set(mode);a.change_mode();a.update()
                self.assertEqual(a.grid_choice.get(),subdivision)
                self.assertEqual(a._grid_cache_key,key)
                self.assertEqual(lines(),initial)

    def test_new_tracks_numbered_and_mixer_synced(self):
        a=self.a
        for i in range(2,5):
            a.add_track(); a.update()
            self.assertEqual(a.track().name, f'Piano ({i})')
        self.assertEqual(len(a.mixer_panel._strip_widgets),4)
        a.undo();a.update();a.add_track();a.update()
        self.assertEqual(a.track().name,'Piano (4)')

    def test_midi_export_route_still_works(self):
        a=self.a;a.track().notes.append(Note(1,0,480,60))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.mid'
            with patch.object(a,'_choose_export_format',return_value='.mid'), patch('app.filedialog.asksaveasfilename',return_value=str(path)):
                a.export_file()
            self.assertEqual(sum(len(t.notes) for t in import_midi(str(path)).tracks),1)

    def test_audio_export_worker_updates_ui(self):
        a=self.a;a.track().notes.append(Note(1,0,480,60))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.wav'
            def fake(path, project, gm_font, ffmpeg, progress, cancel):
                self.assertIsNot(project,a.project)
                progress(.5,'Renderizando');Path(path).write_bytes(b'test')
            with patch.object(a,'_choose_export_format',return_value='.wav'), patch('app.messagebox.showinfo'), patch('app.filedialog.askopenfilename',return_value='gm.sf2'), patch('app.filedialog.asksaveasfilename',return_value=str(path)), patch('app.export_audio',side_effect=fake):
                a.export_file()
                deadline=time.monotonic()+3
                while a._export_cancel is not None and time.monotonic()<deadline:
                    a.update();time.sleep(.02)
                self.assertIsNone(a._export_cancel)
                self.assertTrue(path.exists())
                self.assertIn('Audio exportado',a.status_var.get())
                self.assertEqual(a.track().soundfont_path,'')
