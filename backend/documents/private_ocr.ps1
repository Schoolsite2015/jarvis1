$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.DataWriter, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Data.Pdf.PdfDocument, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
function AwaitValue($operation, [Type]$resultType) {
    $method = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters().Count -eq 1 } | Select-Object -First 1
    $task = $method.MakeGenericMethod($resultType).Invoke($null, @($operation))
    $task.GetAwaiter().GetResult()
}
function AwaitAction($operation) {
    $method = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and -not $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 } | Select-Object -First 1
    $task = $method.Invoke($null, @($operation))
    $task.GetAwaiter().GetResult()
}
$kind = [Console]::In.ReadLine()
$bytes = [Convert]::FromBase64String([Console]::In.ReadToEnd())
$stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$writer = New-Object Windows.Storage.Streams.DataWriter($stream)
$writer.WriteBytes($bytes)
$null = AwaitValue ($writer.StoreAsync()) ([uint32])
$null = $writer.DetachStream()
$stream.Seek(0)
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) { throw 'OCR unavailable' }
function ReadImage($imageStream) {
    $decoder = AwaitValue ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($imageStream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    if ($decoder.PixelWidth -gt 6000 -or $decoder.PixelHeight -gt 6000) { throw 'Image exceeds OCR limits' }
    $bitmap = AwaitValue ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    try { $recognized = AwaitValue ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]); return ($recognized.Lines | ForEach-Object { $_.Text }) -join "`n" }
    finally { $bitmap.Dispose() }
}
try {
    if ($kind -eq '.pdf') {
        $pdf = AwaitValue ([Windows.Data.Pdf.PdfDocument]::LoadFromStreamAsync($stream)) ([Windows.Data.Pdf.PdfDocument])
        if ($pdf.PageCount -gt 25) { throw 'PDF exceeds OCR page limit' }
        $parts = @()
        for ($number=0; $number -lt $pdf.PageCount; $number++) {
            $page = $pdf.GetPage($number)
            $rendered = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
            try { AwaitAction ($page.RenderToStreamAsync($rendered)); $rendered.Seek(0); $parts += ReadImage $rendered }
            finally { $page.Dispose(); $rendered.Dispose() }
        }
        $text = $parts -join "`n"
    } else { $text = ReadImage $stream }
    @{text=$text} | ConvertTo-Json -Compress
} finally { $writer.Dispose(); $stream.Dispose(); [Array]::Clear($bytes,0,$bytes.Length) }
