# DoMIDICOMP v0.18 — Offline & Portable Edition

## Estado de esta entrega

Este ZIP es el proyecto de desarrollo con los scripts para generar la distribución Windows x64, no una distribución binaria lista para usar. El entorno de preparación es Linux, sin acceso a los binarios Windows ni a un compilador Windows. Las pruebas locales se indican en `PRUEBAS_v0.18.txt`. La compilación Windows y la prueba en una máquina limpia sin Internet siguen pendientes. Los tamaños finales no se han medido. No se debe renombrar este ZIP como instalador offline.

## Opción A — Generar los dos paquetes en GitHub Actions

1. Extrae el ZIP. Crea un repositorio **privado** de GitHub, si no deseas publicar el código. Habilita GitHub Actions. Sube el contenido de la carpeta `DoMIDICOMP_v0.18` a la raíz del repositorio, incluida la carpeta oculta `.github/workflows/` (GitHub Desktop o `git add -A` son formas de conservarla).
2. En la pestaña **Actions**, selecciona **DoMIDICOMP 0.18 - Windows offline release** y pulsa **Run workflow** en la rama que contiene el proyecto. El proceso descarga y compila dependencias en un servidor Windows; no usa el PC del usuario final. Puede consumir minutos de Actions de tu cuenta.
3. Cuando la ejecución esté en verde, descarga el artefacto `DoMIDICOMP-v0.18-Windows-x64`. Dentro estarán el instalador, el ZIP portable, el informe de tamaños y los hashes SHA-256. Si falla, descarga `DoMIDICOMP-v0.18-diagnostics` si está disponible y consulta el registro de la ejecución. No distribuyas un resultado fallido.
4. Conserva también el paquete de fuentes FFmpeg/LAME y los avisos de licencia si redistribuyes los binarios. Revisa las licencias y fuentes correspondientes de todos los componentes antes de una publicación pública.

## Opción B — Compilar en un equipo Windows de desarrollo

Requiere Windows x64, Internet **solo para esta preparación**, Python 3.12 x64 con Tkinter, MSYS2 MINGW64, Inno Setup 6 (versión reciente) y espacio para compilar. Elige una ruta sin espacios para el árbol de compilación de MSYS2, por ejemplo `C:\dev\DoMIDICOMP_v0.18`. El equipo de desarrollo sí puede necesitar varios GB de espacio temporal; no es un requisito de instalación del programa final.

En la terminal MSYS2 MINGW64, desde la raíz del proyecto:

```bash
pacman -Syu
# Si MSYS2 pide cerrar la terminal, vuelve a abrirla y repite la actualización.
pacman -S --needed mingw-w64-x86_64-gcc mingw-w64-x86_64-nasm mingw-w64-x86_64-pkgconf make curl tar xz
bash build_tools/build_ffmpeg.sh
```

En PowerShell de Windows, desde la misma raíz:

```powershell
python -m pip install -r build_tools/requirements-build.txt
powershell -NoProfile -ExecutionPolicy Bypass -File .\build_tools\build_release.ps1
```

El script usa PyInstaller `onedir`, conserva las bibliotecas de audio locales, prueba la exportación, genera el instalador Inno Setup y prueba la instalación y desinstalación. Los paquetes aparecen en `release/` si todas las comprobaciones pasan. Los directorios `.build/` y `release/` son salidas generadas que se reemplazan en una nueva compilación; no guardes proyectos allí. El informe indica tamaños reales. No se aceptan paquetes o instalaciones de 1 GB o más. El objetivo de 150 MB instalado genera un aviso si se supera, no es una medición previa.

## Uso final (una vez generados los binarios)

**Instalador:** ejecuta `DoMIDICOMP_v0.18_Setup_x64.exe`. Elige carpeta (por defecto, una subcarpeta DoMIDICOMP junto al instalador), acceso directo opcional y si quieres abrirlo al terminar. No requiere privilegios de administrador por defecto. Incluye desinstalador. No hay descargas, pip, compilación ni instalación de Python en el sistema.

**Portable:** extrae todo `DoMIDICOMP_v0.18_Portable_x64.zip` a una carpeta escribible, incluso una memoria USB, y abre `DoMIDICOMP.exe`. Mantén las carpetas `recursos/` y `runtime/` junto al ejecutable. El archivo `portable.flag` hace que las preferencias se guarden en `config/`. Los proyectos y las SoundFonts personalizadas se guardan donde el usuario elija; las rutas absolutas de SF2 externas no se trasladan automáticamente entre PCs.

## Validación final recomendada

En Windows 11 x64 limpio o una máquina virtual, desactiva la conexión de red y comprueba la instalación, apertura, reproducción WinMM y SF2, exportación de los cuatro formatos, escalado al 125%, reapertura desde USB y desinstalación. Las pruebas automatizadas de compilación comprueban exportación real y carga local, pero no sustituyen esa prueba de red desconectada ni de audio en hardware real.

## Fuentes de los componentes

- PyInstaller: https://pyinstaller.org/en/stable/operating-mode.html
- Inno Setup: https://jrsoftware.org/isinfo.php
- FluidSynth: https://github.com/FluidSynth/fluidsynth/releases/tag/v2.6.3
- FFmpeg: https://ffmpeg.org/releases/
- LAME: https://sourceforge.net/projects/lame/files/lame/3.100/

## Actualización desde v0.17

Se conserva la corrección de rutas absolutas de `build_release.ps1` que permitió la compilación Windows de v0.17. Actualiza el código en el mismo repositorio y reemplaza `.github/workflows/windows-release.yml` por la versión nueva mediante el editor web si GitHub oculta la carpeta. Haz un commit en `main` e inicia un nuevo Run workflow (no Re-run de una ejecución anterior). El ID de Inno Setup no cambia, para conservar la ruta de actualización. Guarda tus proyectos antes de actualizar.
