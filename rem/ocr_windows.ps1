param(
    [Parameter(Mandatory=$true)][ValidateSet('ventana','pantalla','region','archivo','fuentes','cambio')][string]$Modo,
    [Parameter(Mandatory=$true)][int]$RemPid,
    [switch]$IncluirImagen,
    [switch]$ImagenSinTexto,
    [long]$Objetivo,
    [int]$ObjetivoPid,
    [long]$MonitorId,
    [string]$Dispositivo,
    [int[]]$Region = @(),
    [int]$Resolucion = 1280,
    [int]$ResolucionVisual = 1280,
    [string]$Idioma = 'es',
    [string[]]$Excluidas = @(),
    [string]$PatronPrivado,
    [switch]$Juego
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$ProgressPreference = 'SilentlyContinue'
$etapa = 'Preparacion'
try {
$reloj = [Diagnostics.Stopwatch]::StartNew()
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;

public static class RemVision {
    [StructLayout(LayoutKind.Sequential)]
    public struct Rect {
        public int L,T,R,B;
        public int Width { get { return R-L; } }
        public int Height { get { return B-T; } }
        public bool Includes(Rect other) { return L<=other.L && T<=other.T && R>=other.R && B>=other.B; }
        public bool Overlaps(Rect other) { return L<other.R && T<other.B && R>other.L && B>other.T; }
    }
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    public struct Monitor {
        public int Size; public Rect Area, Work; public int Flags;
        [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string Device;
    }
    public class Source {
        public long id { get; set; }
        public int pid { get; set; }
        public string titulo { get; set; }
        public string aplicacion { get; set; }
        public string dispositivo { get; set; }
        public int ancho { get; set; }
        public int alto { get; set; }
    }
    delegate bool WindowCallback(IntPtr hwnd,IntPtr data);
    delegate bool MonitorCallback(IntPtr monitor,IntPtr hdc,ref Rect rect,IntPtr data);

    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern IntPtr GetShellWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window,out int pid);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hwnd,StringBuilder title,int capacity);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool EnumWindows(WindowCallback callback,IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumDisplayMonitors(IntPtr dc,IntPtr rect,MonitorCallback callback,IntPtr data);
    [DllImport("user32.dll")] static extern bool GetWindowDisplayAffinity(IntPtr hwnd,out uint affinity);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr hwnd,int attr,out int value,int size);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hwnd,out Rect rect);
    [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr hwnd,uint flags);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool GetMonitorInfo(IntPtr mon,ref Monitor info);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr hwnd,IntPtr hdc,uint flags);

    static Monitor InfoMonitor(IntPtr id) {
        Monitor monitor = new Monitor();
        monitor.Size = Marshal.SizeOf(typeof(Monitor));
        if (!GetMonitorInfo(id,ref monitor))
            throw new InvalidOperationException("El monitor ya no esta disponible.");
        return monitor;
    }

    static bool Visible(IntPtr hwnd) {
        int oculto;
        return IsWindowVisible(hwnd) && !IsIconic(hwnd) &&
            (DwmGetWindowAttribute(hwnd,14,out oculto,4) != 0 || oculto == 0);
    }

    static string App(int pid) {
        try { using (Process p = Process.GetProcessById(pid)) { return p.ProcessName; } }
        catch (ArgumentException) { return ""; }
        catch (System.ComponentModel.Win32Exception) { return ""; }
        catch (InvalidOperationException) { return ""; }
    }

    static bool Excluida(string app,string[] excluidas) {
        return Array.Exists(excluidas, name =>
            String.Equals(name,app,StringComparison.OrdinalIgnoreCase) ||
            String.Equals(name,app+".exe",StringComparison.OrdinalIgnoreCase));
    }

    public static Source[] Fuentes(bool pantallas,int rem,string[] excluidas) {
        List<Source> sources = new List<Source>();
        if (pantallas) {
            EnumDisplayMonitors(IntPtr.Zero,IntPtr.Zero,delegate(IntPtr id,IntPtr dc,ref Rect r,IntPtr data) {
                Monitor m = InfoMonitor(id);
                sources.Add(new Source { id=id.ToInt64(), dispositivo=m.Device, titulo=m.Device,
                    ancho=r.Width, alto=r.Height });
                return true;
            },IntPtr.Zero);
        } else {
            EnumWindows(delegate(IntPtr hwnd,IntPtr data) {
                int pid; uint affinity;
                GetWindowThreadProcessId(hwnd,out pid);
                if (pid == 0 || pid == rem || hwnd == GetShellWindow() || !Visible(hwnd) ||
                    (GetWindowDisplayAffinity(hwnd,out affinity) && affinity != 0)) return true;
                StringBuilder title = new StringBuilder(181);
                if (GetWindowText(hwnd,title,title.Capacity) == 0) return true;
                string app = App(pid);
                if (app.Length != 0 && !Excluida(app,excluidas))
                    sources.Add(new Source { id=hwnd.ToInt64(), pid=pid, titulo=title.ToString(), aplicacion=app });
                return true;
            },IntPtr.Zero);
        }
        return sources.ToArray();
    }

    static bool Bloqueada(Rect r,int rem,string[] excluidas) {
        bool bloqueada = false;
        EnumWindows(delegate(IntPtr hwnd,IntPtr data) {
            Rect window; int pid; uint affinity;
            if (!Visible(hwnd) || !GetWindowRect(hwnd,out window) || !r.Overlaps(window)) return true;
            GetWindowThreadProcessId(hwnd,out pid);
            bool protegida = GetWindowDisplayAffinity(hwnd,out affinity) && affinity != 0;
            bloqueada = pid == rem ? !protegida : protegida || Excluida(App(pid),excluidas);
            return !bloqueada;
        },IntPtr.Zero);
        return bloqueada;
    }

    public static Bitmap Capturar(IntPtr hwnd, bool pantalla, bool gaming, long monitorId,
                                  string dispositivo, int[] region, int rem, int autorizado, string[] excluidas) {
        Rect r;
        uint affinity;
        if (pantalla) {
            Monitor m = InfoMonitor(monitorId != 0 ? new IntPtr(monitorId) : MonitorFromWindow(hwnd,2));
            if (monitorId != 0 && m.Device != dispositivo)
                throw new InvalidOperationException("El monitor seleccionado cambio.");
            r = m.Area;
            if (region.Length != 0) {
                r = new Rect { L=r.L+region[0], T=r.T+region[1], R=r.L+region[0]+region[2], B=r.T+region[1]+region[3] };
                if (!m.Area.Includes(r)) throw new InvalidOperationException("La region sale del monitor.");
            }
        } else if (hwnd == IntPtr.Zero || hwnd == GetShellWindow() || !Visible(hwnd) || !GetWindowRect(hwnd,out r)) {
            throw new InvalidOperationException("No hay una ventana activa disponible.");
        }
        if (!pantalla) {
            int pid; GetWindowThreadProcessId(hwnd,out pid);
            string app = App(pid);
            if (pid == 0 || pid == rem || pid != autorizado || app.Length == 0 || Excluida(app,excluidas) ||
                (GetWindowDisplayAffinity(hwnd,out affinity) && affinity != 0))
                throw new InvalidOperationException("Ventana protegida, excluida o distinta de la seleccionada.");
        }
        if ((pantalla || gaming) && Bloqueada(r,rem,excluidas))
            throw new InvalidOperationException("Hay una ventana excluida en la zona. Ocultala antes de capturar.");
        int width = r.R-r.L, height = r.B-r.T;
        if (width <= 0 || height <= 0 || (long)width*height > 18000000)
            throw new InvalidOperationException("Las dimensiones de la captura no estan admitidas.");

        Bitmap image = new Bitmap(width,height,System.Drawing.Imaging.PixelFormat.Format32bppRgb);
        try {
            using (Graphics g = Graphics.FromImage(image)) {
                if (pantalla || gaming) {
                    if (gaming) {
                        Monitor m = InfoMonitor(MonitorFromWindow(hwnd,2));
                        if (!m.Area.Includes(r))
                            throw new InvalidOperationException("La ventana debe estar dentro de un solo monitor.");
                        if (GetForegroundWindow() != hwnd)
                            throw new InvalidOperationException("La ventana del juego dejo de estar activa.");
                    }
                    g.CopyFromScreen(r.L,r.T,0,0,image.Size,CopyPixelOperation.SourceCopy);
                    if (Bloqueada(r,rem,excluidas))
                        throw new InvalidOperationException("Una ventana excluida aparecio durante la captura.");
                } else {
                    IntPtr dc = g.GetHdc();
                    try {
                        if (!PrintWindow(hwnd,dc,2) && !PrintWindow(hwnd,dc,0))
                            throw new InvalidOperationException("La ventana no permite una captura propia.");
                    } finally { g.ReleaseHdc(dc); }
                    int actual; GetWindowThreadProcessId(hwnd,out actual);
                    if (actual != autorizado || (GetWindowDisplayAffinity(hwnd,out affinity) && affinity != 0))
                        throw new InvalidOperationException("La ventana cambio durante la captura.");
                }
            }
            return image;
        } catch { image.Dispose(); throw; }
    }
}
"@
[void][RemVision]::SetProcessDpiAwarenessContext([IntPtr](-4))
if ($Modo -eq 'fuentes') {
    @{ ventanas = @([RemVision]::Fuentes($false,$RemPid,$Excluidas)); pantallas = @([RemVision]::Fuentes($true,$RemPid,$Excluidas)) } |
        ConvertTo-Json -Compress -Depth 4
    return
}
$hwnd = if ($Objetivo -and !$Juego) { [IntPtr]$Objetivo } else { [RemVision]::GetForegroundWindow() }
$target = 0
[void][RemVision]::GetWindowThreadProcessId($hwnd,[ref]$target)
if ($Objetivo -ne 0 -and ($hwnd.ToInt64() -ne $Objetivo -or $target -ne $ObjetivoPid)) {
    throw 'La ventana seleccionada ya no esta disponible.'
}
if ($Modo -eq 'ventana' -and ($target -eq $RemPid -or $target -eq 0)) {
    throw 'Activa la ventana que quieras leer durante la cuenta atras.'
}
$titulo = [Text.StringBuilder]::new(181)
[void][RemVision]::GetWindowText($hwnd,$titulo,$titulo.Capacity)
$app = if ($target -gt 0 -and !$MonitorId -and $Modo -ne 'archivo') { Get-Process -Id $target -ErrorAction SilentlyContinue }
if ($MonitorId -or $Modo -eq 'archivo') { [void]$titulo.Clear() }

