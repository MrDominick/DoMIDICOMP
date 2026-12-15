# Corrección del error Side-by-Side al iniciar DoMIDICOMP.exe

La compilación anterior pasaba `midi_composer.manifest` a PyInstaller. El elemento `gdiScaling` estaba declarado en el espacio de nombres de Windows 2005, pero Windows exige el espacio de nombres `http://schemas.microsoft.com/SMI/2017/WindowsSettings`.

En esta corrección:

- `midi_composer.manifest` tiene los espacios de nombres correctos.
- `CREAR_EXE_WINDOWS.bat` ya no incrusta ese manifiesto personalizado; utiliza el manifiesto predeterminado de PyInstaller para evitar errores de activación Side-by-Side.
- `dpi_support.py` sigue solicitando `DPI_AWARENESS_CONTEXT_UNAWARE_GDISCALED` antes de crear la ventana Tk, por lo que se mantiene la compatibilidad de escala de Windows 11.
- El script borra `build`, `dist` y `DoMIDICOMP.spec` antes de compilar, para no reutilizar una configuración antigua.

## Cómo generar el EXE corregido

1. Descomprime este paquete en una carpeta nueva.
2. Ejecuta `CREAR_EXE_WINDOWS.bat`.
3. Espera a que indique que la compilación terminó correctamente.
4. Ejecuta el archivo recién creado en `dist\DoMIDICOMP.exe`.

No reutilices el EXE antiguo de la carpeta `dist` de la versión anterior. Este paquete no requiere descargar DLL sueltas ni instalar redistribuibles de páginas de terceros.

Nota: la compilación de un ejecutable Windows debe ejecutarse en Windows. En este entorno se pueden validar el código, el XML y las pruebas, pero no confirmar la ejecución real del EXE en tu equipo.
