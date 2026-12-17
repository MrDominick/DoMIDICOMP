"""General MIDI names and instrument identification, independent of toolbar shortcuts."""
from __future__ import annotations

import re
import unicodedata

# Zero-based Program Change values. Each row is a GM family of eight instruments.
GM_NAMES = (
    "Piano acústico", "Piano brillante", "Piano de cola eléctrico", "Piano honky-tonk",
    "Piano eléctrico 1", "Piano eléctrico 2", "Clavecín", "Clavinet",
    "Celesta", "Glockenspiel", "Caja de música", "Vibráfono",
    "Marimba", "Xilófono", "Campanas tubulares", "Dulcémele",
    "Órgano de barras", "Órgano percusivo", "Órgano de rock", "Órgano de iglesia",
    "Armonio", "Acordeón", "Armónica", "Bandoneón",
    "Guitarra de nailon", "Guitarra de acero", "Guitarra de jazz", "Guitarra eléctrica limpia",
    "Guitarra apagada", "Guitarra saturada", "Guitarra distorsionada", "Armónicos de guitarra",
    "Bajo acústico", "Bajo eléctrico (dedos)", "Bajo eléctrico (púa)", "Bajo sin trastes",
    "Bajo slap 1", "Bajo slap 2", "Bajo sintetizado 1", "Bajo sintetizado 2",
    "Violín", "Viola", "Violonchelo", "Contrabajo",
    "Cuerdas trémolo", "Cuerdas pizzicato", "Arpa", "Timbales",
    "Conjunto de cuerdas 1", "Conjunto de cuerdas 2", "Cuerdas sintéticas 1", "Cuerdas sintéticas 2",
    "Coro ah", "Voces oh", "Voz sintética", "Golpe de orquesta",
    "Trompeta", "Trombón", "Tuba", "Trompeta con sordina",
    "Trompa", "Sección de metales", "Metales sintéticos 1", "Metales sintéticos 2",
    "Saxo soprano", "Saxo alto", "Saxo tenor", "Saxo barítono",
    "Oboe", "Corno inglés", "Fagot", "Clarinete",
    "Flautín", "Flauta", "Flauta dulce", "Flauta de Pan",
    "Botella soplada", "Shakuhachi", "Silbido", "Ocarina",
    "Solista 1 (cuadrada)", "Solista 2 (sierra)", "Solista 3 (calíope)", "Solista 4 (chiff)",
    "Solista 5 (charang)", "Solista 6 (voz)", "Solista 7 (quintas)", "Solista 8 (bajo y solista)",
    "Pad 1 (fantasía)", "Pad 2 (cálido)", "Pad 3 (polisintético)", "Pad 4 (coro)",
    "Pad 5 (arco)", "Pad 6 (metálico)", "Pad 7 (halo)", "Pad 8 (barrido)",
    "FX 1 (lluvia)", "FX 2 (banda sonora)", "FX 3 (cristal)", "FX 4 (atmósfera)",
    "FX 5 (brillo)", "FX 6 (duendes)", "FX 7 (ecos)", "FX 8 (ciencia ficción)",
    "Sitar", "Banjo", "Shamisen", "Koto", "Kalimba", "Gaita", "Fídula", "Shanai",
    "Campanilla", "Agogó", "Tambor de acero", "Caja china",
    "Tambor taiko", "Tom melódico", "Tambor sintético", "Platillo invertido",
    "Traste de guitarra", "Respiración", "Oleaje", "Pájaro",
    "Teléfono", "Helicóptero", "Aplausos", "Disparo",
)

