# Instalación de SoundFonts SF2 — DoMIDICOMP v0.15

El **editor** funciona con Python 3.10+ y sin bibliotecas Python adicionales.
Para **reproducir bancos SoundFont** necesita el sintetizador **FluidSynth 2.x** (biblioteca nativa de audio), además de uno o varios archivos `.sf2` elegidos por el usuario.

## Windows 10/11 (64 bits) — recomendado

1. Ejecuta **`INSTALAR_MOTOR_SF2_WINDOWS.bat`** una sola vez, mientras estés conectado a Internet.
2. El instalador descarga **FluidSynth 2.6.2 Windows x64** de su [repositorio oficial](https://github.com/FluidSynth/fluidsynth/releases/tag/v2.6.2) y lo descomprime en `fluidsynth_runtime/` dentro de esta carpeta. No modifica archivos del sistema.
3. Abre `INICIAR_WINDOWS.bat` y selecciona tu pista.
4. Pulsa **Elegir SF2…**, busca un banco `.sf2` y, si lo necesitas, pulsa **Cambiar preset…** para elegir un instrumento concreto del banco.
5. Puedes repetir los pasos 3–4 para cada pista con archivos SoundFont diferentes. ¡Sonarán simultáneamente!

El instalador **no descarga SoundFonts**: los bancos son archivos de muestras que tendrás que aportar por tu cuenta. Tampoco incorpora FluidSynth al ZIP, ya que se obtiene con el instalador opcional.

### Instalación manual

Descarga el archivo `fluidsynth-v2.6.2-win10-x64-cpp11.zip` desde la [página oficial de versiones](https://github.com/FluidSynth/fluidsynth/releases/tag/v2.6.2), extráelo completo en la carpeta `fluidsynth_runtime` junto a `app.py` (conservando todas las DLL incluidas y la estructura de directorios) y vuelve a abrir la aplicación.

Si Windows muestra un error de DLL, verifica que has descargado la versión **x64** y que los archivos `.dll` que vienen con FluidSynth permanecen juntos. No extraigas una DLL aislada de páginas de terceros. Puedes consultar la [web oficial de FluidSynth](https://www.fluidsynth.org/download/).

## ¿Cómo asignar bancos por instrumento?

- Elige **Piano**. En la barra `SOUNDFONT DE LA PISTA`, haz clic en **Elegir SF2…** y selecciona, por ejemplo, tu archivo `Piano.sf2`.
- Elige **Guitarra** y asigna otro archivo, por ejemplo `Guitarra.sf2`.
- Pulsa **Cambiar preset…** para elegir el instrumento disponible dentro de cada banco (número de banco y programa).
- Al volver a Piano o Guitarra verás su asignación particular. Puedes quitarla con **Quitar**.

Un archivo SF2 con un único sonido suele tener **banco 0, programa 0**. El editor lo detecta, en vez de obligar a usar el número General MIDI del icono de la pista.

**Importante:** una composición `.mcp` guarda las rutas de los bancos y los presets por pista. Los archivos `.mid` no contienen audio ni pueden incrustar SoundFonts; al exportar MIDI se guardan notas e instrumentos MIDI generales, no el contenido de los SF2. Guarda siempre el `.mcp` si quieres conservar los ajustes para este editor. Al mover un proyecto entre ordenadores, copia también sus SoundFonts. Las rutas se almacenan relativas al proyecto cuando es posible.

## Notas técnicas

- Cada pista con SF2 utiliza un canal propio dentro del sintetizador FluidSynth; permite mezclar SoundFonts distintos y kits de percusión independientes (hasta 16 pistas SF2 de percusión simultáneas).
- Las pistas sin SF2 siguen utilizando la salida MIDI de Windows, como en v0.1. Los instrumentos sin SF2 también pueden sonar a la vez que las pistas SF2, siempre que Windows disponga de un dispositivo de salida MIDI.
- FluidSynth se utiliza en tiempo real y para exportar audio offline. Consulta INSTALAR_EXPORTACION_AUDIO.md.
- En proyectos grandes, bancos SF2 muy pesados consumirán memoria RAM, especialmente si se cargan varios bancos diferentes.
- Esta actualización conserva la compatibilidad con proyectos `.mcp` creados en v0.1.
- El motor FluidSynth 2.6.2 se distribuye con su licencia original a través de la descarga oficial y no está incluido en el ZIP de DoMIDICOMP.

Para exportar audio de pistas GM, se usa automáticamente un banco SF2 GM del sistema o TimGM6mb incluido. No afecta a la reproducción WinMM. Consulta INSTALAR_EXPORTACION_AUDIO.md.
