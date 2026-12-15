# DoMIDICOMP v0.15 — Mixer, instrumentos y GM automático

Editor MIDI de escritorio para Windows, evolución de DoMIDICOMP v0.14. Conserva los proyectos `.mcp` y los dos modos de edición. La interfaz se ha reconstruido tomando como referencia la imagen de diseño aportada por el usuario.

## Inicio rápido

1. Extrae todo el ZIP a una carpeta nueva.
2. Si no tienes Python 3.10 o posterior, instala Python para Windows con Tkinter (la instalación estándar de python.org lo incluye). Ejecuta `INICIAR_WINDOWS.bat`. No se necesita Pillow ni ninguna dependencia pip para ejecutar la aplicación.
3. Para generar un ejecutable autónomo, ejecuta `CREAR_EXE_WINDOWS.bat` (requiere conexión a Internet para instalar PyInstaller). El resultado se guarda en `dist\DoMIDICOMP.exe`. El generador utiliza el manifiesto predeterminado de PyInstaller, como la versión 0.8.1 corregida. Los recursos gráficos y el icono se incluyen en el ejecutable.
4. Para usar SF2, copia la carpeta `fluidsynth_runtime` de una versión anterior o ejecuta `INSTALAR_MOTOR_SF2_WINDOWS.bat`. Consulta `INSTALAR_SF2.md`. Si mueves el EXE fuera de `dist`, conserva el runtime junto al EXE. No se incluyen DLL de FluidSynth; sí se incluye el banco GM TimGM6mb para exportación.
5. Abre `ejemplo.mcp` o importa un archivo MIDI. Guarda el trabajo en `.mcp` para conservar SoundFonts, escalas, efectos y colores. Los MIDI no contienen los ajustes propietarios del proyecto.

## Novedades de v0.15

- El Mixer solo se desplaza horizontalmente si las pistas superan el ancho visible. La rueda, las flechas y la barra comparten los mismos límites; se ajustan al borrar pistas o ampliar la ventana.
- Separador con previsualización: al arrastrar se mueve una línea, y al soltar se aplica el tamaño una sola vez. Evita redimensionar continuamente todos los controles. El Mixer sigue conservando sus tiras y posición.
- 16 instrumentos GM en celdas iguales, con iconos de 28×28 y desplazamiento propio si no caben. Se conservan las ocho asignaciones anteriores; se añaden violín, arpa, banjo, trompeta, trombón, saxofón, acordeón y timbales.
- Exportación GM automática: busca un SF2 GM completo del sistema o el indicado por `DOMIDICOMP_GM_SF2`, y usa el banco incluido TimGM6mb si no encuentra otro. No solicita un banco al usuario ni modifica las pistas. Windows usa normalmente gm.dls (no SF2), por lo que el timbre de exportación puede diferir del sintetizador WinMM. Se conservan las SF2 individuales. FluidSynth sigue siendo necesario, y FFmpeg para MP3/FLAC.

## Novedades de v0.14 conservadas

- Cuadrícula común a Mario Paint y Piano Roll: cambiar de editor ya no modifica 1/8 a 1/16. Se conserva la subdivisión elegida y la caché de la cuadrícula.
- Crear pista utiliza nombres únicos numerados (Piano, Piano (2), Piano (3)...). Las pistas antiguas con sufijos «(nueva)» no se renombran automáticamente; las nuevas derivadas de ellas reciben un nombre numérico. No se modifican las notas ni los presets originales.
- El botón «Exportar» y Ctrl+Mayús+S abren un selector de MIDI, WAV, MP3 o FLAC. El audio se sintetiza offline con FluidSynth, conserva los ajustes de mezcla y utiliza una cola de 3 segundos después de la última nota/eco. El proceso tiene progreso y cancelación y no sustituye el archivo de destino hasta completar la exportación.
- WAV: PCM16 estéreo, 44,1 kHz. MP3: 320 kb/s. FLAC: PCM16 sin pérdida. Para pistas GM sin SF2 asignada se selecciona automáticamente un banco GM de sustitución, sin cambiar el proyecto. MP3 y FLAC necesitan FFmpeg. Consulta `INSTALAR_EXPORTACION_AUDIO.md`.

## Mejoras de v0.13 conservadas