function Preparar-Ocr {
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime]
$script:asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
}

function Esperar($operacion, [type]$tipo) {
    $task = $asTask.MakeGenericMethod($tipo).Invoke($null, @($operacion))
    $task.Wait(-1) | Out-Null
    return $task.Result
}

$imagen = $memoria = $flujo = $bitmap = $entrada = $null
try {
    $etapa = 'Captura'
    if ($Modo -eq 'archivo') {
        $entrada = [IO.MemoryStream]::new()
        [Console]::OpenStandardInput().CopyTo($entrada)
        $entrada.Position = 0
        $imagen = [Drawing.Bitmap]::new($entrada)
    } elseif ((!$Objetivo -and !$MonitorId -or $Juego) -and [RemVision]::GetForegroundWindow() -ne $hwnd) {
        throw 'La ventana activa cambio. Vuelve a solicitar la captura.'
    } else {
        $imagen = [RemVision]::Capturar($hwnd, [bool]$MonitorId -or $Modo -eq 'pantalla',
            [bool]$Juego, $MonitorId, $Dispositivo, $Region, $RemPid, $target, $Excluidas)
    }
    $capturaMs = $reloj.ElapsedMilliseconds
    if ($Juego -and [RemVision]::GetForegroundWindow() -ne $hwnd) {
        throw 'La ventana del juego cambio durante la captura.'
    }
    $miniatura = [Drawing.Bitmap]::new($imagen,16,16)
    try {
        $firma = for ($y=0; $y -lt 16; $y++) {
            for ($x=0; $x -lt 16; $x++) {
                $pixel = $miniatura.GetPixel($x,$y)
                (([int]$pixel.R -shr 5) -shl 6) -bor (([int]$pixel.G -shr 5) -shl 3) -bor ([int]$pixel.B -shr 5)
            }
        }
    } finally { $miniatura.Dispose() }
    if ($Modo -eq 'cambio') {
        @{ firma = $firma; captura_ms = $capturaMs } | ConvertTo-Json -Compress
        return
    }
    $etapa = 'Decodificacion'
    Preparar-Ocr
    $preferido = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages |
        Where-Object { $_.LanguageTag.Split('-')[0] -eq $Idioma } | Select-Object -First 1
    $engine = if ($preferido) {
        [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($preferido)
    } else {
        [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    }
    if ($null -eq $engine) { throw 'Windows no tiene un idioma OCR disponible en el perfil.' }
    $maximo = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
    $factor = [Math]::Min(1.0, [Math]::Min($maximo,$Resolucion) / [double][Math]::Max($imagen.Width,$imagen.Height))
    if ($factor -lt 1) {
        $dim = [Drawing.Size]::new([Math]::Max(1,[int]($imagen.Width*$factor)),[Math]::Max(1,[int]($imagen.Height*$factor)))
        $pequena = [Drawing.Bitmap]::new($imagen,$dim)
        $imagen.Dispose()
        $imagen = $pequena
    }
    $memoria = [IO.MemoryStream]::new()
    $imagen.Save($memoria,[Drawing.Imaging.ImageFormat]::Bmp)
    $memoria.Position = 0
    $flujo = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memoria)
    $decoder = Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($flujo)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Esperar ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $etapa = 'OCR'
    $inicioOCR = $reloj.ElapsedMilliseconds
    $resultado = Esperar ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $ocrMs = $reloj.ElapsedMilliseconds - $inicioOCR
    if ($PatronPrivado -and ($resultado.Text -match $PatronPrivado -or $titulo.ToString() -match $PatronPrivado)) {
        throw 'Hay posibles credenciales visibles. Ocultalas antes de volver a intentarlo.'
    }
    $texto = ($resultado.Lines | Select-Object -ExpandProperty Text) -join "`n"
    if ($texto.Length -gt 2400) { $texto = $texto.Substring(0,2400) }
    $proceso = Get-Process -Id $PID
    $salida = @{
        texto = $texto; aplicacion = [string]$app.ProcessName; titulo = $titulo.ToString()
        ms = $reloj.ElapsedMilliseconds; ancho = $imagen.Width; alto = $imagen.Height
        cpu_ms = [Math]::Round($proceso.TotalProcessorTime.TotalMilliseconds)
        pico_mib = [Math]::Round($proceso.PeakWorkingSet64 / 1MB, 1)
        idioma = $engine.RecognizerLanguage.LanguageTag
        captura_ms = $capturaMs; ocr_ms = $ocrMs; firma = $firma
        lineas = @(foreach ($linea in ($resultado.Lines | Select-Object -First 80)) {
            @{ texto = $linea.Text; palabras = @(foreach ($palabra in $linea.Words) {
                $r = $palabra.BoundingRect
                @{ texto = $palabra.Text; x = $r.X; y = $r.Y; ancho = $r.Width; alto = $r.Height }
            }) }
        })
    }
    if ($IncluirImagen -and (!$ImagenSinTexto -or [string]::IsNullOrWhiteSpace($texto))) {
        $etapa = 'Imagen opcional'
        $jpeg = [IO.MemoryStream]::new()
        $visual = $null
        try {
            $factor = [Math]::Min(1.0, $ResolucionVisual / [double][Math]::Max($imagen.Width,$imagen.Height))
            if ($factor -lt 1) {
                $dim = [Drawing.Size]::new([Math]::Max(1,[int]($imagen.Width*$factor)),[Math]::Max(1,[int]($imagen.Height*$factor)))
                $visual = [Drawing.Bitmap]::new($imagen,$dim)
                $visual.Save($jpeg,[Drawing.Imaging.ImageFormat]::Jpeg)
            } else {
                $imagen.Save($jpeg,[Drawing.Imaging.ImageFormat]::Jpeg)
            }
            $salida.imagen = [Convert]::ToBase64String($jpeg.ToArray())
        } finally {
            if ($null -ne $visual) { $visual.Dispose() }
            $jpeg.Dispose()
        }
    }
    $salida | ConvertTo-Json -Compress -Depth 7
} finally {
    if ($null -ne $bitmap) { $bitmap.Dispose() }
    if ($null -ne $flujo) { $flujo.Dispose() }
    if ($null -ne $memoria) { $memoria.Dispose() }
    if ($null -ne $imagen) { $imagen.Dispose() }
    if ($null -ne $entrada) { $entrada.Dispose() }
}
} catch {
    [Console]::Error.WriteLine($etapa + ': ' + $_.Exception.GetBaseException().Message)
    exit 1
}
