param(
    [Parameter(Mandatory=$true)][ValidateSet('ventana','pantalla')][string]$Modo,
    [Parameter(Mandatory=$true)][int]$RemPid,
    [switch]$IncluirImagen,
    [long]$Objetivo,
    [int]$ObjetivoPid
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$ProgressPreference = 'SilentlyContinue'
$etapa = 'Preparacion'
try {
$reloj = [Diagnostics.Stopwatch]::StartNew()
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;

public static class RemVision {
    [StructLayout(LayoutKind.Sequential)]
    public struct Rect { public int L,T,R,B; }
    [StructLayout(LayoutKind.Sequential)]
    public struct Monitor { public int Size; public Rect Area, Work; public int Flags; }

    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern IntPtr GetShellWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window,out int pid);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hwnd,StringBuilder title,int capacity);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hwnd,out Rect rect);
    [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr hwnd,uint flags);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool GetMonitorInfo(IntPtr mon,ref Monitor info);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr hwnd,IntPtr hdc,uint flags);

    public static Bitmap Capturar(IntPtr hwnd,bool pantalla,bool gaming) {
        Rect r;
        if (pantalla) {
            Monitor m = new Monitor();
            m.Size = Marshal.SizeOf(typeof(Monitor));
            if (!GetMonitorInfo(MonitorFromWindow(hwnd,2),ref m))
                throw new InvalidOperationException("No se pudo localizar el monitor activo.");
            r = m.Area;
        } else if (hwnd == IntPtr.Zero || hwnd == GetShellWindow() || IsIconic(hwnd) || !GetWindowRect(hwnd,out r)) {
            throw new InvalidOperationException("No hay una ventana activa disponible.");
        }
        int width = r.R-r.L, height = r.B-r.T;
        if (width <= 0 || height <= 0 || (long)width*height > 18000000)
            throw new InvalidOperationException("Las dimensiones de la captura no estan admitidas.");

        Bitmap image = new Bitmap(width,height,System.Drawing.Imaging.PixelFormat.Format32bppRgb);
        try {
            using (Graphics g = Graphics.FromImage(image)) {
                if (pantalla || gaming) {
                    if (gaming) {
                        Monitor m = new Monitor();
                        m.Size = Marshal.SizeOf(typeof(Monitor));
                        if (!GetMonitorInfo(MonitorFromWindow(hwnd,2),ref m) ||
                            r.L < m.Area.L || r.T < m.Area.T || r.R > m.Area.R || r.B > m.Area.B)
                            throw new InvalidOperationException("La ventana debe estar dentro de un solo monitor.");
                        if (GetForegroundWindow() != hwnd)
                            throw new InvalidOperationException("La ventana del juego dejo de estar activa.");
                    }
                    g.CopyFromScreen(r.L,r.T,0,0,image.Size,CopyPixelOperation.SourceCopy);
                } else {
                    IntPtr dc = g.GetHdc();
                    try {
                        if (!PrintWindow(hwnd,dc,2) && !PrintWindow(hwnd,dc,0))
                            throw new InvalidOperationException("La ventana no permite una captura propia.");
                    } finally { g.ReleaseHdc(dc); }
                }
            }
            return image;
        } catch { image.Dispose(); throw; }
    }
}
"@
[void][RemVision]::SetProcessDpiAwarenessContext([IntPtr](-4))
$hwnd = [RemVision]::GetForegroundWindow()
$target = 0
[void][RemVision]::GetWindowThreadProcessId($hwnd,[ref]$target)
if ($Modo -eq 'ventana' -and ($target -eq $RemPid -or $target -eq 0)) {
    throw 'Activa la ventana que quieras leer durante la cuenta atras.'
}
if ($Objetivo -ne 0 -and ($Modo -ne 'ventana' -or $hwnd.ToInt64() -ne $Objetivo -or $target -ne $ObjetivoPid)) {
    throw 'La ventana autorizada del juego ya no esta activa.'
}
$titulo = [Text.StringBuilder]::new(181)
[void][RemVision]::GetWindowText($hwnd,$titulo,$titulo.Capacity)
$app = Get-Process -Id $target -ErrorAction SilentlyContinue

Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Esperar($operacion, [type]$tipo) {
    $task = $asTask.MakeGenericMethod($tipo).Invoke($null, @($operacion))
    $task.Wait(-1) | Out-Null
    return $task.Result
}

$espanol = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages |
    Where-Object { $_.LanguageTag -match '^es(-|$)' } | Select-Object -First 1
$engine = if ($espanol) {
    [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($espanol)
} else {
    [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
if ($null -eq $engine) { throw 'Windows no tiene un idioma OCR disponible en el perfil.' }
$maximo = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
$imagen = $memoria = $flujo = $bitmap = $null
try {
    $etapa = 'Captura'
    if ([RemVision]::GetForegroundWindow() -ne $hwnd) {
        throw 'La ventana activa cambio. Vuelve a solicitar la captura.'
    }
    $imagen = [RemVision]::Capturar($hwnd, $Modo -eq 'pantalla', $Objetivo -ne 0)
    if ($Objetivo -ne 0 -and [RemVision]::GetForegroundWindow() -ne $hwnd) {
        throw 'La ventana del juego cambio durante la captura.'
    }
    $etapa = 'Decodificacion'
    $factor = [Math]::Min(1.0, $maximo / [double][Math]::Max($imagen.Width,$imagen.Height))
    if ($factor -lt 1) {
        $dim = [Drawing.Size]::new([int]($imagen.Width*$factor),[int]($imagen.Height*$factor))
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
    $resultado = Esperar ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $texto = ($resultado.Lines | Select-Object -ExpandProperty Text) -join "`n"
    if ($texto.Length -gt 2400) { $texto = $texto.Substring(0,2400) }
    $proceso = Get-Process -Id $PID
    $salida = @{
        texto = $texto; aplicacion = [string]$app.ProcessName; titulo = $titulo.ToString()
        ms = $reloj.ElapsedMilliseconds; ancho = $imagen.Width; alto = $imagen.Height
        cpu_ms = [Math]::Round($proceso.TotalProcessorTime.TotalMilliseconds)
        pico_mib = [Math]::Round($proceso.PeakWorkingSet64 / 1MB, 1)
        idioma = $engine.RecognizerLanguage.LanguageTag
    }
    if ($IncluirImagen) {
        $etapa = 'Imagen opcional'
        $factorVisual = [Math]::Min(1.0, 1280 / [double][Math]::Max($imagen.Width,$imagen.Height))
        $visual = [Drawing.Bitmap]::new($imagen,
            [Drawing.Size]::new([int]($imagen.Width*$factorVisual),[int]($imagen.Height*$factorVisual)))
        $jpeg = [IO.MemoryStream]::new()
        try {
            $visual.Save($jpeg,[Drawing.Imaging.ImageFormat]::Jpeg)
            $salida.imagen = [Convert]::ToBase64String($jpeg.ToArray())
        } finally {
            $visual.Dispose()
            $jpeg.Dispose()
        }
    }
    $salida | ConvertTo-Json -Compress
} finally {
    if ($null -ne $bitmap) { $bitmap.Dispose() }
    if ($null -ne $flujo) { $flujo.Dispose() }
    if ($null -ne $memoria) { $memoria.Dispose() }
    if ($null -ne $imagen) { $imagen.Dispose() }
}
} catch {
    [Console]::Error.WriteLine($etapa + ': ' + $_.Exception.GetBaseException().Message)
    exit 1
}
