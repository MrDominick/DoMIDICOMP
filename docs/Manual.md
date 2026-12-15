# DoMIDICOMP v0.17 — Manual breve

La v0.17 conserva las funciones musicales y la interfaz de la v0.16. En la edición final de Windows, abre el instalador offline o extrae la edición portable. El código y las herramientas de compilación se distribuyen aparte.

## Componer y editar

- Usa Nuevo, Abrir y Guardar para proyectos `.mcp`; Abrir también importa MIDI. El editor sencillo Mario Paint y Piano Roll comparten las notas y la subdivisión de cuadrícula.
- Selecciona un instrumento, crea una pista y coloca notas en la cuadrícula. Ajusta duración, velocidad, BPM, compás y zoom. Smart Scale permite resaltar y ajustar notas a la escala de la pista activa.
- El Mixer inferior permite ajustar volumen, panorama, reverb, eco MIDI, Mute, Solo, color y SoundFont por pista. Desplázalo horizontalmente si las pistas no caben; ajusta su altura arrastrando el separador.
- Los indicadores de actividad son estimaciones MIDI, no medidores de audio real. El Delay es eco de notas MIDI, no un efecto DSP de audio.

## Exportar

Pulsa Exportar o Ctrl+Mayús+S y elige MIDI, WAV, MP3 o FLAC. WAV es PCM estéreo 44,1 kHz/16 bits; MP3 es 320 kb/s; FLAC es sin pérdida. La exportación usa FluidSynth y el banco GM incluido cuando una pista no tiene SF2 propia; las SoundFonts personalizadas tienen prioridad. El timbre GM puede diferir del sintetizador WinMM. Se respetan volumen, panorama, reverb, eco, Mute y Solo. Los formatos comprimidos necesitan FFmpeg, incluido en el paquete final. Se añaden tres segundos de cola al audio; no hay normalización automática. Los eventos MIDI avanzados no importados no se recuperan al exportar.

## Archivos

`DoMIDICOMP.exe` debe permanecer junto a `recursos/` (intérprete integrado, interfaz y banco GM) y `runtime/` (FluidSynth y FFmpeg). `ejemplos/` contiene una composición MIDI y su proyecto. La edición instalada guarda el tema en el perfil de usuario; la portable lo guarda en `config/preferences.json` si la carpeta permite escritura. Las SoundFonts externas conservan sus rutas originales; vuelve a asignarlas si cambias de equipo.
