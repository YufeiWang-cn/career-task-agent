[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Python,
    [Parameter(Mandatory = $true)][string]$ISCC,
    [ValidateSet('x64', 'arm64')][string]$Architecture = 'x64',
    [string]$OutputDirectory
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
foreach ($tool in @($Python, $ISCC)) {
    if ($tool -notmatch '^(?:[A-Za-z]:[\\/]|\\\\)' -or
        -not (Test-Path -LiteralPath $tool -PathType Leaf)) {
        throw "Expected an absolute path to an executable: $tool"
    }
}

$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $root 'src'
$package = Join-Path $src 'deepseek_agent'
$entry = Join-Path $root 'packaging\desktop.py'
$icon = Join-Path $PSScriptRoot 'CareerTask.ico'
$scriptFile = Join-Path $PSScriptRoot 'installer.iss'
foreach ($file in @($entry, $icon, $scriptFile, "$package\prompts\system.md", "$package\prompts\career.md")) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing input: $file" }
}

# Read only [project] so tool configuration cannot change the installer version.
$toml = Get-Content -LiteralPath (Join-Path $root 'pyproject.toml') -Raw -Encoding UTF8
$project = [regex]::Match($toml, '(?ms)^\[project\]\s*\r?\n(.*?)(?=^\[|\z)').Groups[1].Value
$version = [regex]::Match($project, '(?m)^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$').Groups[1].Value
if (-not $version) { throw 'Expected a stable X.Y.Z version in pyproject.toml.' }

$Architecture = $Architecture.ToLowerInvariant()
$arm = $Architecture -eq 'arm64'
$platform = if ($arm) { 'win-arm64' } else { 'win-amd64' }
& $Python -I -c "import PyInstaller, sysconfig; assert PyInstaller.__version__.split('.')[0] == '6' and sysconfig.get_platform() == '$platform'"
if ($LASTEXITCODE -ne 0) { throw "Use a native $platform Python environment with PyInstaller 6." }

# Keep other architectures and Python ABIs out of this executable's library
# search path. Do not remove any files from a previous installation.
$abi = & $Python -I -c "import sys; print('%d%d' % sys.version_info[:2])"
if ($LASTEXITCODE -ne 0 -or $abi -notmatch '^3[0-9]+$') { throw 'Unknown Python ABI.' }
$contentDir = "_runtime-$Architecture-py$abi"

# On Windows 11 ARM a complete x64 build can run under emulation. Check the actual PE headers too.
function Assert-DesktopArchitecture([string]$Path) {
    $expected = if ($arm) { 0xAA64 } else { 0x8664 }
    $reader = [IO.BinaryReader]::new([IO.File]::OpenRead($Path))
    try {
        if ($reader.ReadUInt16() -ne 0x5A4D) { throw "Missing MZ header in $Path." }
        $reader.BaseStream.Position = 0x3C
        $reader.BaseStream.Position = $reader.ReadUInt32()
        if ($reader.ReadUInt32() -ne 0x4550 -or $reader.ReadUInt16() -ne $expected) {
            throw "Expected a native $Architecture binary in $Path."
        }
    } finally { $reader.Dispose() }
}

$destination = if ($OutputDirectory) {
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
} else {
    Join-Path $root 'dist'
}

