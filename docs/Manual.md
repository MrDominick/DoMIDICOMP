# DoMIDICOMP v0.24

## Símbolos de notas en Mario Paint

Las notas presentan 23 símbolos pixel art originales según el instrumento o
la familia instrumental (teclados, guitarra, bajo, cuerdas, viento, percusión,
sintetizadores, etc.). Cada símbolo conserva el color de su pista y su cola
de duración. Las pistas con una familia compartida usan el mismo dibujo,
pero mantienen su color individual. El botón de color en la cabecera del
mixer muestra el símbolo correspondiente. Sigue siendo un botón de color.

Los dibujos usan 9 × 9 píxeles y se duplican a 18 × 18 mediante escalado
entero de vecino más próximo cuando caben en la cuadrícula. Con divisiones
densas o zoom bajo usan el original de 9 × 9. El modo Piano Roll sigue
representando notas con bloques. Al cambiar de instrumento, aplicar una SF2
o volver a GM, los símbolos se actualizan automáticamente. Para bancos SF2
personalizados con nombres no reconocibles se usa una aproximación basada
en la numeración GM o en el instrumento original; no se analiza el audio.

## Recomendación de instrumentos SoundFont

Al abrir el selector de una SF2 nueva se preselecciona el preset recomendado.
La línea Sugerencia muestra por qué se eligió. Usa el nombre del preset
anterior, equivalencias de nombres (español/inglés), banco y programa y
familias similares. Si reabres la misma SF2 se conserva la posición del
preset actual. Los kits de percusión se distinguen de los presets melódicos.
Cuando no hay una coincidencia fiable, el selector lo avisa.

Ejemplo: una pista GM de clarinete (programa 071) conserva ese sonido si el
nuevo banco tiene un clarinete en un número diferente. Si solo existe un
oboe u otro viento relacionado, se puede recomendar ese instrumento. Para
un archivo GM compatible se conserva el programa exacto. Los 128 programas
de la SF2 GM incluida están comprobados.

La recomendación se basa en los metadatos de los presets, no garantiza
similitud acústica de una SF2 arbitraria. Elige otro preset si lo prefieres,
pulsa Aplicar para confirmar o Cancelar para conservar la asignación.
El programa GM original de la pista no se sobrescribe, por lo que la
exportación MIDI y la opción de volver a GM mantienen su comportamiento.


## Reproducción, pausa y posición

- Pulsa **Reproducir** o Espacio para escuchar desde la posición del cursor. Pulsa **Pausar** o Espacio para mantener la posición y la ventana del editor. Reanuda con Reproducir. Una nota sostenida que atraviesa la posición se vuelve a activar y termina en su instante original (no se conserva la fase de la envolvente del sintetizador).
- **Detener** (o Esc fuera del campo de tiempo) para la reproducción, pone el contador a cero y desplaza el editor al inicio.
- En **TIEMPO**, el campo superior muestra la posición actual y la línea inferior la duración real de la composición. Esta duración incluye las notas de eco MIDI y no incluye la cola de reverberación/liberación del sintetizador ni los compases vacíos de reserva.
- Escribe una posición en el campo superior y pulsa Intro. Por ejemplo, `01:23.50`, `83.5` o `0:01:23.50`; también se admite coma decimal. Esc cancela la edición del tiempo. Se puede navegar por el área de edición vacía sin añadir notas, hasta el límite de la cuadrícula.
- Haz clic en la regla de compases o selecciona una nota para mover el cursor. Al navegar por la regla o por el campo de tiempo durante la reproducción, esta continúa desde el nuevo momento si hay notas por reproducir.
- Al llegar al final, el cursor permanece allí. Reproducir desde el final exacto comienza de nuevo; si has navegado más allá de la composición, primero selecciona una posición válida.
- El contador se actualiza al cambiar el BPM o las notas. Al editar el BPM durante la reproducción, esta se reanuda en el mismo tick con el tempo nuevo. El proyecto conserva el modelo de tempo único de las versiones anteriores.
- El deslizador **Zoom** regula la escala horizontal de ambos modos de edición. En ventanas estrechas sus elementos conservan tamaños enteros de píxel y se ajustan para reservar espacio al editor.


## Reconocer los instrumentos de un MIDI

Abre un archivo MIDI tipo 0 o 1 con división PPQ. El nombre del instrumento aparece bajo **INSTRUMENTOS** y en la segunda línea de cada pista del mixer. El número del programa se muestra de 000 a 127. En listas que empiezan en 1, suma uno a ese número.

- La aplicación interpreta los mensajes de cambio de programa y selección de banco. Los 16 iconos son accesos rápidos al catálogo de 128 programas General MIDI. El canal 10 se interpreta como percusión.
- Cuando un canal cambia de instrumento, el mixer agrupa las notas según el sonido que tenían al comenzar. Si vuelve al mismo sonido, reutiliza la pista. Puede asignar otro canal de salida libre a los instrumentos separados.
- Si falta el programa, busca un nombre reconocible en los metadatos de instrumento o de pista. Si no puede identificarlo, indica **Piano acústico (predet.)**. Las pistas vacías o de dirección sin programa aparecen como **Sin instrumento**.
- El nombre editable de la pista es independiente del sonido. Puedes llamar a una pista «Melodía» y conservar «Clarinete» como instrumento. Pasa el ratón sobre el sonido para consultar los datos completos.
- Pulsa el nombre bajo **INSTRUMENTOS** para cambiar la pista activa, o el de una pista del mixer para cambiar solo esa pista. En General MIDI puedes buscar en español o en inglés. Los iconos de la barra superior siguen seleccionando o creando pistas.

