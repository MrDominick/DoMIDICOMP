"""Conservative name recognition for SF2 presets (separate from MIDI import).

SF2 program numbers need not be General MIDI. Recognize actual names when
possible, use bank/program as a hint otherwise, and never analyse waveform
similarity. Nothing here changes the original GM program stored in a project.
"""
from functools import lru_cache
from instruments import named_program, normalized

# Common abbreviated spellings on GM-compatible and custom banks.
_ALIASES = {
    'piano 1':0, 'piano 2':1, 'piano 3':2, 'honky tonk':3,
    'e piano 1':4, 'e piano 2':5, 'epiano':4, 'epiano 1':4, 'epiano 2':5,
    'bright piano':1, 'musicbox':10, 'organ 1':16, 'organ 2':17, 'organ 3':18,
    'steel guitar':25, 'jazz guitar':26, 'clean guitar':27, 'guitar mutes':28,
    'overdrive guitar':29, 'distortionguitar':30, 'fingered bass':33, 'picked bass':34,
    'strings tremelo':44, 'strings tremolo':44, 'pizzicato':45, 'slow strings':49,
    'synth vox':54, 'solotrumpet':56, 'solo trumpet':56, 'mute trumpet':59,
    'french horns':60, 'sopsax':64, 'altosax':65, 'barisax':67, 'bari sax':67,
    'sop sax':64, 'square wave':80, 'saw wave':81, 'synth calliope':82,
    'chiffer lead':83, 'charang':84, 'solo vox':85, '5th saw wave':86,
    'bass lead':87, 'fantasia':88, 'warm pad':89, 'poly synth':90, 'space voice':91,
    'bowed glass':92, 'metal pad':93, 'halo pad':94, 'sweep pad':95,
    'icerain':96, 'goblin':101, 'echo drops':102, 'star theme':103,
    'shenai':111, 'tinker bell':112, 'steel drum':114, 'wood block':115,
    'fret noise':120, 'bird':123, 'telephone':124, 'gun shot':127,
    'clarinete':71, 'french horn':60, 'alto saxophone':65,
    'soprano saxophone':64, 'tenor saxophone':66, 'baritone saxophone':67,
    'acoustic grand piano':0, 'grand':0,
}
# More specific terms before broad ones. Substrings only at whole-word boundaries.
# Include names that commonly appear with a vendor name / articulation suffix.
_TERMS = sorted({
    **{k:v for k,v in _ALIASES.items() if k != "grand"},
    'electric piano':4,'piano electrico':4,'grand piano':0,'piano acustico':0,
    'piano':0,'harpsichord':6,'clavinet':7,'celesta':8,'glockenspiel':9,
    'music box':10,'vibraphone':11,'vibrafono':11,'marimba':12,'xylophone':13,
    'xilofono':13,'tubular bells':14,'dulcimer':15,
    'church organ':19,'reed organ':20,'organ':16,'organo':16,'accordion':21,
    'acordeon':21,'harmonica':22,'armonica':22,'bandoneon':23,
    'nylon guitar':24,'guitar nylon':24,'guitar steel':25,'electric guitar':27,
    'guitarra electrica':27,'guitar':24,'guitarra':24,
    'fretless bass':35,'synth bass':38,'slap bass':36,'electric bass':33,
    'double bass':43,'contrabass':43,'contrabajo':43,'bass':32,'bajo':32,
    'violin':40,'viola':41,'cello':42,'violoncello':42,'violonchelo':42,
    'tremolo strings':44,'pizzicato strings':45,'harp':46,'arpa':46,
    'timpani':47,'timbales':47,'string ensemble':48,'strings':48,'cuerdas':48,
    'choir':52,'coro':52,'voice oohs':53,'choir aahs':52,'synth voice':54,
    'orchestra hit':55,'trumpet':56,'trompeta':56,'trombone':57,'trombon':57,
    'tuba':58,'french horn':60,'brass':61,'metales':61,
    'soprano sax':64,'alto sax':65,'tenor sax':66,'baritone sax':67,
    'saxophone':65,'saxofon':65,'sax':65,'oboe':68,'english horn':69,
    'bassoon':70,'fagot':70,'clarinet':71,'clarinete':71,
    'piccolo':72,'pan flute':75,'flute':73,'flauta':73,'recorder':74,
    'shakuhachi':77,'whistle':78,'ocarina':79,'lead':80,'pad':88,
    'sitar':104,'banjo':105,'shamisen':106,'koto':107,'kalimba':108,
    'bagpipe':109,'fiddle':110,'agogo':113,'taiko':116,'tom':117,
    'cymbal':119,'drum kit':-1,'drumkit':-1,'drums':-1,'percusion':-1,
    'percussion kit':-1,'bateria':-1,
}.items(), key=lambda item: (-len(item[0].split()), -len(item[0]), item[0]))


@lru_cache(maxsize=4096)
def sound_name_program(name):
    """Recognize the timbre of descriptive preset names, including suffixes."""
    key = normalized(name or '')
    exact = named_program(name or '')
    if exact is not None:
        return exact
    if key in _ALIASES:
        return _ALIASES[key]
    padded = ' ' + key + ' '
    for term, program in _TERMS:
        if ' ' + term + ' ' in padded:
            return program
    return None


def instrument_group(program):
    """Musically related subfamilies, also used to choose editor symbols."""
    if program == -1: return 'drums'
    if 0 <= program <= 7: return 'piano'
    if 8 <= program <= 15: return 'mallet'
    if 16 <= program <= 20: return 'organ'
    if 21 <= program <= 23: return 'accordion'
    if 24 <= program <= 31: return 'guitar'
    if 32 <= program <= 39: return 'bass'
    if 40 <= program <= 43 or program == 110: return 'violin'
    if program in (46, 107): return 'harp'
    if program == 47: return 'timpani'
    if program in (44,45,48,49,50,51): return 'strings'
    if 52 <= program <= 54: return 'voice'
    if program in (56,59): return 'trumpet'
    if program == 57: return 'trombone'
    if 58 <= program <= 63: return 'brass'
    if 64 <= program <= 67: return 'sax'
    if 68 <= program <= 71 or program == 111: return 'reed'
    if 72 <= program <= 79 or program == 109: return 'flute'
    if 80 <= program <= 87: return 'lead'
    if 88 <= program <= 95: return 'pad'
    if program in (104,105,106): return 'banjo'
    if program == 108 or 112 <= program <= 115: return 'mallet'
    if 116 <= program <= 119: return 'timpani'
    if program == 55 or 96 <= program <= 103 or 120 <= program <= 127: return 'fx'
    return 'note'


def related_group(program):
    """Broader related sounds; not based on adjacency of unrelated GM slots."""
    group = instrument_group(program)
    for broad, members in (
        ('keys', ('piano','organ','accordion')),
        ('plucked', ('guitar','bass','banjo','harp')),
        ('strings', ('violin','strings')),
        ('brass', ('trumpet','trombone','brass')),
        ('winds', ('reed','sax','flute')),
        ('synth', ('lead','pad')),
        ('mallets', ('mallet','timpani')),
    ):
        if group in members:
            return broad
    return group


def track_sound_program(track):
    """Effective approximate instrument; SF2 bank 128 signifies a drum kit."""
    if not track.soundfont_path:
        return track.program
    if track.sf2_bank == 128:
        return -1
    named = sound_name_program(track.sf2_name)
    if named is not None and named != -1:
        return named
    # GM-style bank 0 programs are a useful fallback. Non-standard banks
    # with opaque names have no reliable instrument classification.
    if track.sf2_bank == 0:
        return track.sf2_preset
    return track.program if track.program != -1 else None
