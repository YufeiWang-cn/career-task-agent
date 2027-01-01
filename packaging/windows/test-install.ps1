[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Installer,
    [Parameter(Mandatory = $true)][ValidateNotNullOrEmpty()][string[]]$Previous,
    [ValidateNotNullOrEmpty()][string]$Baseline041
)

# The installer uses the real per-user AppId. Run only on disposable hosted runners.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or
    $env:RUNNER_OS -ne 'Windows' -or -not $env:RUNNER_TEMP) {
    throw 'Install tests require an isolated GitHub-hosted Windows runner.'
}
$product = 'CareerTask'
$id = '{A04B7830-F937-4C57-B0ED-96F2C3B761DD}'
$namePattern = '^CareerTask-Setup-(\d+\.\d+\.\d+)(-arm64)?\.exe$'
$priorDigests = @{
    '0.3.0' = 'fb2cd631d8c4c02e0258c507e323870101cdee1d77328b4f9824973840176a77'
    '0.2.2' = '97f61b093ea577ae2fe090ac6937fa945d945f2188660e22f120cf090ac119eb'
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
if (($env:RUNNER_ARCH -eq 'ARM64') -ne $package.Name.EndsWith('-arm64.exe')) {
    throw 'Wrong runner architecture.'
}
$digest = (Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash.ToLowerInvariant()
if ((Get-Content -LiteralPath "$Installer.sha256" -Raw).Trim() -cne "$digest  $($package.Name)") {
    throw 'Incorrect package checksum or filename.'
}
if ($Baseline041) {
    if ([version]$version -le [version]'0.4.1' -or
        $env:TARGET_ARCH -notin @('x64', 'arm64') -or $env:TARGET_ARCH -ne $env:RUNNER_ARCH) {
        throw 'Expected a newer candidate and a matching native Windows runner.'
    }
    # These are the two published 0.4.1 installers, not same-version preview builds.
    $baselineHashes = @{
        'x64' = '74796efa11b8a0475879058398c548617180c18f31b7bb4b3c4568c865a86dbb'
        'arm64' = '03304f7df3553b8a7b8b2cf5e776ade66614c5610532759a349f1c6b79c25e7f'
    }
    $baseline = Get-Item -LiteralPath $Baseline041
    if ($baseline.Name -cne $package.Name.Replace($version, '0.4.1') -or
        (Get-FileHash -LiteralPath $baseline.FullName -Algorithm SHA256).Hash -ne $baselineHashes[$env:TARGET_ARCH]) {
        throw 'Wrong v0.4.1 installer, architecture or SHA-256.'
    }
}
$upgrades = foreach ($path in $Previous) {
    $previousPackage = Get-Item -LiteralPath $path
    if ($previousPackage.Name -notmatch '^CareerTask-Setup-(\d+\.\d+\.\d+)\.exe$') {
        throw 'Expected a released x64 installer.'
    }
    $priorVersion = $Matches[1]
    if (-not $priorDigests.ContainsKey($priorVersion) -or
        (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $priorDigests[$priorVersion]) {
        throw "Unexpected $product v$priorVersion installer."
    }
    [pscustomobject]@{ Path = $previousPackage.FullName; Version = $priorVersion }
}

$root = Join-Path $env:RUNNER_TEMP ('CareerTask CI ' + [guid]::NewGuid().ToString('N'))
$binary = Join-Path $root "$product.exe"
$sample = 'Resume / ' + [char]0x7B80 + [char]0x5386 + ' ' + [guid]::NewGuid().ToString('N')
$sentinels = @{
    'settings.json' = '{"schema":1,"mode":"career","workspace":"C:\\CareerTaskDemo"}'
    'language.txt' = 'en'
    'workspace\resume.txt' = $sample
    'workspaces\example\sessions\chat.json' = $sample
    'workspaces\example\career.sqlite3' = $sample
    'usage.sqlite3' = $sample
    'logs\agent.log' = $sample
}
$silent = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
$update = "$silent /CAREERTASKUPDATE=1 /NOCLOSEAPPLICATIONS /NOICONS"

function Invoke-DesktopProcess([string]$File, [string]$Arguments, [int]$ExpectedCode = 0) {
    $child = Start-Process -FilePath $File -ArgumentList $Arguments -WindowStyle Hidden -PassThru -Wait
    if ($child.ExitCode -ne $ExpectedCode) {
        throw "$File returned exit code $($child.ExitCode), expected $ExpectedCode."
    }
}

function Assert-ProfileIntact {
    foreach ($item in $sentinels.GetEnumerator()) {
        if ([IO.File]::ReadAllText((Join-Path $profilePath $item.Key)) -cne $item.Value) {
            throw "User data changed: $($item.Key)"
        }
    }
}

function Assert-Installation([string]$ExpectedVersion, [string]$ExpectedLanguage) {
    $record = Get-ItemProperty -LiteralPath $registration
    if ($record.DisplayVersion -ne $ExpectedVersion -or $record.'Inno Setup: Language' -ne $ExpectedLanguage -or
        -not (Test-Path -LiteralPath $binary -PathType Leaf)) {
        throw 'Unexpected registration, install location or language.'
    }
    if ($priorDigests.ContainsKey($ExpectedVersion)) {
        $folder = '_internal'
    } elseif ($Baseline041 -and $ExpectedVersion -eq '0.4.1') {
        # Both published builds use Python 3.12 regardless of the candidate's ABI.
        $folder = "_runtime-$($env:TARGET_ARCH)-py312"
    } else {
        $abi = python -I -c "import sys; print('%d%d' % sys.version_info[:2])"
        if ($LASTEXITCODE -ne 0 -or $abi -notmatch '^3[0-9]+$') { throw 'Missing ABI.' }
        $folder = "_runtime-$($env:TARGET_ARCH)-py$abi"
    }
    $stamp = Join-Path $root "$folder\deepseek_agent\desktop-version.txt"
    $installed = [IO.File]::ReadAllText($stamp).Trim()
    if ($installed -ne $ExpectedVersion) { throw 'Unexpected installed program version.' }
}

function Test-InstalledDesktop([string]$SetupLanguage) {
    Assert-Installation $version $SetupLanguage
    $registered = (Get-ItemProperty -LiteralPath $registration).InstallLocation
    if ((Join-Path $registered 'CareerTask.exe') -ne $binary) {
        throw 'In-app updates require a matching per-user installation directory.'
    }
    Assert-ProfileIntact
    Invoke-DesktopProcess $binary '--self-check'
    Assert-ProfileIntact
    Invoke-DesktopProcess (Join-Path $root 'unins000.exe') $silent
    if ((Test-Path -LiteralPath $registration) -or (Test-Path -LiteralPath $binary)) {
        throw 'Uninstall left the application or its registration behind.'
    }
    Assert-ProfileIntact
}

function Invoke-VerifiedHandoff {
    # The published 0.4.1 app predates in-app installation. Exercise the current
    # Qt client with its version set to the installed baseline on this runner.
    $handoff = "$root-handoff.json"
    $probe = Join-Path $PSScriptRoot '..\test_update_handoff.py'
    python -I $probe --installer $package.FullName --installed-exe $binary --current-version 0.4.1 --handoff $handoff
    if ($LASTEXITCODE -ne 0) { throw 'Qt update handoff failed.' }
    $report = Get-Content -LiteralPath $handoff -Raw -Encoding UTF8 | ConvertFrom-Json
    $expected = '/SILENT /NORESTART /NOCLOSEAPPLICATIONS /CAREERTASKUPDATE=1 /LANG=en'
    if ($report.arguments -isnot [string] -or $report.arguments -cne $expected -or
        $report.package -isnot [string] -or $report.package -notmatch '^[A-Za-z]:\\') {
        throw 'Unexpected Windows update arguments or download path.'
    }
    $download = Get-Item -LiteralPath $report.package
    if ($download.Name -cne $package.Name -or $download.Directory.Name -cnotlike 'CareerTask-update-*' -or
        (Get-FileHash -LiteralPath $download.FullName -Algorithm SHA256).Hash -ne $digest -or
        (Get-FileHash -LiteralPath $package.FullName -Algorithm SHA256).Hash -ne $digest) {
        throw 'The downloaded update and locally built installer must match the verified SHA-256.'
    }
    $zone = Get-Content -LiteralPath $download.FullName -Stream Zone.Identifier -Raw -Encoding ASCII
    if (($zone -replace "`r`n", "`n") -cne "[ZoneTransfer]`nZoneId=3`n") {
        throw 'Missing or incorrect Internet zone on the downloaded installer.'
    }
    # Leave the download and its Internet mark untouched. The native installation
    # test uses only the runner's own build and the exact arguments emitted by Qt.
    Assert-Installation '0.4.1' 'en'
    Assert-ProfileIntact
    Write-Host "Qt handoff verified SHA-256 $digest and ZoneId=3. Applying the runner build with $expected."
    Invoke-DesktopProcess $package.FullName $report.arguments
}

# Exercise real x64 upgrades on both x64 and ARM64 runners.
$custom = '/DIR="' + $root + '"'
foreach ($item in $sentinels.GetEnumerator()) {
    $path = Join-Path $profilePath $item.Key
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $path))
    [IO.File]::WriteAllText($path, $item.Value)
}
# Inno code 7: PrepareToInstall refused to proceed before replacing any files.
Invoke-DesktopProcess $Installer "$update /LANG=en $custom" 7
if ((Test-Path -LiteralPath $registration) -or (Test-Path -LiteralPath $binary)) {
    throw 'The in-app update unexpectedly created a new installation.'
}
Assert-ProfileIntact
foreach ($prior in $upgrades) {
    Invoke-DesktopProcess $prior.Path "$silent /NOICONS /LANG=zhcn $custom"
    Assert-Installation $prior.Version 'zhcn'
    Assert-ProfileIntact
    $before = (Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash
    if ($prior.Version -eq '0.3.0') {
        $held = [IO.File]::Open($binary, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
        try {
            Invoke-DesktopProcess $Installer "$update /LANG=zhcn" 7
        } finally {
            $held.Dispose()
        }
        Assert-Installation $prior.Version 'zhcn'
        Assert-ProfileIntact
        if ((Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash -ne $before) {
            throw 'The blocked update changed the existing executable.'
        }
        Invoke-DesktopProcess $Installer "$update /LANG=zhcn"
    } else {
        Invoke-DesktopProcess $Installer "$silent /NOICONS /LANG=zhcn"
    }
    if ((Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash -eq $before) {
        throw 'The previously released executable is still installed.'
    }
    Test-InstalledDesktop 'zhcn'
    Write-Host "Verified $product Chinese in-place install from v$($prior.Version) to $version, offline startup, uninstall and profile retention."
}

Invoke-DesktopProcess $Installer "$silent /NOICONS /LANG=en $custom"
Test-InstalledDesktop 'en'
Write-Host "Verified $product English install of $version, offline startup, uninstall and profile retention."

if ($Baseline041) {
    foreach ($mode in @('manual', 'Qt handoff')) {
        Invoke-DesktopProcess $baseline.FullName "$silent /NOICONS /LANG=en $custom"
        Assert-Installation '0.4.1' 'en'
        Assert-ProfileIntact
        Invoke-DesktopProcess $binary '--self-check'
        Assert-ProfileIntact
        $before = (Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash
        if ($mode -eq 'manual') {
            Invoke-DesktopProcess $Installer "$silent /NOICONS /LANG=en"
        } else {
            Invoke-VerifiedHandoff
        }
        if ((Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash -eq $before) {
            throw 'The upgrade did not replace the v0.4.1 executable.'
        }
        Test-InstalledDesktop 'en'
        Write-Host "Verified $mode from v0.4.1 to $version ($env:TARGET_ARCH), startup, uninstall and profile retention."
    }
}
