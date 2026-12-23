# Builds dist\KimFlow-Setup.exe on Windows: the app, its own Python, FFmpeg and every package in one installer.
# Needs Inno Setup 6 and Visual Studio's C++ tools (both are on GitHub's Windows machines).
param([string]$Version = "0.0.0", [string]$Python = "3.13.17")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$root = Split-Path $PSScriptRoot
$app = "$root\build\app"
function Check($what) { if ($LASTEXITCODE) { throw "$what failed ($LASTEXITCODE)" } }

if (Test-Path "$root\build") { Remove-Item -Recurse -Force "$root\build" }
New-Item -ItemType Directory "$app\python\Lib\site-packages" | Out-Null

# The official small Python for apps. The ._pth file makes it ignore any other Python on the PC.
Invoke-WebRequest "https://www.python.org/ftp/python/$Python/python-$Python-embed-amd64.zip" -OutFile "$root\build\python.zip"
Expand-Archive "$root\build\python.zip" "$app\python"
$signature = Get-AuthenticodeSignature "$app\python\python.exe"
if ($signature.Status -ne "Valid" -or $signature.SignerCertificate.Subject -notmatch "Python Software Foundation") { throw "python.exe is not signed by the Python Software Foundation" }
$pth = Get-ChildItem "$app\python\python3*._pth"
Set-Content $pth "$($pth.BaseName).zip`n.`nLib\site-packages`n..`nimport site"

# Packages. pip comes along because Settings uses it to update the YouTube reader.
py -3 -m pip install --quiet --no-compile --target "$app\python\Lib\site-packages" pip; Check "pip"
# This one small package is only published as source code, which the small Python cannot build.
py -3 -m pip wheel --quiet --no-deps --wheel-dir "$root\build\wheels" "proxy_tools==0.1.0"; Check "proxy_tools"
& "$app\python\python.exe" -m pip install --quiet --no-compile --only-binary :all: --find-links "$root\build\wheels" --no-warn-script-location -r "$root\requirements.txt"; Check "packages"

# Descriptions of every other Google service: 100 MB that KimFlow never reads.
Get-ChildItem "$app\python\Lib\site-packages\googleapiclient\discovery_cache\documents" -Exclude "youtube.v3.json" | Remove-Item

# Speech-to-text needs Microsoft's C++ files, which a fresh Windows does not have.
$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property installationPath
$crt = Get-ChildItem "$vs\VC\Redist\MSVC\*\x64\Microsoft.VC*.CRT" -Directory | Sort-Object FullName | Select-Object -Last 1
if (-not $crt) { throw "The Microsoft C++ files were not found" }
Copy-Item "$($crt.FullName)\*.dll" "$app\python" -Force

Copy-Item "$root\run.py", "$root\README.md", "$root\LICENSE", "$root\requirements.txt" $app
Copy-Item -Recurse "$root\backend" "$app\backend"
Get-ChildItem "$app\backend" -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
New-Item -ItemType Directory "$app\frontend" | Out-Null
Copy-Item -Recurse "$root\frontend\dist" "$app\frontend\dist"
Set-Content "$app\installed.txt" "KimFlow $Version. This file tells run.py to keep your videos and settings outside this folder."

& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" /Q "/DAppVersion=$Version" "$PSScriptRoot\kimflow.iss"; Check "Inno Setup"
Get-Item "$root\dist\KimFlow-Setup.exe" | ForEach-Object { "{0}: {1:N0} MB" -f $_.Name, ($_.Length / 1MB) }
