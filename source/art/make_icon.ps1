# The project's own icon, 256 x 256, for the program and the page: make_icon.ps1 OUT.jpg
# Drawn here from plain shapes, a full moon with claw marks: nothing of the game's artwork is in it.
param([string]$Out)
Add-Type -AssemblyName System.Drawing
function New-Color($a, $r, $g, $b) { [System.Drawing.Color]::FromArgb($a, $r, $g, $b) }
$b = New-Object System.Drawing.Bitmap 256, 256
$g = [System.Drawing.Graphics]::FromImage($b); $g.SmoothingMode = 'AntiAlias'; $g.TextRenderingHint = 'AntiAlias'
$all = New-Object System.Drawing.Rectangle 0, 0, 256, 256
$g.FillRectangle((New-Object System.Drawing.Drawing2D.LinearGradientBrush $all, (New-Color 255 14 12 34), (New-Color 255 52 22 60), 90), $all)
foreach ($i in 1..14) { $r = 78 + 5 * $i; $g.FillEllipse((New-Object System.Drawing.SolidBrush (New-Color 9 235 130 130)), 128 - $r, 102 - $r, 2 * $r, 2 * $r) }
$disc = New-Object System.Drawing.Rectangle 50, 24, 156, 156
$g.FillEllipse((New-Object System.Drawing.Drawing2D.LinearGradientBrush $disc, (New-Color 255 252 238 200), (New-Color 255 226 180 116), 90), $disc)
$claw = New-Object System.Drawing.SolidBrush (New-Color 255 34 16 44)
foreach ($i in 0..3) {
    $x = 92 + 28 * $i; $o = [Math]::Abs($i - 1.5) * 6; $top = 40 + $o; $low = 170 - $o; $mid = ($top + $low) / 2
    $p = New-Object System.Drawing.Drawing2D.GraphicsPath
    $p.AddBezier([single]($x + 14), [single]$top, [single]($x + 14), [single]($mid - 10), [single]($x + 4), [single]($mid + 30), [single]($x - 14), [single]$low)
    $p.AddBezier([single]($x - 14), [single]$low, [single]($x - 6), [single]($mid + 20), [single]($x - 2), [single]($mid - 20), [single]($x + 14), [single]$top)
    $g.FillPath($claw, $p)
}
$c = New-Object System.Drawing.StringFormat; $c.Alignment = 'Center'
$big = New-Object System.Drawing.Font 'Georgia', 25, ([System.Drawing.FontStyle]::Bold), ([System.Drawing.GraphicsUnit]::Pixel)
$small = New-Object System.Drawing.Font 'Georgia', 20, ([System.Drawing.FontStyle]::Bold), ([System.Drawing.GraphicsUnit]::Pixel)
$g.DrawString('ALTERED BEAST', $big, (New-Object System.Drawing.SolidBrush (New-Color 255 252 232 190)), 128, 190, $c)
$g.DrawString('NX', $small, (New-Object System.Drawing.SolidBrush (New-Color 255 226 92 78)), 128, 220, $c)
$codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$q = New-Object System.Drawing.Imaging.EncoderParameters 1
$q.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), 92L
$b.Save($Out, $codec, $q); $g.Dispose(); $b.Dispose()