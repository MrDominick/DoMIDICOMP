"""Regression tests for bounded mixer scrolling, sash preview, instruments and automatic GM."""
import array
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from midi_core import PRESETS, Project, Track, Note
from audio_export import find_default_gm_font, prepare_render_project, export_audio, find_ffmpeg
from sf2_audio import SoundFontSynth, SoundFontError
from sf2_reader import read_presets

BUNDLE = Path(__file__).resolve().parents[1] / 'app/assets/soundfonts/TimGM6mb.sf2'

class DefaultGMTests(unittest.TestCase):
    def test_bundled_font_is_complete_and_licensed(self):
        presets = {(p.bank,p.program) for p in read_presets(BUNDLE)}
        self.assertTrue({(0,i) for i in range(128)} | {(128,0)} <= presets)
        self.assertTrue(BUNDLE.with_name('GPL-2.txt').is_file())
        self.assertTrue(BUNDLE.with_name('COPYRIGHT.txt').is_file())
    def test_invalid_candidate_skipped_and_fallback_selected(self):
        with tempfile.TemporaryDirectory() as d:
            bad=Path(d)/'gm.sf2';bad.write_bytes(b'not a font')
            with patch('audio_export._gm_candidates',return_value=iter([bad,BUNDLE])):
                self.assertEqual(find_default_gm_font(),str(BUNDLE.resolve()))
    def test_automatic_gm_keeps_custom_and_original(self):
        p=Project(tracks=[Track(1,'Piano',notes=[Note(1,0,480,60)]),Track(2,'Drums',program=-1,notes=[Note(2,0,240,36)]),Track(3,'Custom',soundfont_path='custom.sf2',sf2_bank=2,sf2_preset=5,notes=[Note(3,0,480,64)])])
        before=p.to_dict()
        with patch('audio_export._gm_candidates',side_effect=lambda:iter([BUNDLE])):
            r=prepare_render_project(p)
        self.assertEqual(r.tracks[0].soundfont_path,str(BUNDLE.resolve()))
        self.assertEqual((r.tracks[1].sf2_bank,r.tracks[1].sf2_preset),(128,0))
        self.assertEqual(r.tracks[2].soundfont_path,'custom.sf2')
        self.assertEqual(p.to_dict(),before)
    def test_real_automatic_audio_all_formats(self):
        synth=SoundFontSynth(enable_audio=False)
        try: synth.initialize()
        except SoundFontError as e: self.skipTest(str(e))
        finally: synth.close()
        p=Project(tracks=[Track(1,'Piano',notes=[Note(1,0,480,60)]),Track(2,'Drums',program=-1,notes=[Note(2,0,240,36)])])
        ffmpeg=find_ffmpeg()
        with tempfile.TemporaryDirectory() as d, patch('audio_export._gm_candidates',side_effect=lambda:iter([BUNDLE])):
            for ext in (('.wav','.mp3','.flac') if ffmpeg else ('.wav',)):
                path=Path(d)/('mix'+ext);export_audio(path,p)
                self.assertGreater(path.stat().st_size,1000)
                if ext=='.wav':
                    with wave.open(str(path),'rb') as w:
                        self.assertEqual(w.getnchannels(),2)
                        self.assertGreater(max(abs(v) for v in array.array('h',w.readframes(w.getnframes()))),100)
                else:
                    import subprocess
                    subprocess.run([ffmpeg,'-v','error','-i',str(path),'-f','null','-'],check=True,capture_output=True)