# Also recognize explicit instrument names in English when a file lacks a program event.
_GM_EN = (
    "Acoustic Grand Piano|Bright Acoustic Piano|Electric Grand Piano|Honky-tonk Piano|"
    "Electric Piano 1|Electric Piano 2|Harpsichord|Clavinet|"
    "Celesta|Glockenspiel|Music Box|Vibraphone|Marimba|Xylophone|Tubular Bells|Dulcimer|"
    "Drawbar Organ|Percussive Organ|Rock Organ|Church Organ|Reed Organ|Accordion|Harmonica|Tango Accordion|"
    "Acoustic Guitar (nylon)|Acoustic Guitar (steel)|Electric Guitar (jazz)|Electric Guitar (clean)|"
    "Electric Guitar (muted)|Overdriven Guitar|Distortion Guitar|Guitar Harmonics|"
    "Acoustic Bass|Electric Bass (finger)|Electric Bass (pick)|Fretless Bass|"
    "Slap Bass 1|Slap Bass 2|Synth Bass 1|Synth Bass 2|"
    "Violin|Viola|Cello|Contrabass|Tremolo Strings|Pizzicato Strings|Orchestral Harp|Timpani|"
    "String Ensemble 1|String Ensemble 2|Synth Strings 1|Synth Strings 2|"
    "Choir Aahs|Voice Oohs|Synth Voice|Orchestra Hit|"
    "Trumpet|Trombone|Tuba|Muted Trumpet|French Horn|Brass Section|Synth Brass 1|Synth Brass 2|"
    "Soprano Sax|Alto Sax|Tenor Sax|Baritone Sax|Oboe|English Horn|Bassoon|Clarinet|"
    "Piccolo|Flute|Recorder|Pan Flute|Blown Bottle|Shakuhachi|Whistle|Ocarina|"
    "Lead 1 (square)|Lead 2 (sawtooth)|Lead 3 (calliope)|Lead 4 (chiff)|"
    "Lead 5 (charang)|Lead 6 (voice)|Lead 7 (fifths)|Lead 8 (bass + lead)|"
    "Pad 1 (new age)|Pad 2 (warm)|Pad 3 (polysynth)|Pad 4 (choir)|"
    "Pad 5 (bowed)|Pad 6 (metallic)|Pad 7 (halo)|Pad 8 (sweep)|"
    "FX 1 (rain)|FX 2 (soundtrack)|FX 3 (crystal)|FX 4 (atmosphere)|"
    "FX 5 (brightness)|FX 6 (goblins)|FX 7 (echoes)|FX 8 (sci-fi)|"
    "Sitar|Banjo|Shamisen|Koto|Kalimba|Bag pipe|Fiddle|Shanai|"
    "Tinkle Bell|Agogo|Steel Drums|Woodblock|Taiko Drum|Melodic Tom|Synth Drum|Reverse Cymbal|"
    "Guitar Fret Noise|Breath Noise|Seashore|Bird Tweet|Telephone Ring|Helicopter|Applause|Gunshot"
).split('|')


def normalized(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", text))


_BY_NAME = {normalized(name): i for names in (GM_NAMES, _GM_EN) for i, name in enumerate(names)}
_BY_NAME.update({
    'piano': 0, 'grand piano': 0, 'acoustic grand': 0, 'electric piano': 4, 'clavi': 7,
    'organ': 16, 'organo': 16, 'guitar': 24, 'guitarra': 24, 'acoustic guitar': 24,
    'guitarra acustica': 24, 'nylon guitar': 24, 'electric guitar': 27, 'guitarra electrica': 27,
    'bass': 32, 'bajo': 32, 'electric bass': 33, 'bajo electrico': 33, 'synth bass': 38,
    'violoncello': 42, 'double bass': 43, 'harp': 46, 'strings': 48, 'cuerdas': 48,
    'string ensemble': 48, 'choir': 52, 'coro': 52, 'brass': 61, 'metales': 61,
    'drum kit': -1, 'drums': -1, 'percussion': -1, 'bateria': -1, 'percusion': -1,
    'saxofon': 65, 'saxophone': 65, 'bagpipe': 109, 'sintetizador': 80,
})
for i in range(64, 68):
    _BY_NAME[normalized(_GM_EN[i] + 'ophone')] = i
    _BY_NAME[normalized(GM_NAMES[i].replace('Saxo', 'Saxofón'))] = i


def gm_search_name(program):
    return 'drums percussion bateria' if program == -1 else normalized(_GM_EN[program])


def named_program(*names):
    """No guessing by substring, pitch or velocity. Channel 10 is handled separately."""
    for name in names:
        key = normalized(name)
        if key in _BY_NAME:
            return _BY_NAME[key]
    return None


def gm_name(program, kit=0):
    if program == -1:
        return 'Percusión' if not kit else f'Percusión · kit {kit}'
    return GM_NAMES[program]


def gm_label(track):
    if track.gm_source == 'empty' and not track.notes:
        return 'Sin instrumento'
    name = gm_name(track.program, track.drum_kit)
    return name + (' (predet.)' if track.gm_source == 'default' else '')


def instrument_name(track):
    if track.soundfont_path:
        return track.sf2_name or f'Banco {track.sf2_bank} · {track.sf2_preset}'
    return gm_label(track)


def instrument_detail(track):
    if track.soundfont_path:
        return f'{instrument_name(track)} · Banco {track.sf2_bank} · Programa {track.sf2_preset}'
    if track.gm_source == 'empty' and not track.notes:
        return 'Sin instrumento · Pista de metadatos o vacía'
    source = {'name': ' · Identificado por nombre', 'default': ' · Sin programa MIDI'}.get(track.gm_source, '')
    bank = f' · Banco {track.midi_bank >> 7}:{track.midi_bank & 127}' if track.midi_bank else ''
    number = track.drum_kit if track.program == -1 else track.program
    return f'{gm_name(track.program, track.drum_kit)} · GM {number:03d}{bank}{source}'
