"""Original 9x9 pixel glyphs for the simple editor; no font/rendering dependency.

X = edge, # = track hue, + = highlight, . = transparent.
Use the same tiny symbol in the mixer color button for a visual legend.
"""
from sound_identity import instrument_group, track_sound_program

# Compact original silhouettes, with distinct shapes even without color.
GLYPHS = {
 'piano': (
  '.........',
  '.XXXXXXX.',
  '.X+###+X.',
  '.X#X#X#X.',
  '.X#X#X#X.',
  '.X+###+X.',
  '.X##+##X.',
  '.XXXXXXX.',
  '.........'),
 'mallet': (
  '.........',
  '...XXX...',
  '..X+##X..',
  '..X###X..',
  '.X#####X.',
  'X#######X',
  'XXXXXXXXX',
  '....X....',
  '.........'),
 'organ': (
  '.XX......',
  '.X#XXX...',
  '.X#X#XXX.',
  '.X#X#X#X.',
  '.X#X#X#X.',
  '.X+#+#XX.',
  '.X#####X.',
  '.XXXXXXX.',
  '.........'),
 'accordion': (
  '.........',
  '.XX...XX.',
  '.X#XXX#X.',
  '.X#X#X#X.',
  '.X+X+X+X.',
  '.X#X#X#X.',
  '.X#XXX#X.',
  '.XX...XX.',
  '.........'),
 'guitar': (
  '.......XX',
  '......X#X',
  '.....X#X.',
  '..XX.X#..',
  '.X##X#X..',
  'X##+XX...',
  'X##X#X...',
  '.X###X...',
  '..XXX....'),
 'bass': (
  '.......XX',
  '......X#X',
  '.....X#X.',
  '....X#X..',
  '...X#X...',
  '.XX#X....',
  'X#+#XX...',
  'X####X...',
  '.XXXX....'),
 'violin': (
  '....XX...',
  '....X#X..',
  '....X#X..',
  '..XXX#X..',
  '.X##+#X..',
  '..X##X...',
  '.X##+#X..',
  '.X####X..',
  '..XXXX...'),
 'harp': (
  '......XX.',
  '.....X#X.',
  '....X+#X.',
  '...X#+#X.',
  '..X+#+#X.',
  '.X#+#+#X.',
  '.X#####X.',
  '.XXXXXXX.',
  '.........'),
 'timpani': (
  '.........',
  '.XXXXXXX.',
  'X+++++++X',
  'XXXXXXXXX',
  '.X#####X.',
  '.X#####X.',
  '..X###X..',
  '...XXX...',
  '..X...X..'),
 'strings': (
  '....XX...',
  '...X+#X..',
  '...X##X..',
  '.XXX##X..',
  'X##X##XXX',
  'X++#XX##X',
  'X####X++X',
  '.XXXX###X',
  '.....XXX.'),
 'voice': (
  '.........',
  '...XXX...',
  '..X+##X..',
  '..X###X..',
  '..X###X..',
  '...XXX...',
  '.X..X..X.',
  '..XXXXX..',
  '....X....'),
 'trumpet': (
  '.........',
  '....X..XX',
  '...X#XX#X',
  'XXX####+X',
  'X##XXXXX.',
  '.X##X....',
  '..XX.....',
  '.........',
  '.........'),
 'trombone': (
  '.........',
  '......XXX',
  '..XXXX+#X',
  'XX####+#X',
  'X##XXXXXX',
  'X#X......',
  'X#XXXXX..',
  '.XXXXXX..',
  '.........'),
 'brass': (
  '.........',
  '...XX....',
  '..X##X.XX',
  '.X#X#XX#X',
  'X#X.X##+X',
  'X#X.X###X',
  '.X###XXX.',
  '..XXX....',
  '.........'),
 'sax': (
  '...XXX...',
  '..X##X...',
  '..X#X....',
  '..X+X....',
  '..X#X.XX.',
  '..X+XX#X.',
  '..X####X.',
  '...X##X..',
  '....XX...'),
 'reed': (
  '....XX...',
  '....X#...',
  '...X+X...',
  '...X#X...',
  '...X+X...',
  '...X#X...',
  '..X##X...',
  '.X####X..',
  '.XXXXXX..'),
 'flute': (
  '.........',
  '.........',
  '.XXXXXXX.',
  'XX+###+XX',
  'X##X#X##X',
  'XXXXXXXXX',
  '.........',
  '.........',
  '.........'),
 'lead': (
  '.........',
  '...XX....',
  '..X#+X...',
  'XX#X#X...',
  'X+#X#X.XX',
  'XXX.X#X#X',
  '....X+#X.',
  '.....XX..',
  '.........'),
 'pad': (
  '.........',
  '...XXX...',
  '.XX+##XX.',
  'X+######X',
  'X#++++##X',
  'X####++#X',
  '.XX####X.',
  '...XXXX..',
  '.........'),
 'banjo': (
  '.......XX',
  '......X#X',
  '.....X#X.',
  '...XX#X..',
  '.XX+XX...',
  'X+##+#X..',
  'X##+##X..',
  '.X###X...',
  '..XXX....'),
 'drums': (
  '.........',
  '.X.....X.',
  '..X...X..',
  '.XXXXXXX.',
  'X+++++++X',
  'X###X###X',
  'X#X###X#X',
  '.XXXXXXX.',
  '.........'),
 'fx': (
  '....X....',
  '...X#X...',
  '...X+X...',
  'XXX##+XXX',
  'X+######X',
  '.XXX#XXX.',
  '...X+X...',
  '...X#X...',
  '....X....'),
 'note': (
  '.....XXX.',
  '.....X+XX',
  '.....X##X',
  '.....X#X.',
  '.....X#..',
  '..XXXX#..',
  '.X+###X..',
  '.X####X..',
  '..XXXX...'),
}


def symbol_for_track(track):
    program = track_sound_program(track)
    return instrument_group(program) if program is not None else 'note'


def sprite_scale(cell_width, row_height):
    # At high density choose the original 9x9, not a resampled sprite.
    return 2 if cell_width >= 20 and row_height >= 20 else 1


def sprite_edge(fill, theme):
    from visual_theme import mix_hex
    # Keep outline hue tied to the track, not a pure white border that
    # overwhelms tiny colored interiors in the dark theme.
    return mix_hex(fill, '#ffffff' if theme == 'dark' else '#101b2d',
                   .42 if theme == 'dark' else .58)


def make_sprite(master, symbol, fill, edge, scale=1):
    """One cached Tk image per style; exact nearest-neighbour integer zoom."""
    import tkinter as tk
    from visual_theme import mix_hex
    pixels = GLYPHS[symbol]
    image = tk.PhotoImage(master=master,width=9,height=9)
    colors = {'X':edge, '#':fill, '+':mix_hex(fill, '#ffffff', .38)}
    # Draw contiguous same-color runs; transparency is the default.
    for y,row in enumerate(pixels):
        x=0
        while x < 9:
            char=row[x]
            stop=x+1
            while stop < 9 and row[stop] == char:
                stop += 1
            if char != '.':
                image.put(colors[char], to=(x,y,stop,y+1))
            x=stop
    return image.zoom(scale,scale) if scale != 1 else image
