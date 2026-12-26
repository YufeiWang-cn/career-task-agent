[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Python,
    [Parameter(Mandatory = $true)][string]$ISCC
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

& $Python -I -c "import PyInstaller, sysconfig; assert PyInstaller.__version__.split('.')[0] == '6' and sysconfig.get_platform() == 'win-amd64'"
if ($LASTEXITCODE -ne 0) { throw 'Use an x64 Windows Python environment with PyInstaller 6.' }

# Never reuse a previous onedir tree or package the repository root.
$buildRoot = [IO.Directory]::CreateDirectory((Join-Path $root 'build')).FullName
$stageName = 'windows-' + [guid]::NewGuid().ToString('N')
$stage = (New-Item -ItemType Directory -Path (Join-Path $buildRoot $stageName)).FullName
$bundle = Join-Path $stage 'dist\CareerTask'
$installerName = "CareerTask-Setup-$version.exe"
$destination = Join-Path $root 'dist'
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
        '--copy-metadata', 'openai', '--copy-metadata', 'pydantic',
        '--copy-metadata', 'httpx', '--copy-metadata', 'pypdf',
        '--copy-metadata', 'python-dotenv'
    )
    & $Python -I -m PyInstaller @options $entry
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }

    foreach ($item in @('CareerTask.exe', '_internal\deepseek_agent\icon.ico',
                        '_internal\deepseek_agent\desktop-version.txt',
                        '_internal\deepseek_agent\prompts\system.md',
                        '_internal\deepseek_agent\prompts\career.md')) {
        if (-not (Test-Path -LiteralPath (Join-Path $bundle $item) -PathType Leaf)) {
            throw "Incomplete PyInstaller output: $item"
        }
    }
    $versionFile = Join-Path $bundle '_internal\deepseek_agent\desktop-version.txt'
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

    & $ISCC "/DProductVersion=$version" "/DBundleDir=$bundle" "/O$stage" $scriptFile
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }
    [IO.Directory]::CreateDirectory($destination) | Out-Null
    $output = Join-Path $destination $installerName
    Copy-Item -LiteralPath (Join-Path $stage $installerName) -Destination $output -Force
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
