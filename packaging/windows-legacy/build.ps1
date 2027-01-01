[CmdletBinding()]
param(
    [switch]$SelfCheck,
    [switch]$CheckPlatforms,
    [switch]$Snapshot,
    [string]$ISCC
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$app = Join-Path $root 'apps\windows-legacy'
$icon = Join-Path $root 'packaging\windows\CareerTask.ico'
$fx = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319'
$csc = Join-Path $fx 'csc.exe'
$installer = Join-Path $PSScriptRoot 'installer.iss'
if (-not (Test-Path -LiteralPath $csc -PathType Leaf)) {
    throw 'The Windows .NET Framework 4.8 compiler is required.'
}
if ($CheckPlatforms -and -not [Environment]::Is64BitOperatingSystem) {
    throw 'The x86 and x64 checks require a 64-bit Windows host.'
}
if ($ISCC) {
    $ISCC = (Get-Item -LiteralPath $ISCC).FullName
    if (-not (Test-Path -LiteralPath $ISCC -PathType Leaf)) { throw 'Expected a path to ISCC.exe.' }
}

# Use the same project version as the Qt installer. Never edit the checked-out sources.
$toml = Get-Content -LiteralPath (Join-Path $root 'pyproject.toml') -Raw -Encoding UTF8
$project = [regex]::Match($toml, '(?ms)^\[project\]\s*\r?\n(.*?)(?=^\[|\z)').Groups[1].Value
$version = [regex]::Match($project, '(?m)^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$').Groups[1].Value
if (-not $version -or ([version]$version).ToString(3) -cne $version) {
    throw 'Expected a stable X.Y.Z version in pyproject.toml.'
}
$build = [IO.Directory]::CreateDirectory((Join-Path $root 'build')).FullName
$stage = Join-Path $build ('windows-legacy-' + [guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $stage)
$info = Join-Path $stage 'BuildInfo.g.cs'
$manifest = Join-Path $stage 'app.manifest'
$code = 'namespace CareerTaskLegacy { internal static class BuildInfo { internal const string Version = "' + $version + '"; } }'
[IO.File]::WriteAllText($info, $code)
$template = [IO.File]::ReadAllText((Join-Path $app 'app.manifest'))
if (-not $template.Contains('@VERSION@.0')) { throw 'Missing version in the application manifest.' }
[IO.File]::WriteAllText($manifest, $template.Replace('@VERSION@', $version))

$refs = @('System.dll', 'System.Core.dll', 'System.Xml.dll', 'System.Xaml.dll',
    'System.Net.Http.dll', 'System.Web.Extensions.dll', 'WPF\WindowsBase.dll',
    'WPF\PresentationCore.dll', 'WPF\PresentationFramework.dll')
$compile = @('/nologo', '/noconfig', '/target:winexe', '/optimize+', '/warnaserror+',
    '/langversion:5', '/codepage:65001', "/win32icon:$icon", "/resource:$icon,Icon.ico",
    "/resource:$app\Shell.xaml,Shell.xaml", "/win32manifest:$manifest")
foreach ($ref in $refs) { $compile += "/reference:$fx\$ref" }
foreach ($file in 'Program.cs', 'Service.cs', 'Workspace.cs', 'UiText.cs', 'LanguagePreference.cs', 'Notice.cs', 'Checks.cs') {
    $compile += (Join-Path $app $file)
}
$compile += $info

function Build-LegacyApp([string]$platform, [string]$file) {
    & $csc "/platform:$platform" "/define:check_$platform" "/out:$file" @compile
    if ($LASTEXITCODE -ne 0) { throw "C# compilation failed ($platform)." }
    if ([Reflection.AssemblyName]::GetAssemblyName($file).Version.ToString() -ne "$version.0") {
        throw "Unexpected assembly version ($platform)."
    }
    Write-Host "Built $file ($platform, $version)"
}

function Test-LegacyApp([string]$file, [bool]$preview) {
    $options = @('--self-check')
    if ($preview) { $options += '--snapshot' }
    $task = Start-Process -FilePath $file -ArgumentList $options -WorkingDirectory $stage -WindowStyle Hidden -PassThru
    try {
        if (-not $task.WaitForExit(120000)) {
            $task.Kill()
            $task.WaitForExit()
            throw "Offline check timed out for $file."
        }
        if ($task.ExitCode -ne 0) { throw "Offline check failed for $file at stage $($task.ExitCode)." }
        Write-Host "Offline checks passed for $file"
    } finally {
        $task.Dispose()
    }
}

$out = Join-Path $stage 'CareerTaskLegacy.exe'
Build-LegacyApp 'anycpu' $out
if ($SelfCheck -or $Snapshot -or $CheckPlatforms -or $ISCC) { Test-LegacyApp $out ([bool]$Snapshot) }
if ($CheckPlatforms) {
    foreach ($arch in 'x86', 'x64') {
        $target = Join-Path $stage "check-$arch.exe"
        Build-LegacyApp $arch $target
        Test-LegacyApp $target $false
    }
}

# Only the verified AnyCPU executable goes into the installer.
if ($ISCC) {
    & $ISCC '/Qp' "/DProductVersion=$version" "/DBundleDir=$stage" "/O$stage" $installer
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }
    $name = "CareerTask-Legacy-Setup-$version.exe"
    $package = Join-Path $stage $name
    $digest = (Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText("$package.sha256", "$digest  $name" + [Environment]::NewLine, [Text.Encoding]::ASCII)
    Write-Host "Installer: $package"
    Write-Host "SHA-256: $digest"
}
