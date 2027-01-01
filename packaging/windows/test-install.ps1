[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Installer,
    [Parameter(Mandatory = $true)][string]$Previous,
    [switch]$Legacy
)

# Both installers use the real per-user AppId. This is exclusively for disposable hosted runners.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or
    $env:RUNNER_OS -ne 'Windows' -or -not $env:RUNNER_TEMP) {
    throw 'Install tests require an isolated GitHub-hosted Windows runner.'
}
if ($Legacy) {
    $product = 'CareerTaskLegacy'
    $id = '{BC612017-F88E-4C75-A6B2-E1B713274438}'
    $namePattern = '^CareerTask-Legacy-Setup-(\d+\.\d+\.\d+)\.exe$'
    $priorVersion = '0.3.0'
    $priorDigest = 'd631c51e0adf831cc11a1d14cce04803536c1306734d2ea7813ca10d29feba48'
} else {
    $product = 'CareerTask'
    $id = '{A04B7830-F937-4C57-B0ED-96F2C3B761DD}'
    $namePattern = '^CareerTask-Setup-(\d+\.\d+\.\d+)(-arm64)?\.exe$'
    $priorVersion = '0.2.2'
    $priorDigest = '97f61b093ea577ae2fe090ac6937fa945d945f2188660e22f120cf090ac119eb'
}
$registration = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$($id)_is1"
$profilePath = Join-Path $env:LOCALAPPDATA $product
$defaultPath = Join-Path $env:LOCALAPPDATA "Programs\$product"
foreach ($existing in @($registration, $profilePath, $defaultPath)) {
    if (Test-Path -LiteralPath $existing) { throw 'Refusing to disturb an existing installation or profile.' }
}

$package = Get-Item -LiteralPath $Installer
if ($package.Name -notmatch $namePattern) { throw 'Invalid installer name.' }
$version = $Matches[1]
if (-not $Legacy -and (($env:RUNNER_ARCH -eq 'ARM64') -ne $package.Name.EndsWith('-arm64.exe'))) {
    throw 'Wrong runner architecture.'
}
$digest = (Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash.ToLowerInvariant()
if ((Get-Content -LiteralPath "$Installer.sha256" -Raw).Trim() -cne "$digest  $($package.Name)") {
    throw 'Incorrect package checksum or filename.'
}
if ((Get-FileHash -LiteralPath $Previous -Algorithm SHA256).Hash -ne $priorDigest) {
    throw "Unexpected $product v$priorVersion installer."
}

$root = Join-Path $env:RUNNER_TEMP ('CareerTask CI ' + [guid]::NewGuid().ToString('N'))
$binary = Join-Path $root "$product.exe"
$marker = Join-Path $profilePath 'workspace\resume.txt'
$language = Join-Path $profilePath 'language.txt'
$sample = 'Resume / ' + [char]0x7B80 + [char]0x5386 + ' ' + [guid]::NewGuid().ToString('N')
$silent = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'

function Invoke-DesktopProcess([string]$File, [string]$Arguments) {
    $child = Start-Process -FilePath $File -ArgumentList $Arguments -WindowStyle Hidden -PassThru -Wait
    if ($child.ExitCode -ne 0) { throw "$File returned exit code $($child.ExitCode)." }
}

function Assert-ProfileIntact {
    if ([IO.File]::ReadAllText($marker) -cne $sample -or [IO.File]::ReadAllText($language) -cne 'en') {
        throw 'Saved language or workspace data changed.'
    }
}

function Assert-Installation([string]$ExpectedVersion, [string]$ExpectedLanguage) {
    $record = Get-ItemProperty -LiteralPath $registration
    if ($record.DisplayVersion -ne $ExpectedVersion -or $record.'Inno Setup: Language' -ne $ExpectedLanguage -or
        -not (Test-Path -LiteralPath $binary -PathType Leaf)) {
        throw 'Unexpected registration, install location or language.'
    }
    $installed = if ($Legacy) {
        [Reflection.AssemblyName]::GetAssemblyName($binary).Version.ToString(3)
    } else {
        if ($ExpectedVersion -eq $priorVersion) {
            $folder = '_internal'
        } else {
            $abi = python -I -c "import sys; print('%d%d' % sys.version_info[:2])"
            if ($LASTEXITCODE -ne 0 -or $abi -notmatch '^3[0-9]+$') { throw 'Missing ABI.' }
            $folder = "_runtime-$($env:TARGET_ARCH)-py$abi"
        }
        $stamp = Join-Path $root "$folder\deepseek_agent\desktop-version.txt"
        [IO.File]::ReadAllText($stamp).Trim()
    }
    if ($installed -ne $ExpectedVersion) { throw 'Unexpected installed program version.' }
}

function Test-InstalledDesktop([string]$SetupLanguage) {
    Assert-Installation $version $SetupLanguage
    Assert-ProfileIntact
    Invoke-DesktopProcess $binary '--self-check'
    Invoke-DesktopProcess (Join-Path $root 'unins000.exe') $silent
    if ((Test-Path -LiteralPath $registration) -or (Test-Path -LiteralPath $binary)) {
        throw 'Uninstall left the application or its registration behind.'
    }
    Assert-ProfileIntact
}

# Standard tests a real x64 upgrade, including x64 to ARM64. Legacy currently has the
# same public version as the preview, so verify the installed executable really changed.
$custom = '/DIR="' + $root + '"'
Invoke-DesktopProcess $Previous "$silent /NOICONS /LANG=zhcn $custom"
Assert-Installation $priorVersion 'zhcn'
$before = (Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash
[void][IO.Directory]::CreateDirectory((Split-Path -Parent $marker))
[IO.File]::WriteAllText($marker, $sample)
[IO.File]::WriteAllText($language, 'en')
Invoke-DesktopProcess $Installer "$silent /NOICONS /LANG=zhcn"
if ((Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash -eq $before) {
    throw 'The previously released executable is still installed.'
}
Test-InstalledDesktop 'zhcn'
Write-Host "Verified $product Chinese in-place install from v$priorVersion to $version, offline startup, uninstall and profile retention."

Invoke-DesktopProcess $Installer "$silent /NOICONS /LANG=en $custom"
Test-InstalledDesktop 'en'
Write-Host "Verified $product English install of $version, offline startup, uninstall and profile retention."
