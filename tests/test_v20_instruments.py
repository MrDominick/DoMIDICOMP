"""Instrument detection, SoundFont overrides and lettering regressions."""
from __future__ import annotations

import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from audio_export import prepare_render_project
from instruments import GM_NAMES, gm_name, instrument_name, named_program
from midi_core import (PPQ, Note, Project, Track, chunk, export_midi, import_midi,
                       load_project, midi_track_write, program_messages, save_project)
from sf2_audio import SoundFontError, SoundFontSynth
from sf2_reader import SFPreset, read_presets, suggested_preset
from pixel_fonts import load_captions

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / 'app/assets/soundfonts/TimGM6mb.sf2'
DEMO = ROOT / 'ejemplos/Instrumentos_v020.mid'


def sequence(*tracks):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'source.mid'
        header = chunk(b'MThd', struct.pack('>HHH', int(len(tracks) > 1), len(tracks), PPQ))
        path.write_bytes(header + b''.join(midi_track_write(events) for events in tracks))
        return import_midi(str(path))


def event(tick, *data):
    return tick, 0, bytes(data)


def note(ch=0, pitch=60, start=0, length=240):
    return [event(start, 0x90 | ch, pitch, 91), event(start+length, 0x80 | ch, pitch, 0)]


class MidiInstrumentTests(unittest.TestCase):
    def test_all_programs_outside_and_inside_shortcuts(self):
        self.assertEqual(len(set(GM_NAMES)), 128)
        for i in range(128):
            with self.subTest(program=i):
                t = sequence([event(0, 0xc0, i)] + note()).tracks[0]
                self.assertEqual((t.program, t.gm_source, t.name), (i, 'program', GM_NAMES[i]))
                self.assertEqual(named_program(GM_NAMES[i]), i)
        for number, name in [(12, 'Marimba'), (42, 'Violonchelo'), (71, 'Clarinete'),
                             (79, 'Ocarina'), (127, 'Disparo'), (-1, 'Percusión')]:
            self.assertEqual(gm_name(number), name)

    def test_custom_title_preserved_and_program_has_priority(self):
        t = sequence([(0, 0, b'\xff\x03\x05Intro'), (0, 0, b'\xff\x04\x05Piano'),
                      event(0, 0xc0, 0), event(0, 0xc0, 70)] + note()).tracks[0]
        self.assertEqual((t.name, instrument_name(t)), ('Intro', 'Fagot'))

    def test_known_metadata_and_fallback_are_distinguished(self):
        for kind, name, expected in [(4, b'Tenor Sax', 66), (3, 'Violín'.encode('cp1252'), 40),
                                     (3, b'Cello', 42), (4, b'Flute', 73), (3, b'Drums', -1)]:
            t = sequence([(0, 0, bytes((255, kind, len(name))) + name)] + note()).tracks[0]
            self.assertEqual((t.program, t.gm_source), (expected, 'name'))
        t = sequence([(0, 0, b'\xff\x03\x07My Bass')] + note()).tracks[0]
        self.assertEqual((t.program, t.gm_source, t.name), (0, 'default', 'My Bass'))
        self.assertIn('predet.', instrument_name(t))
        self.assertEqual(instrument_name(sequence([]).tracks[0]), 'Sin instrumento')

    def test_separate_setup_and_no_overwrite_between_local_programs(self):
        p = sequence([], note(4), [event(0, 0xc4, 79)])
        self.assertEqual(p.tracks[0].gm_source, 'empty')
        self.assertEqual(p.tracks[1].program, 79)
        self.assertFalse(p.tracks[2].notes)
        p = sequence([event(0, 0xc0, 58)] + note(), [event(0, 0xc0, 69)] + note())
        self.assertEqual([t.program for t in p.tracks], [58, 69])
        self.assertNotEqual(p.tracks[0].channel, p.tracks[1].channel)

    def test_sustained_notes_keep_program_at_onset_and_returning_program_merges(self):
        p = sequence([event(0, 0xc0, 71), event(1, 0x90, 62, 92), event(10, 0xc0, 68),
                      event(10, 0x90, 65, 77), event(25, 0x90, 65, 0), event(30, 0x80, 62, 0),
                      event(40, 0xc0, 71), event(45, 0x90, 76, 80)])
        self.assertEqual([t.program for t in p.tracks], [71, 68])
        self.assertEqual([(n.start, n.length) for n in p.tracks[0].notes], [(1, 29), (45, 120)])
        self.assertEqual(p.tracks[1].notes[0].length, 15)
        self.assertEqual(len({n.id for t in p.tracks for n in t.notes}), 3)

    def test_bank_selection_kit_and_midi_roundtrip(self):
        p = sequence([event(0, 0xb0, 0, 2), event(0, 0xb0, 32, 3),
                      event(0, 0xc0, 70), event(0, 0xc9, 8)] + note() + note(9, 38))
        a, b = p.tracks
        self.assertEqual((a.midi_bank, b.drum_kit, b.program, b.channel), (259, 8, -1, 9))
        self.assertEqual(list(program_messages(a, 2)), [(178, 0, 2), (178, 32, 3), (194, 70)])
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'out.mid'
            export_midi(file, p)
            a, b = [t for t in import_midi(file).tracks if t.notes]
            self.assertEqual((a.program, a.midi_bank, b.drum_kit, b.program), (70, 259, 8, -1))
        render = prepare_render_project(p, FONT)
        self.assertEqual((render.tracks[1].sf2_bank, render.tracks[1].sf2_preset), (128, 8))
        self.assertEqual(render.tracks[0].sf2_bank, 0)

    def test_bad_program_data_rejected(self):
        with self.assertRaises(ValueError):
            sequence([event(0, 0xc0, 128)] + note())
        for field in ('midi_bank', 'drum_kit', 'gm_source'):
            data = Project(tracks=[Track(1, 'A')]).to_dict()
            data['tracks'][0][field] = -1
            with self.assertRaises(ValueError):
                Project.from_dict(data)

    def test_multichannel_demo_has_distinct_channels_and_no_lost_notes(self):
        p = import_midi(DEMO)
        self.assertEqual([t.program for t in p.tracks], [71, 68, 12, 42, 10, -1])
        self.assertEqual(len({t.channel for t in p.tracks}), 6)
        self.assertEqual(sum(len(t.notes) for t in p.tracks), 240)
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'out.mid'
            export_midi(file, p)
            tracks = [t for t in import_midi(file).tracks if t.notes]
        def summary(t):
            return (t.program, t.channel, t.name, [(n.start, n.length, n.pitch, n.velocity) for n in t.notes])
        self.assertEqual(list(map(summary, p.tracks)), list(map(summary, tracks)))


