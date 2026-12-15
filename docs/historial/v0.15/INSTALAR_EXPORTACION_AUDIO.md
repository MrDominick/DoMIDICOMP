# Exportar audio en DoMIDICOMP v0.15

## Preparación en Windows 11

1. Si FluidSynth ya funciona en tu versión anterior, copia la carpeta completa `fluidsynth_runtime` a la nueva carpeta del programa. Si no, ejecuta `INSTALAR_MOTOR_SF2_WINDOWS.bat`. Consulta `INSTALAR_SF2.md`.
2. No necesitas elegir una SoundFont GM. Se detectan bancos GM SF2 completos del sistema (o la ruta `DOMIDICOMP_GM_SF2` si la defines); si no hay ninguno se utiliza `assets/soundfonts/TimGM6mb.sf2`, incluido bajo GPL-2. Las SF2 personalizadas conservan prioridad. El banco GM no cambia las asignaciones del proyecto. El archivo `gm.dls` de Windows no se usa directamente porque no es SF2.
3. Para MP3 o FLAC, descarga una compilación Windows de FFmpeg con el codificador libmp3lame desde los enlaces de la página oficial: https://ffmpeg.org/download.html#build-windows. Extrae el paquete completo, y copia su carpeta `bin` a `ffmpeg_runtime/bin` junto a `app.py` (o junto al EXE). También puedes instalar FFmpeg en PATH o seleccionar manualmente `ffmpeg.exe` cuando el programa lo solicite. WAV y MIDI no necesitan FFmpeg.

Estructura sugerida:

```
DoMIDICOMP_v0.15/
  app.py
  fluidsynth_runtime/...
  ffmpeg_runtime/bin/ffmpeg.exe
  dist/DoMIDICOMP.exe     (si has generado el EXE)
```

No se incluyen los binarios de FluidSynth ni FFmpeg. Sí se incluye TimGM6mb, con licencia y atribución en `assets/soundfonts/`. No necesitas instalar bibliotecas Python adicionales para la exportación. Si mueves el EXE fuera de `dist`, conserva los runtimes junto a él o instala FFmpeg en PATH.

## Exportar

Pulsa **Exportar** (Ctrl+Mayús+S), selecciona el formato, indica FFmpeg si se solicita y elige el nombre de archivo. MIDI conserva el comportamiento anterior. WAV, MP3 y FLAC generan una mezcla estéreo de la composición completa, con tempo, notas, presets SF2, volumen, panorama, reverb, eco MIDI, Mute y Solo. La síntesis se realiza en un hilo de trabajo sin usar la salida de audio del PC. Se detiene la reproducción al empezar y el diálogo de progreso permite cancelar; el archivo anterior no se reemplaza si la operación falla o se cancela antes de finalizar.

| Formato | Ajuste |
|---|---|
| MIDI | Datos MIDI, no audio |
| WAV | PCM16, 44.100 Hz, 2 canales |
| MP3 | 320 kb/s, 44.100 Hz, 2 canales |
| FLAC | Sin pérdida, 44.100 Hz, 16 bits, 2 canales |

## Limitaciones

- Las pistas GM de Windows se sintetizan con la SF2 seleccionada automáticamente, no con el sintetizador WinMM. Por ello su timbre puede diferir de la reproducción original. Las pistas con SF2 propia conservan sus bancos y presets.
- Se añaden 3 segundos al final de la última nota o eco para permitir que decaiga la reverb y la envolvente. Una cola más larga puede quedar truncada. No se normaliza automáticamente; una mezcla muy alta puede saturar, por lo que conviene ajustar el volumen de las pistas.
- El Delay sigue siendo eco de notas MIDI, no DSP de audio. Los eventos avanzados que no se importaron al proyecto tampoco se recuperan al exportar.
- El render usa hasta 240 canales melódicos y 16 de percusión del sintetizador; la polifonía configurada es de 256 voces. Si falta un preset o una SF2, se muestra un error en vez de omitir la pista silenciosamente.
- MP3 y FLAC necesitan espacio temporal para el WAV intermedio. El audio se escribe por bloques y no se acumula la composición completa en RAM. La carga inicial de SF2 grandes puede tardar y no es interrumpible hasta que termine la llamada nativa.
- El render real se ha probado en Linux con FluidSynth y FFmpeg. La instalación de los binarios, la compilación EXE y la ejecución en Windows quedan pendientes de comprobar.
