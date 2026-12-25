<#
.SYNOPSIS
  Creates a crisp "Open Video Studio" shortcut icon right on your Windows Desktop.
  Generates a clean royal-blue video play icon (.ico) locally via Python Pillow (zero downloads!).
#>
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BatPath = Join-Path $RepoRoot "Start_Video_Studio.bat"
$IconDir = Join-Path $RepoRoot "assets"
$IconPath = Join-Path $IconDir "studio_icon.ico"
New-Item -ItemType Directory -Force -Path $IconDir | Out-Null

# Generate crisp cobalt-blue play icon locally with Pillow
$pyCode = @"
from PIL import Image, ImageDraw
s = 256
img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((16, 16, s-16, s-16), radius=56, fill=(37, 99, 235, 255))
d.polygon([(98, 72), (186, 128), (98, 184)], fill=(255, 255, 255, 255))
img.save(r"$IconPath", format="ICO", sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])
print("ICON_OK")
"@
$pyCode | python -

$Desktop = [Environment]::GetFolderPath("Desktop")
$LinkPath = Join-Path $Desktop "Open Video Studio.lnk"
$Wsh = New-Object -ComObject WScript.Shell
$Sc = $Wsh.CreateShortcut($LinkPath)
$Sc.TargetPath = $BatPath
$Sc.WorkingDirectory = $RepoRoot
$Sc.Description = "Open Video Studio — Auto-installs required free tools & launches 4K Studio"
if (Test-Path $IconPath) { $Sc.IconLocation = $IconPath }
$Sc.Save()
Write-Host "DESKTOP_ICON_OK: $LinkPath" -ForegroundColor Green
