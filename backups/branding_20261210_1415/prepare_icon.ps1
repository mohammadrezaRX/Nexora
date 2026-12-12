Add-Type -AssemblyName System.Drawing
$sourcePath = 'D:\Rubika Bot Builder\nexora_icon.png'
$outputPath = 'D:\NEXORA\app\src\main\res\drawable-nodpi\ic_launcher.png'
$src = [System.Drawing.Bitmap]::new($sourcePath)
try {
    $corner = $src.GetPixel(0,0)
    if ($corner.A -ne 0) { throw "Icon corner is not transparent (alpha=$($corner.A)); refusing to apply a non-transparent asset." }
    $dst = [System.Drawing.Bitmap]::new(512,512,[System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    try {
        $g = [System.Drawing.Graphics]::FromImage($dst)
        try {
            $g.CompositingMode = [System.Drawing.Drawing2D.CompositingMode]::SourceCopy
            $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
            $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
            $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $g.Clear([System.Drawing.Color]::Transparent)
            $g.DrawImage($src,0,0,512,512)
        } finally { $g.Dispose() }
        $dst.Save($outputPath,[System.Drawing.Imaging.ImageFormat]::Png)
        $p=$dst.GetPixel(0,0)
        Write-Output "ICON_CREATED=$outputPath"
        Write-Output "SIZE=$($dst.Width)x$($dst.Height)"
        Write-Output "CORNER_ALPHA=$($p.A)"
    } finally { $dst.Dispose() }
} finally { $src.Dispose() }
