"""Native FluidSynth 2.x bridge for per-track SF2 playback.

No pip packages. Requires a compatible native libfluidsynth installation.
One synth with independent channels makes different SoundFonts audible at once.
"""
from __future__ import annotations

import ctypes as C
from ctypes.util import find_library
import os
from pathlib import Path
import sys


class SoundFontError(RuntimeError):
    pass


def _application_dirs():
    base = Path(__file__).resolve().parent
    roots = [base]
    if base.name.lower() == 'app':
        roots.insert(0, base.parent)
    if getattr(sys, 'frozen', False):
        exe_dir = Path(sys.executable).resolve().parent
        roots.insert(0, exe_dir)
        if exe_dir.name.lower() == 'dist':
            roots.insert(1, exe_dir.parent)
    return list(dict.fromkeys(roots))


def _library_candidates():
    env = os.environ.get("MIDI_COMPOSER_FLUIDSYNTH_DLL", "").strip()
    if env:
        yield env
    names = ("libfluidsynth-3.dll", "libfluidsynth-2.dll", "libfluidsynth.dll", "fluidsynth.dll") if sys.platform == 'win32' else ("libfluidsynth.so.3", "libfluidsynth.so", "libfluidsynth.dylib")
    for root in _application_dirs():
        for folder in (root / "runtime" / "fluidsynth" / "bin", root / "runtime" / "fluidsynth", root, root / "fluidsynth_runtime", root / "fluidsynth_runtime" / "bin", root / "bin"):
            for name in names:
                candidate = folder / name
                if candidate.is_file():
                    yield str(candidate)
        for runtime in (root / "runtime" / "fluidsynth", root / "fluidsynth_runtime"):
            if runtime.exists():
                for name in names:
                    for candidate in runtime.rglob(name):
                        yield str(candidate)
    syslib = find_library("fluidsynth")
    if syslib:
        yield syslib
    yield from names


