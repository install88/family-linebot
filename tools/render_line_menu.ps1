param([string]$AssetDirectory = (Join-Path $PSScriptRoot '..\assets'))
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$menu = Get-Content -LiteralPath (Join-Path $AssetDirectory 'line-rich-menu.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$bitmap = New-Object System.Drawing.Bitmap(2500, 1686)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$graphics.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit

function Brush([string]$hex) {
    return New-Object System.Drawing.SolidBrush([System.Drawing.ColorTranslator]::FromHtml($hex))
}
function CenterText([string]$text, [float]$size, [string]$color, [float]$x, [float]$y, [float]$width, [float]$height) {
    $font = New-Object System.Drawing.Font('Microsoft JhengHei', $size, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
    $format = New-Object System.Drawing.StringFormat
    $format.Alignment = [System.Drawing.StringAlignment]::Center
    $format.LineAlignment = [System.Drawing.StringAlignment]::Center
    $brush = Brush $color
    $graphics.DrawString($text, $font, $brush, (New-Object System.Drawing.RectangleF($x, $y, $width, $height)), $format)
    $brush.Dispose()
    $format.Dispose()
    $font.Dispose()
}
function RoundCard([float]$x, [float]$y, [float]$width, [float]$height, [string]$color) {
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $radius = 48
    $path.AddArc($x, $y, $radius, $radius, 180, 90)
    $path.AddArc(($x+$width-$radius), $y, $radius, $radius, 270, 90)
    $path.AddArc(($x+$width-$radius), ($y+$height-$radius), $radius, $radius, 0, 90)
    $path.AddArc($x, ($y+$height-$radius), $radius, $radius, 90, 90)
    $path.CloseFigure()
    $brush = Brush $color
    $graphics.FillPath($brush, $path)
    $brush.Dispose()
    $path.Dispose()
}

try {
    $graphics.Clear([System.Drawing.ColorTranslator]::FromHtml('#F3F5F2'))
    $header = Brush '#153E38'
    $graphics.FillRectangle($header, 0, 0, 2500, 186)
    $header.Dispose()
    CenterText $menu.chatBarText 86 '#FFFFFF' 55 15 2390 150
    $backgrounds = @('#E1EFE7', '#E4EBF7', '#EEE8F6', '#F7EADC', '#F4E3DE', '#E6EDEA')
    $accents = @('#236046', '#31588A', '#644C88', '#8A5B2D', '#904B42', '#385F53')
    for ($i = 0; $i -lt $menu.areas.Count; $i++) {
        $area = $menu.areas[$i]
        $b = $area.bounds
        $cx = $b.x + $b.width/2
        RoundCard ($b.x+24) ($b.y+24) ($b.width-48) ($b.height-48) $backgrounds[$i]
        $disc = Brush $accents[$i]
        $graphics.FillEllipse($disc, [float]($cx-88), [float]($b.y+126), 176, 176)
        $disc.Dispose()
        CenterText ('{0:00}' -f ($i+1)) 82 '#FFFFFF' ($cx-88) ($b.y+126) 176 176
        CenterText $area.action.label 82 '#183B34' ($b.x+38) ($b.y+350) ($b.width-76) 132
        CenterText $area.action.text 38 $accents[$i] ($b.x+30) ($b.y+515) ($b.width-60) 90
    }
    $destination = [System.IO.Path]::GetFullPath((Join-Path $AssetDirectory 'line-rich-menu.png'))
    $bitmap.Save($destination, [System.Drawing.Imaging.ImageFormat]::Png)
    Write-Output $destination
} finally {
    $graphics.Dispose()
    $bitmap.Dispose()
}