@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','Needs Tk display')
class GuiV15Tests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        with patch('app.get_primary_work_area',return_value=(0,0,1536,832)):
            self.a=Composer()
        self.addCleanup(self.a.destroy);self.a.update();self.m=self.a.mixer_panel
    def set_tracks(self,n):
        self.a.project.tracks=[Track(i+1,f'Pista {i+1}') for i in range(n)]
        self.a.active_track_id=1;self.a._sync_from_project();self.a.update()
    def test_no_horizontal_movement_with_few_tracks(self):
        for n in (1,3):
            self.set_tracks(n)
            for delta in (-120,120,-120):
                self.m.canvas.event_generate('<MouseWheel>',delta=delta);self.a.update()
            self.m._xscroll('moveto',1);self.m.scroll_tracks(20);self.a.update()
            self.assertEqual(self.m.canvas.canvasx(0),0)
            self.assertEqual(self.m.canvas.xview(),(0.,1.))
            self.assertEqual(self.m.right_button.cget('state'),'disabled')
    def test_scroll_exact_edges_and_shrink(self):
        self.set_tracks(24);m=self.m
        m.scroll_tracks(100);self.a.update()
        self.assertEqual(m.canvas.canvasx(0),m._horizontal_limits()[1])
        self.assertEqual(m.canvas.xview()[1],1.)
        self.assertEqual(m.right_button.cget('state'),'disabled')
        m.scroll_tracks(-100);self.a.update();self.assertEqual(m.canvas.canvasx(0),0)
        # wheel over a strip child, not only the blank canvas
        m._strip_titles[1][1].event_generate('<MouseWheel>',delta=-120);self.a.update()
        self.assertGreater(m.canvas.canvasx(0),0)
        m.ensure_visible(24);self.a.update();self.assertEqual(m.canvas.xview()[1],1.)
        self.set_tracks(1);self.assertEqual(m.canvas.canvasx(0),0)
    def test_resize_proxy_no_live_strip_rebuild(self):
        a,m=self.a,self.m;self.set_tracks(12)
        w=a.workspace; x,y=w.sash_coord(0);h=m.winfo_height();before=dict(m._strip_widgets)
        w.event_generate('<ButtonPress-1>',x=x+20,y=y+2);a.update()
        for dy in (10,20,30,40):
            w.event_generate('<B1-Motion>',x=x+20,y=y-dy);a.update()
            self.assertEqual(m.winfo_height(),h)
        w.event_generate('<ButtonRelease-1>',x=x+20,y=y-40);a.update()
        self.assertGreater(m.winfo_height(),h)
        self.assertEqual(before,m._strip_widgets)
    def test_palette_equal_cells_and_narrow_access(self):
        a=self.a
        self.assertEqual(len(PRESETS),16);self.assertEqual(len({p for _,p,_ in PRESETS}),16)
        self.assertEqual(len({b.winfo_width() for b,_ in a.preset_buttons}),1)
        self.assertEqual(len({b.winfo_height() for b,_ in a.preset_buttons}),1)
        self.assertFalse(a.instrument_scroll.winfo_ismapped())
        for name,_,asset in PRESETS:
            self.assertEqual((a._pixel(asset).width(),a._pixel(asset).height()),(28,28))
        a.geometry('920x680+0+0');a.update()
        self.assertTrue(a.instrument_scroll.winfo_ismapped())
        a.instrument_canvas.xview_moveto(1);a.update()
        self.assertEqual(a.instrument_canvas.xview()[1],1.)
        a.preset_buttons[-1][0].invoke();self.assertEqual(a.track().program,-1)
        a.geometry('1350x774+0+0');a.update();self.assertEqual(a.instrument_canvas.xview(),(0.,1.))
    def test_export_gm_no_file_picker(self):
        a=self.a;a.track().notes.append(Note(1,0,480,60))
        with tempfile.TemporaryDirectory() as d, patch.object(a,'_choose_export_format',return_value='.wav'), patch('app.find_default_gm_font',return_value=str(BUNDLE)), patch('app.filedialog.askopenfilename',side_effect=AssertionError('unexpected GM picker')), patch('app.filedialog.asksaveasfilename',return_value=str(Path(d)/'mix.wav')), patch.object(a,'_start_audio_export') as start:
            a.export_file();start.assert_called_once();self.assertEqual(start.call_args.args[2],str(BUNDLE))
        self.assertEqual(a.track().soundfont_path,'')