- 14 iconos exactos de la nueva hoja del usuario, incluida la lupa y los estados activos/inactivos del sol y la luna. Se conserva la hoja original en `assets/pixel/icon_sheet_original.png`. Cada píxel de la hoja ocupa un bloque 4×4; se recupera su tamaño nativo sin interpolación. Se conserva el logotipo.
- Mixer persistente: ocultar/mostrar no destruye controles, conserva la altura del panel y el desplazamiento horizontal. Los cambios de proyecto se sincronizan por ID de pista, actualizando valores y reconstruyendo solo las tiras nuevas o las que cambian de SoundFont.
- Los indicadores de actividad actualizan únicamente los segmentos que cambian. Se elimina el retardo artificial de 100 ms al recuperar el separador.
- Mediana de cinco reaperturas de un proyecto de 32 pistas: 441 ms en v0.12 frente a 30 ms en v0.13, con Tk/Xvfb en Linux. No es una medición de Windows.

## Funciones conservadas

- Nueva marca DoMIDICOMP, cabecera negra y botones rojo/verde/violeta/amarillo oscuro con los pictogramas de la referencia. Los iconos de instrumentos son pixel art, con nombres debajo; se mantienen las ocho categorías originales y se añaden ocho nuevas.
- Sol y luna seleccionan directamente el tema claro u oscuro; el botón central alterna ambos. Se conserva la preferencia de las versiones anteriores.
- Botones de pista con iconos de más y cruz, y Smart Scale con «Nota» y «Pista». Las ayudas aparecen al pasar el ratón.
- Mixer integrado: cada pista tiene su propio fondo, encabezado, borde y color de notas. Las notas de pistas no activas conservan su tono, atenuado. Pulsa el cuadrado de color junto al número de pista para cambiarlo. Se guarda en el proyecto y se puede deshacer.
- Faders pixelados: volumen con franjas de color; panorama rojo, reverb amarillo, eco verde y cola violeta/azul. El Mixer se oculta desde su propia barra; el botón «Mostrar Mixer» aparece abajo cuando está oculto. Ctrl+M funciona en ambos estados. La navegación horizontal sigue disponible y aparece una barra vertical si el panel es demasiado bajo.
- Indicadores MIDI L/R: representan una estimación de actividad según las notas enviadas, su velocidad, volumen y panorama. No son medidores de PCM, dB, saturación ni señal estéreo real. El motor WinMM no proporciona esa medición por pista. Los indicadores respetan mute/solo y se limpian al detener.
- Diseño adaptable: las barras se reorganizan en dos filas en ventanas estrechas; el Mixer mantiene su separador ajustable. Ctrl+0 recalcula la ventana para el escritorio actual. Se mantiene la configuración DPI anterior. Los 14 sprites de la nueva hoja se extraen a su cuadrícula nativa (32×32 o 48×48), sin interpolación ni deformación. Windows puede aplicar su propio escalado fraccionario a 125%, por lo que la cuadrícula física de la pantalla no está garantizada.

## Edición

Clic para añadir una nota, clic derecho para eliminar, arrastrar para mover. En Piano Roll, arrastra el borde de una nota para modificar su duración. Ctrl+Z/Ctrl+Y deshacer/rehacer, Ctrl+S guardar, Ctrl+O abrir, Ctrl+M Mixer, Ctrl+T tema, Ctrl+0 ajustar ventana. Smart Scale permite resaltar una escala, ajustar nuevas notas y corregir una nota o pista completa. Las asignaciones SF2, volumen, panorama, reverb, delay, mute y solo siguen siendo independientes por pista.

## Limitaciones

El Delay sigue siendo eco de notas MIDI, no un procesador de audio. WinMM puede compartir canales si hay más pistas que canales MIDI disponibles; FluidSynth permite un aislamiento mayor. La importación conserva las notas y parámetros básicos, pero no todos los eventos avanzados (por ejemplo, cambios de tempo/programa durante la canción). La reproducción real y la compilación EXE en Windows 11 aún requieren verificación en el equipo del usuario. La captura de la interfaz es de la aplicación ejecutada en un escritorio virtual Linux, no de un diseño generado ni de Windows real.

## Pruebas

93 pruebas automatizadas superadas en Linux con Tk/Xvfb, incluyendo la nueva exportación real de WAV, MP3 y FLAC, las pruebas de FluidSynth con un banco SF2 real, compatibilidad MIDI y MCP, colores, medidores MIDI, redimensionamiento, temas y navegación. Las pruebas gráficas requieren un escritorio; Pillow se usa solo en pruebas de recursos gráficos. Para repetirlas: `python -m pip install pillow` y `python -m unittest discover -v` desde esta carpeta. Algunas pruebas de FluidSynth se omiten si el motor o la SF2 de prueba no están disponibles.