# Never reuse a previous onedir tree or package the repository root.
$buildRoot = [IO.Directory]::CreateDirectory((Join-Path $root 'build')).FullName
$stageName = 'windows-' + [guid]::NewGuid().ToString('N')
$stage = (New-Item -ItemType Directory -Path (Join-Path $buildRoot $stageName)).FullName
$bundle = Join-Path $stage 'dist\CareerTask'
$suffix = if ($arm) { '-arm64' } else { '' }
$installerName = "CareerTask-Setup-$version$suffix.exe"
Push-Location -LiteralPath $stage
try {
    Copy-Item -LiteralPath $icon -Destination (Join-Path $stage 'icon.ico')
    Set-Content -LiteralPath (Join-Path $stage 'desktop-version.txt') -Value $version -Encoding ASCII
    $metadata = "deepseek_agent-$version.dist-info"
    New-Item -ItemType Directory -Path $metadata | Out-Null
    @('Metadata-Version: 2.1', 'Name: deepseek-agent', "Version: $version") |
        Set-Content -LiteralPath "$metadata\METADATA" -Encoding ASCII

    $options = @(
        '--noconfirm', '--onedir', '--windowed', '--noupx',
        '--contents-directory', $contentDir,
        '--name', 'CareerTask', '--icon', $icon, '--paths', $src,
        '--exclude-module', 'tkinter', '--exclude-module', '_tkinter',
        '--exclude-module', 'deepseek_agent.ui', '--exclude-module', 'deepseek_agent.web',
        '--exclude-module', 'deepseek_agent.web_app', '--exclude-module', 'deepseek_agent.gui_app',
        '--exclude-module', 'PySide6.QtWebEngineCore', '--exclude-module', 'PySide6.QtWebEngineWidgets',
        '--add-data', 'icon.ico:deepseek_agent',
        '--add-data', 'desktop-version.txt:deepseek_agent',
        '--add-data', "$($metadata):$metadata",
        '--add-data', "$package\prompts\*.md:deepseek_agent/prompts",
        '--collect-submodules', 'openai',
        '--recursive-copy-metadata', 'openai',
        '--copy-metadata', 'pypdf',
        '--copy-metadata', 'python-dotenv'
    )
    & $Python -I -m PyInstaller @options $entry
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }

    foreach ($item in @('CareerTask.exe', "$contentDir\deepseek_agent\icon.ico",
                        "$contentDir\deepseek_agent\desktop-version.txt",
                        "$contentDir\deepseek_agent\prompts\system.md",
                        "$contentDir\deepseek_agent\prompts\career.md")) {
        if (-not (Test-Path -LiteralPath (Join-Path $bundle $item) -PathType Leaf)) {
            throw "Incomplete PyInstaller output: $item"
        }
    }
    Assert-DesktopArchitecture (Join-Path $bundle 'CareerTask.exe')
    Assert-DesktopArchitecture (Join-Path $bundle "$contentDir\PySide6\Qt6Core.dll")
    $runtime = @(Get-ChildItem -LiteralPath (Join-Path $bundle $contentDir) -File |
        Where-Object { $_.Name -match '^python3[0-9]+\.dll$' })
    if ($runtime.Count -ne 1) { throw 'Expected one native Python runtime.' }
    Assert-DesktopArchitecture $runtime[0].FullName
    $versionFile = Join-Path $bundle "$contentDir\deepseek_agent\desktop-version.txt"
    if ((Get-Content -LiteralPath $versionFile -Raw -Encoding ASCII).Trim() -ne $version) {
        throw 'Bundled desktop version differs from the installer.'
    }
    $privateFiles = Get-ChildItem -LiteralPath $bundle -Recurse -Force -File |
        Where-Object { $_.Name -match '^\.env($|\.)|\.(sqlite3?|db|log)$' }
    if ($privateFiles) { throw 'Unexpected local configuration or data in bundle.' }

    & $Python -I (Join-Path $root 'packaging\notices.py') $bundle --check-qt
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath "$bundle\THIRD-PARTY-NOTICES.txt")) {
        throw 'Missing third-party license notices.'
    }
    $probe = Start-Process -FilePath (Join-Path $bundle 'CareerTask.exe') `
        -ArgumentList '--self-check' -WindowStyle Hidden -PassThru -Wait
    if ($probe.ExitCode -ne 0) { throw 'Offline desktop self-check failed.' }

    & $ISCC "/DProductVersion=$version" "/DTargetArch=$Architecture" "/DBundleDir=$bundle" "/O$stage" $scriptFile
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }
    [IO.Directory]::CreateDirectory($destination) | Out-Null
    $output = Join-Path $destination $installerName
    Copy-Item -LiteralPath (Join-Path $stage $installerName) -Destination $output -Force
    $digest = (Get-FileHash -LiteralPath $output -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText("$output.sha256", "$digest  $installerName" + [Environment]::NewLine, [Text.Encoding]::ASCII)
    Write-Output $output
}
finally {
    Pop-Location
    # Delete only this run's unique temporary directory inside the project.
    $actual = (Resolve-Path -LiteralPath $stage).Path
    if ($actual -eq (Join-Path $buildRoot $stageName) -and
        ((Get-Item -LiteralPath $actual).Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0) {
        Remove-Item -LiteralPath $actual -Recurse -Force
    }
}
