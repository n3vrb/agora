$Folder=$env:AGORA_OCR_DIR
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$methods=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1}
$generic=$methods | Where-Object {$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'} | Select-Object -First 1
$action=$methods | Where-Object {$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'} | Select-Object -First 1
function Wait-AgoraOperation($Op,[Type]$Result) {
    $task=$generic.MakeGenericMethod($Result).Invoke($null,@($Op))
    $task.GetAwaiter().GetResult()
}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if(!$engine){
    $lang=[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Select-Object -First 1
    if(!$lang){exit 3}
    $engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
}
$file=Wait-AgoraOperation ([Windows.Storage.StorageFile]::GetFileFromPathAsync((Join-Path $Folder 'input.pdf'))) ([Windows.Storage.StorageFile])
$pdf=Wait-AgoraOperation ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
$pages=Get-Content -LiteralPath (Join-Path $Folder 'pages.txt')
$output=@{}
foreach($number in $pages){
    $page=$pdf.GetPage([int]$number-1)
    $stream=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $bitmap=$null
    try {
        $opts=New-Object Windows.Data.Pdf.PdfPageRenderOptions
        $size=$page.Size
        $scale=[Math]::Min(3.0,2400.0/[Math]::Max($size.Width,$size.Height))
        $opts.DestinationWidth=[uint32][Math]::Max(1.0,$scale*$size.Width)
        $opts.DestinationHeight=[uint32][Math]::Max(1.0,$scale*$size.Height)
        $task=$action.Invoke($null,@($page.RenderToStreamAsync($stream,$opts)))
        $task.GetAwaiter().GetResult() | Out-Null
        $stream.Seek(0)
        $decoder=Wait-AgoraOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap=Wait-AgoraOperation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $result=Wait-AgoraOperation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $output[$number]=($result.Lines | ForEach-Object {$_.Text}) -join "`n"
    } finally {
        if($bitmap){$bitmap.Dispose()}
        $stream.Dispose()
        $page.Dispose()
    }
}
[IO.File]::WriteAllText((Join-Path $Folder 'text.json'),(ConvertTo-Json -InputObject $output -Compress))