class PresetTests(unittest.TestCase):
    def test_matching_order_and_percussion(self):
        presets = read_presets(FONT)
        t = Track(1, 'Viento', program=71)
        self.assertEqual(suggested_preset(t, presets).name, 'Clarinet')
        t.soundfont_path = 'anterior.sf2'
        t.sf2_preset = 12
        self.assertEqual(suggested_preset(t, presets).name, 'Marimba')
        t = Track(1, 'Kit', program=-1, drum_kit=8)
        self.assertEqual(suggested_preset(t, presets), SFPreset(128, 8, 'Room'))
        self.assertEqual(suggested_preset(t, [presets[1]]), presets[1])
        with self.assertRaises(ValueError):
            suggested_preset(t, [])

    def test_names_resolved_for_older_projects_and_saved_for_missing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sf.mcp'
            p = Project(tracks=[Track(i, 'Manual', program=70, soundfont_path=str(FONT), sf2_preset=i)
                                for i in (12, 71)])
            save_project(path, p)
            with patch('sf2_reader.read_presets', wraps=read_presets) as read:
                back = load_project(path)
                self.assertEqual(read.call_count, 1)
            self.assertEqual([t.sf2_name for t in back.tracks], ['Marimba', 'Clarinet'])
            back.tracks[0].soundfont_path = str(path.parent / 'ausente.sf2')
            save_project(path, back)
            self.assertEqual(load_project(path).to_dict(), back.to_dict())

    def test_sf2_bank_controls_drum_slots_and_renders_real_audio(self):
        synth = SoundFontSynth(enable_audio=False)
        self.addCleanup(synth.close)
        try:
            synth.initialize()
        except SoundFontError as exc:
            self.skipTest(str(exc))
        # Two independent presets in the same file, opposite to the GM settings.
        tracks = [Track(1, 'A', program=71, soundfont_path=str(FONT), sf2_bank=128, sf2_preset=8),
                  Track(2, 'B', program=-1, soundfont_path=str(FONT), sf2_preset=12)]
        synth.prepare(tracks)
        self.assertEqual(synth.track_channels, {1: 9, 2: 0})
        self.assertEqual(len(synth.font_ids), 1)
        for track, pitch in [(1, 38), (2, 60)]:
            synth.note_on(track, pitch, 110)
            left, right = synth.render_audio_for_test(10000)
            self.assertGreater(max(abs(x) for x in left), .001)
            synth.all_off()
            synth.render_pcm16(2000)

    def test_bundled_captions_cover_each_family(self):
        data = load_captions()
        for name, family in [('Nuevo proyecto', 'Qager'), ('PISTAS', 'Qaroxe'),
                             ('Piano Roll', 'Tiny Islanders'), ('v0.24', "Wayfarer's Toy Box")]:
            self.assertEqual(data[name]['family'], family)
            self.assertGreater(data[name]['width'], 15)
            self.assertTrue(any(int(row, 16) for row in data[name]['rows']))
        self.assertTrue(all(len(name) > 1 for name in data))


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'Needs Tk display')
class InstrumentGuiTests(unittest.TestCase):
    def setUp(self):
        from app import Composer
        with patch('app.get_primary_work_area', return_value=(0, 0, 1536, 832)):
            self.app = Composer()
        self.addCleanup(self.app.destroy)
        self.app.update()
        with patch('app.filedialog.askopenfilename', return_value=str(DEMO)):
            self.app.open_any()
        self.app.update()

    def test_imported_sound_visible_without_a_shortcut(self):
        a = self.app
        self.assertIn('Clarinete', a.instrument_button.cget('text'))
        self.assertIn('Clarinete', a.tracks_combo.get())
        self.assertIn('071 · Clarinete', a.mixer_panel._strip_state[1]['sf_label'].cget('text'))
        self.assertNotIn(71, [program for _, program in a.preset_buttons])
        a.mixer_panel.focus_track(2)
        self.assertIn('Oboe', a.instrument_button.cget('text'))
        self.assertIn('Oboe', a.sf_preset_var.get())

    def test_gm_picker_edits_in_place_and_undo(self):
        a = self.app
        original = a.project.to_dict()
        def choose(dialog):
            self.assertEqual(len(dialog.tree.get_children()), 129)
            dialog.query.set('xilofono')
            self.assertEqual(len(dialog.tree.get_children()), 1)
            dialog.apply()
        with patch.object(a, 'wait_window', side_effect=choose):
            a.instrument_button.invoke()
        self.assertEqual(a.track().program, 13)
        self.assertEqual(a.track().name, 'Clarinete')
        self.assertIn('Xilófono', a.instrument_button.cget('text'))
        self.assertEqual(len(a.project.tracks), 6)
        a.undo()
        self.assertEqual(a.project.to_dict(), original)

    def test_soundfont_modal_filtered_and_saved_one_step(self):
        a = self.app
        before = a.project.to_dict()
        def choose(dialog):
            self.assertIn('Marimba', dialog.tree.item(dialog.tree.selection()[0], 'values'))
            dialog.query.set('ZZZ-NONE')
            self.assertEqual(dialog.apply_btn.cget('state'), 'disabled')
            dialog.query.set('008')
            self.assertGreater(len(dialog.tree.get_children()), 1)
            dialog.bank.set('128')
            self.assertEqual(len(dialog.tree.get_children()), 1)
            self.assertEqual(dialog.tree.item(dialog.tree.selection()[0], 'values')[0], 'Room')
            dialog.query.set('128:008')
            dialog.apply_btn.invoke()
        with patch('app.filedialog.askopenfilename', return_value=str(FONT)), \
             patch.object(a, 'wait_window', side_effect=choose):
            a.mixer_panel._strip_state[3]['sf2'].invoke()
        a.update()
        t = a.get_track(3)
        self.assertEqual((t.program, t.sf2_bank, t.sf2_preset, t.sf2_name), (12, 128, 8, 'Room'))
        self.assertEqual(a.active_track_id, 1)
        self.assertEqual(len(a.undo_stack), 1)
        self.assertIn('Room', a.mixer_panel._strip_state[3]['sf_label'].cget('text'))
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'roundtrip.mcp'
            save_project(file, a.project)
            self.assertEqual(load_project(file).to_dict(), a.project.to_dict())
            midi = Path(tmp) / 'roundtrip.mid'
            export_midi(midi, a.project)
            self.assertEqual([x.program for x in import_midi(midi).tracks if x.notes][2], 12)
        a.undo()
        self.assertEqual(a.project.to_dict(), before)
        a.redo()
        self.assertEqual(a.get_track(3).sf2_name, 'Room')
        a.mixer_panel._strip_state[3]['gm'].invoke()
        self.assertEqual(a.project.to_dict(), before)

    def test_reselect_on_same_file_updates_labels_without_rebuilding_strip(self):
        a = self.app
        with patch('app.filedialog.askopenfilename', return_value=str(FONT)), \
             patch('app.pick_instrument', return_value=SFPreset(0, 12, 'Marimba')):
            a.choose_soundfont()
        old_strip = a.mixer_panel._strip_widgets[1]
        with patch('app.pick_instrument', return_value=SFPreset(0, 42, 'Cello')):
            a.mixer_panel._strip_state[1]['preset'].invoke()
        self.assertIs(a.mixer_panel._strip_widgets[1], old_strip)
        for label in (a.instrument_button, a.mixer_panel._strip_state[1]['sf_label']):
            self.assertIn('Cello', label.cget('text'))
        self.assertIn('Cello', a.tracks_combo.get())
        a.add_track()
        self.assertEqual((a.track().sf2_bank, a.track().sf2_preset, a.track().sf2_name), (0, 42, 'Cello'))
        self.assertEqual(a.track().program, 71)

    def test_cancel_or_unreadable_bank_keeps_all_assignments_and_history(self):
        a = self.app
        with patch('app.filedialog.askopenfilename', return_value=str(FONT)), \
             patch('app.pick_instrument', return_value=SFPreset(0, 12, 'Marimba')):
            a.choose_soundfont()
        stored = a.project.to_dict()
        a.dirty = False
        with patch('app.filedialog.askopenfilename', return_value=str(FONT)), \
             patch.object(a, 'wait_window', side_effect=lambda dlg: dlg.cancel(None)):
            a.choose_soundfont()
        with patch('app.filedialog.askopenfilename', return_value=str(DEMO)), \
             patch('app.messagebox.showerror') as error, patch('app.pick_instrument') as picker:
            a.choose_soundfont()
            error.assert_called_once()
            picker.assert_not_called()
        self.assertEqual(a.project.to_dict(), stored)
        self.assertEqual(len(a.undo_stack), 1)
        self.assertFalse(a.dirty)

    def test_headings_and_button_captions_without_font_installation(self):
        a = self.app
        with patch.object(a.typography.captions, 'active', {}):
            for theme in ('light', 'dark'):
                a.theme_name = theme
                a._apply_theme(False)
                a.update()
                for w in (a.theme_button, a.brand_version_label, a.instrument_title,
                          a.mode_buttons[0], a.mode_buttons[1], a.mixer_panel.nav_title):
                    self.assertTrue(w.cget('image'))
                    self.assertEqual(str(w.cget('compound')), 'none')
                    self.assertTrue(w.winfo_ismapped())
                self.assertIn('OSCURO' if theme == 'dark' else 'CLARO', a.theme_button.cget('text'))
