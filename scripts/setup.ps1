# Prepares a fresh GitHub machine. Runs at the start of every job.
$ErrorActionPreference = 'Stop'

"Image: $env:ImageOS $env:ImageVersion"
Get-PSDrive -PSProvider FileSystem | Select-Object Name, Used, Free | Format-Table
if (-not (Test-Path 'D:\')) { throw 'This machine has no D: drive, the build does not fit on C:. Re-run the job.' }

Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' LongPathsEnabled 1
git config --global core.longpaths true
git config --global core.autocrlf false
git config --global core.filemode false

# Chromium's build instructions advise keeping the antivirus out of the build tree.
try { Add-MpPreference -ExclusionPath 'D:\cr', 'D:\pack' } catch { Write-Warning "Defender exclusion not set: $_" }

$kits = "${env:ProgramFiles(x86)}\Windows Kits\10"
$sdk = '10.0.28000.0'
if (-not (Test-Path "$kits\Include\$sdk\um\Windows.h") -or -not (Test-Path "$kits\Debuggers\x64\dbghelp.dll")) {
    $setup = "$env:RUNNER_TEMP\winsdksetup.exe"
    Invoke-WebRequest 'https://go.microsoft.com/fwlink/?linkid=2370315' -OutFile $setup -MaximumRetryCount 4 -RetryIntervalSec 15
    $signature = Get-AuthenticodeSignature $setup
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {
        throw 'The Windows SDK installer is not signed by Microsoft'
    }
    $process = Start-Process $setup -ArgumentList '/quiet', '/norestart', '/features', 'OptionId.DesktopCPPx64', 'OptionId.WindowsDesktopDebuggers' -Wait -PassThru
    if ($process.ExitCode -notin 0, 3010) { throw "Windows SDK installation failed: $($process.ExitCode)" }
}
if (-not (Test-Path "$kits\Include\$sdk\um\Windows.h")) { throw "Windows SDK $sdk is missing" }
if (-not (Test-Path "$kits\Debuggers\x64\dbghelp.dll")) { throw 'Windows SDK debugging tools are missing' }

$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw 'Visual Studio C++ tools are missing' }
"Visual Studio: $vs"
Get-ChildItem "$vs\VC\Tools\MSVC" | ForEach-Object { "MSVC $($_.Name), ATL: $(Test-Path "$($_.FullName)\atlmfc\include\atlbase.h")" }

python -m pip install --quiet --disable-pip-version-check psutil==7.0.0
if ($LASTEXITCODE) { throw 'psutil installation failed' }