class SoundFontSynth:
    """FluidSynth backend with separate synth channels for independently assigned tracks."""
    def __init__(self, enable_audio=True):
        self.enable_audio = enable_audio
        self.lib = None
        self.settings = None
        self.synth = None
        self.driver = None
        self.font_ids = {}
        self.track_channels = {}
        self._dll_search_handles = []
        self._sample_rate = 44100

    def _bind(self, name, restype, argtypes):
        fn = getattr(self.lib, name)
        fn.restype = restype
        fn.argtypes = argtypes
        return fn

    def _load_library(self):
        if self.lib:
            return
        errors = []
        for path in dict.fromkeys(_library_candidates()):
            try:
                if sys.platform == "win32" and os.path.isfile(path):
                    directory = os.path.dirname(os.path.abspath(path))
                    if hasattr(os, "add_dll_directory"):
                        # Must retain the handle, otherwise Windows removes the directory.
                        self._dll_search_handles.append(os.add_dll_directory(directory))
                lib = C.CDLL(path)
                self.lib = lib
                break
            except (OSError, ValueError) as exc:
                errors.append(str(exc))
        if self.lib is None:
            raise SoundFontError(
                "No se encontró FluidSynth (la biblioteca nativa). Para escuchar SF2, instala "
                "FluidSynth 2.x de 64 bits y coloca libfluidsynth-3.dll y sus dependencias en "
                "la carpeta runtime/fluidsynth del programa. "
                "Reinstala desde el asistente offline o vuelve a extraer la edición portable."
            )
        ptr = C.c_void_p
        i = C.c_int
        s = C.c_char_p
        self._bind('new_fluid_settings', ptr, [])
        self._bind('delete_fluid_settings', None, [ptr])
        self._bind('fluid_settings_setint', i, [ptr, s, i])
        self._bind('fluid_settings_setnum', i, [ptr, s, C.c_double])
        self._bind('fluid_settings_setstr', i, [ptr, s, s])
        self._bind('new_fluid_synth', ptr, [ptr])
        self._bind('delete_fluid_synth', None, [ptr])
        self._bind('new_fluid_audio_driver', ptr, [ptr, ptr])
        self._bind('delete_fluid_audio_driver', None, [ptr])
        self._bind('fluid_synth_sfload', i, [ptr, s, i])
        self._bind('fluid_synth_program_select', i, [ptr, i, i, i, i])
        self._bind('fluid_synth_noteon', i, [ptr, i, i, i])
        self._bind('fluid_synth_noteoff', i, [ptr, i, i])
        self._bind('fluid_synth_all_sounds_off', i, [ptr, i])
        self._bind('fluid_synth_cc', i, [ptr, i, i, i])
        self._bind('fluid_synth_write_float', i, [ptr, i, ptr, i, i, ptr, i, i])
        self._bind('fluid_synth_write_s16', i, [ptr, i, ptr, i, i, ptr, i, i])

    def initialize(self):
        if self.synth:
            return
        self._load_library()
        f = self.lib
        try:
            self.settings = f.new_fluid_settings()
            if not self.settings:
                raise SoundFontError("FluidSynth no pudo crear la configuración de audio.")
            f.fluid_settings_setint(self.settings, b"synth.midi-channels", 256)
            f.fluid_settings_setint(self.settings, b"synth.polyphony", 256)
            f.fluid_settings_setnum(self.settings, b"synth.gain", 0.35)
            f.fluid_settings_setnum(self.settings, b"synth.sample-rate", float(self._sample_rate))
            # Prefer native Windows audio; the driver may not be present in every build.
            if sys.platform == 'win32':
                f.fluid_settings_setstr(self.settings, b"audio.driver", b"wasapi")
            self.synth = f.new_fluid_synth(self.settings)
            if not self.synth:
                raise SoundFontError("FluidSynth no pudo crear el sintetizador.")
            if self.enable_audio:
                if sys.platform == 'win32':
                    for driver in (b"wasapi", b"dsound", b"waveout"):
                        f.fluid_settings_setstr(self.settings, b"audio.driver", driver)
                        self.driver = f.new_fluid_audio_driver(self.settings, self.synth)
                        if self.driver:
                            break
                else:
                    self.driver = f.new_fluid_audio_driver(self.settings, self.synth)
                if not self.driver:
                    raise SoundFontError("FluidSynth está instalado, pero no ha podido iniciar la salida de audio. Verifica tu dispositivo de sonido.")
        except Exception:
            self.close()
            raise

    def _load_font(self, path: str) -> int:
        fullpath = str(Path(path).expanduser().resolve())
        if not Path(fullpath).is_file():
            raise SoundFontError(f"No se encuentra la SoundFont: {fullpath}")
        if fullpath not in self.font_ids:
            self.initialize()
            sfid = self.lib.fluid_synth_sfload(self.synth, fullpath.encode('utf-8'), 0)
            if sfid < 0:
                raise SoundFontError(f"FluidSynth no pudo cargar el banco: {fullpath}")
            self.font_ids[fullpath] = sfid
        return self.font_ids[fullpath]

    def prepare(self, tracks):
        """Load each distinct font and reserve independent channels per SF2 track.

        Up to 16 separate drum tracks can use different SF2 kits because FluidSynth
        has one percussion channel (9) per group of 16 synth channels.
        """
        sf_tracks = [t for t in tracks if t.soundfont_path]
        if not sf_tracks:
            self.track_channels = {}
            return
        self.initialize()
        melody_slots = (i for i in range(256) if i % 16 != 9)
        drum_slots = (9 + 16 * i for i in range(16))
        self.track_channels = {}
        for t in sf_tracks:
            try:
                channel = next(drum_slots if t.sf2_bank == 128 else melody_slots)
            except StopIteration:
                raise SoundFontError("Demasiadas pistas SF2 simultáneas para los canales disponibles.")
            sfid = self._load_font(t.soundfont_path)
            result = self.lib.fluid_synth_program_select(self.synth, channel, sfid, t.sf2_bank, t.sf2_preset)
            if result < 0:
                raise SoundFontError(
                    f"El preset {t.sf2_bank}:{t.sf2_preset} no existe o no se puede seleccionar "
                    f"en la SoundFont de la pista «{t.name}». Elige otro preset."
                )
            self.track_channels[t.id] = channel
            self.apply_track_mix(t, volume=t.volume)

    def apply_track_mix(self, track, volume=None):
        """Set per-track live volume, L/R pan and reverb send with standard MIDI CC."""
        ch = self.track_channels.get(track.id)
        if ch is None or self.synth is None:
            return
        if volume is None:
            volume = track.volume
        for cc, value in ((7, volume), (10, track.pan), (91, track.reverb)):
            self.lib.fluid_synth_cc(self.synth, ch, cc, max(0, min(127, int(value))))

    def note_on(self, track_id: int, pitch: int, velocity: int):
        ch = self.track_channels.get(track_id)
        if ch is not None and self.synth is not None:
            self.lib.fluid_synth_noteon(self.synth, ch, pitch, velocity)

    def note_off(self, track_id: int, pitch: int):
        ch = self.track_channels.get(track_id)
        if ch is not None and self.synth is not None:
            self.lib.fluid_synth_noteoff(self.synth, ch, pitch)

    def all_off(self):
        if self.synth is not None:
            for ch in set(self.track_channels.values()):
                self.lib.fluid_synth_all_sounds_off(self.synth, ch)

    def render_pcm16(self, nframes: int):
        """Interleaved stereo PCM16, little-endian for WAV, without an audio driver."""
        self.initialize()
        buf = (C.c_int16 * (nframes * 2))()
        ok = self.lib.fluid_synth_write_s16(self.synth, nframes, buf, 0, 2, buf, 1, 2)
        if ok < 0:
            raise SoundFontError("FluidSynth no pudo renderizar audio PCM.")
        if sys.byteorder != 'little':
            from array import array
            samples = array('h', buf)
            samples.byteswap()
            return samples.tobytes()
        return bytes(buf)

    def render_audio_for_test(self, nframes: int):
        """Offline sampling, useful for validation without speakers or an audio driver."""
        self.initialize()
        left = (C.c_float * nframes)()
        right = (C.c_float * nframes)()
        ok = self.lib.fluid_synth_write_float(self.synth, nframes, left, 0, 1, right, 0, 1)
        if ok < 0:
            raise SoundFontError("FluidSynth no pudo sintetizar muestras de prueba.")
        return left, right

    def close(self):
        if self.lib is not None:
            if self.driver:
                self.lib.delete_fluid_audio_driver(self.driver)
                self.driver = None
            if self.synth:
                self.lib.delete_fluid_synth(self.synth)
                self.synth = None
            if self.settings:
                self.lib.delete_fluid_settings(self.settings)
                self.settings = None
        self.track_channels.clear()
        self.font_ids.clear()
        for h in self._dll_search_handles:
            try:
                h.close()
            except Exception:
                pass
        self._dll_search_handles.clear()
