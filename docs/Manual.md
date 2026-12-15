# DoMIDICOMP v0.18 — Manual breve

La v0.18 conserva las funciones musicales y el sistema de distribución de la v0.17, con una interfaz renovada. En la edición final de Windows, abre el instalador offline o extrae la edición portable. El código y las herramientas de compilación se distribuyen aparte.

## Componer y editar

- Usa Nuevo, Abrir y Guardar para proyectos `.mcp`; Abrir también importa MIDI. El editor sencillo Mario Paint y Piano Roll comparten las notas y la subdivisión de cuadrícula.
- Selecciona un instrumento, crea una pista y coloca notas en la cuadrícula. Ajusta duración, velocidad, BPM, compás y zoom. Smart Scale permite resaltar y ajustar notas a la escala de la pista activa.
- El Mixer inferior permite ajustar volumen, panorama, reverb, eco MIDI, Mute, Solo, color y SoundFont por pista. Desplázalo horizontalmente si las pistas no caben; ajusta su altura arrastrando el separador.
- Los indicadores de actividad son estimaciones MIDI, no medidores de audio real. El Delay es eco de notas MIDI, no un efecto DSP de audio.

## Exportar

Pulsa Exportar o Ctrl+Mayús+S y elige MIDI, WAV, MP3 o FLAC. WAV es PCM estéreo 44,1 kHz/16 bits; MP3 es 320 kb/s; FLAC es sin pérdida. La exportación usa FluidSynth y el banco GM incluido cuando una pista no tiene SF2 propia; las SoundFonts personalizadas tienen prioridad. El timbre GM puede diferir del sintetizador WinMM. Se respetan volumen, panorama, reverb, eco, Mute y Solo. Los formatos comprimidos necesitan FFmpeg, incluido en el paquete final. Se añaden tres segundos de cola al audio; no hay normalización automática. Los eventos MIDI avanzados no importados no se recuperan al exportar.

## Archivos

`DoMIDICOMP.exe` debe permanecer junto a `recursos/` (intérprete integrado, interfaz y banco GM) y `runtime/` (FluidSynth y FFmpeg). `ejemplos/` contiene una composición MIDI y su proyecto. La edición instalada guarda el tema en el perfil de usuario; la portable lo guarda en `config/preferences.json` si la carpeta permite escritura. Las SoundFonts externas conservan sus rutas originales; vuelve a asignarlas si cambias de equipo.

## Apariencia Pixel Art (v0.18)

- Los 14 iconos originales conservan sus PNG nativos. Tk crea versiones 2× con `PhotoImage.zoom(2, 2)` (Nearest Neighbor entero, sin suavizado). Los nueve iconos de 32 px de acciones, edición y zoom se muestran a 64 px. Luna, sol y Mixer tienen versiones 96 px en ventanas amplias (desde 1500×800); en espacios más reducidos y en el navegador interno del Mixer se conservan a 48 px para no sacrificar el editor. Windows puede aplicar un escalado final fraccionario al escritorio.
- Los 16 instrumentos mantienen sus cuadros uniformes, con tonos azules más claros, texto oscuro y borde de selección contrastado. Los nombres, campos editables, notas, BPM y faders conservan tipografía convencional.
- Botón **Aa** en la barra superior (o Ctrl+Mayús+F): selecciona los cuatro ZIP originales (`qager-font.zip`, `qaroxe-font.zip`, `tiny-islanders-font.zip`, `wayfarers-toy-box-font.zip`) y reinicia DoMIDICOMP. Se aplican Qager a acciones, Qaroxe a encabezados, Tiny Islanders a los modos de edición y Wayfarer's Toy Box a la versión. No se requiere Internet ni instalar fuentes en el sistema. Las fuentes Qager y Qaroxe no contienen los caracteres acentuados españoles, por lo que se reservan para etiquetas sin acentos.
- Las fuentes adjuntas son de uso no comercial; no se redistribuyen en este kit ni en los instaladores. La importación reconoce las versiones exactas mediante SHA-256 y guarda una copia local en `ui_fonts/` junto a las preferencias (en la edición portable, `config/ui_fonts/`). Si no se importan o no pueden cargarse, se utiliza una fuente monoespaciada del sistema. Para volver a la fuente de respaldo, cierra el programa y elimina los archivos importados de esa carpeta. Respeta las licencias originales; no publiques las fuentes con el programa.
