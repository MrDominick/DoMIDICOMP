"""Time display and editable transport position (constant project tempo)."""
import re
from decimal import Decimal
from midi_core import PPQ


def ticks_to_seconds(ticks, bpm):
    return int(ticks) * 60 / (bpm * PPQ)


def format_time(ticks, bpm):
    # Round to centiseconds. Minutes may exceed 59 for a long composition.
    cs = max(0, round(ticks_to_seconds(ticks, bpm) * 100))
    mins, rest = divmod(cs, 6000)
    secs, frac = divmod(rest, 100)
    return f'{mins:02d}:{secs:02d}.{frac:02d}'


def parse_time(value, bpm):
    """Accept seconds, M:SS.cc, or H:MM:SS.cc, with decimal comma or dot."""
    value = value.strip().replace(',', '.')
    if not re.fullmatch(r'[0-9]{1,9}(?::[0-9]{1,2}){0,2}(?:\.[0-9]{1,6})?', value):
        raise ValueError('Usa MM:SS.cc, H:MM:SS o segundos.')
    fields = [Decimal(part) for part in value.split(':')]
    if any(field >= 60 for field in fields[1:]):
        raise ValueError('Los minutos y segundos tras ":" deben ser menores de 60.')
    seconds = sum(field * 60 ** i for i, field in enumerate(reversed(fields)))
    return round(seconds * bpm * PPQ / 60)