**Prueba rápida.** Abre `ejemplos/Instrumentos_v020.mid`. Sus cinco canales originales producen seis pistas. Escucha cómo el oboe toma el relevo del clarinete al comenzar el quinto compás. Las otras pistas son marimba, violonchelo, caja de música y percusión.

## Elegir un sonido de una SoundFont

1. Pulsa **SF2** en la pista que quieres cambiar y abre un archivo SF2 o SF3 compatible. La aplicación propone un sonido del propio archivo según la selección anterior o el instrumento MIDI.
2. En **Elegir instrumento**, busca un nombre o programa, elige un banco o escribe una combinación como `128:008`. Los nombres de los sonidos aparecen tal como figuran en la SoundFont. Un mismo programa puede sonar distinto en dos bancos.
3. Pulsa **Aplicar**, haz doble clic en una fila o confirma con Intro. **Cancelar** o Esc conserva la configuración anterior. Ctrl+Z deshace el cambio de archivo e instrumento en un solo paso.
4. Usa **Preset** o el nombre del sonido para elegir otro instrumento del mismo archivo. **GM** recupera el programa MIDI de la pista.

Guarda el proyecto en `.mcp` para conservar la ruta de la SoundFont, su banco y el instrumento elegido. Si trasladas el proyecto, lleva también sus bancos externos. El formato MIDI conserva el programa General MIDI de referencia. Para compartir el sonido concreto de la SoundFont, exporta audio.

## Componer y mezclar

- Ambos editores comparten las notas y la subdivisión de la cuadrícula. Ajusta duración, velocidad, BPM, compás y zoom. Smart Scale permite resaltar y ajustar notas a la escala de la pista activa.
- Selecciona una pista por su número, cambia su color con el círculo y edita su nombre en el recuadro. El volumen vertical y los indicadores de actividad MIDI están a la izquierda. A la derecha tienes Mute, Solo, PAN, REV, ECO y COLA. Delay produce repeticiones de notas MIDI.
- Las pistas mantienen el tamaño de 204 × 264 píxeles y el área intermedia libre. Ctrl+M muestra u oculta el mixer. Arrastra la separación para cambiar la altura. Si falta espacio, usa la barra vertical para llegar a Delay.
- En la salida MIDI de Windows hay 15 canales melódicos y uno de percusión. Cuando se comparten canales, los controles de mezcla y los timbres simultáneos pueden interferir. Las variaciones de bancos específicos de otros fabricantes dependen del sintetizador.

## Exportar

Pulsa **Exportar** o Ctrl+Mayús+S y elige MIDI, WAV, MP3 o FLAC. WAV es PCM estéreo de 44,1 kHz y 16 bits. MP3 usa 320 kb/s y FLAC comprime sin pérdida. La exportación de audio usa FluidSynth y el banco GM disponible para pistas sin SoundFont propia. Si el banco no contiene una variación solicitada se usa el sonido GM base. El timbre puede diferir de la salida de Windows.

El audio respeta volumen, panorama, reverb, eco, Mute y Solo. Incluye tres segundos de cola. La importación conserva el primer tempo y el primer compás. El editor no reproduce toda la automatización ni los mensajes exclusivos de fabricantes.

## Resolución y escala de Windows

DoMIDICOMP v0.24 solicita un contexto DPI por monitor antes de crear la ventana en Windows 10/11. Su interfaz usa los píxeles reales disponibles y fija la conversión de texto de Tk a los 96 ppp del diseño. En Full HD a 125 %, los iconos pixel art, la cuadrícula y las pistas del mixer conservan sus tamaños del diseño al 100 %. La barra de transporte usa los iconos de sol y luna de 48 píxeles en Full HD. En ventanas de al menos 2400 × 1300 píxeles, esos sprites pueden ampliarse al doble exacto. Los diálogos del sistema y la barra de título siguen la configuración de Windows.

Maximiza para aprovechar el espacio de composición. El mixer mantiene su altura inicial de hasta 330 píxeles, ajustable por su separador. Ctrl+M oculta o muestra el mixer y Ctrl+0 recalcula la ventana según el área de trabajo disponible. Al cambiar la escala de Windows con el programa abierto, reinicia DoMIDICOMP si fuera necesario. Evita la anulación de escala PPP en las propiedades de compatibilidad del ejecutable. En sistemas Windows antiguos se utiliza el modo de DPI disponible más cercano al diseño.

## Tipografías y archivos

Los rótulos pixel art aparecen al abrir el programa, sin descargas. Qager se usa en las acciones, Qaroxe en los encabezados, Tiny Islanders en los modos de edición y Wayfarer's Toy Box en la versión. El programa contiene los rótulos completos renderizados para esta interfaz de uso personal. Conserva los textos editables y los datos de las pistas en fuentes del sistema.

Los botones cambian de tonalidad al pasar el puntero o al mantenerlos pulsados. Los modos Mario Paint y Piano Roll, el tema y el instrumento seleccionados, así como Mute y Solo activos, muestran un contorno iluminado. El botón central entre el sol y la luna indica el tema que está activo (CLARO u OSCURO). Puedes pulsarlo para alternar el tema y su tamaño permanece fijo.

Los rótulos están disponibles desde el arranque. Las fuentes locales que ya estaban configuradas se conservan. Se retiró el botón de importación de fuentes de la barra superior y su atajo.

Mantén el ejecutable junto a `recursos/` y `runtime/`. En la edición instalada las preferencias se guardan en el perfil del usuario. La edición portable usa `config/` junto al ejecutable. El banco GM y los componentes de audio vienen incluidos en los paquetes de Windows generados.
