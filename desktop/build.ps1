# Windows x64 release. Run from any directory with Python, Rust MSVC, and npm on PATH.
[CmdletBinding()]
param(
    [switch]$SkipBundle
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$workspace = Split-Path -Parent $PSScriptRoot
$tooling = Join-Path $PSScriptRoot 'tooling'
$work = Join-Path $PSScriptRoot 'work'
$bin = Join-Path $PSScriptRoot 'src-tauri/binaries'
$dist = Join-Path $PSScriptRoot 'dist'
$tauri = Join-Path $tooling 'node_modules/.bin/tauri.cmd'
$packaging = Join-Path $tooling 'python'
$pyinstallerVersion = '6.22.3'
$tauriVersion = '2.11.2'

New-Item -ItemType Directory -Force -Path $tooling, $work, $bin, $dist | Out-Null
if (-not (Test-Path (Join-Path $packaging 'PyInstaller/__main__.py'))) {
    python -m pip install --disable-pip-version-check --target $packaging "PyInstaller==$pyinstallerVersion"
}
if (-not (Test-Path $tauri)) {
    npm.cmd install --prefix $tooling --no-save --no-audit --no-fund "@tauri-apps/cli@$tauriVersion"
}

if (-not (Test-Path (Join-Path $packaging 'pypdf/__init__.py'))) {
    python -m pip install --disable-pip-version-check --target $packaging "pypdf==6.19.0"
}
$previousPythonPath = $env:PYTHONPATH
$previousCargoTarget = $env:CARGO_TARGET_DIR
$previousPyInstallerConfig = $env:PYINSTALLER_CONFIG_DIR
try {
    $env:PYTHONPATH = $packaging
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $work 'pyinstaller-cache'
    $env:CARGO_TARGET_DIR = Join-Path $work 'target'
    Push-Location $workspace
    try {
        python (Join-Path $PSScriptRoot 'make_icon.py')
        $assets = @('index.html', 'app.js', 'style.css', 'doc-ui.js', 'doc-ui.css', 'portraits.png')
        foreach ($folder in @('backend', 'providers', 'integrations', 'characters', 'memory', 'assets')) {
            if (Test-Path -LiteralPath $folder -PathType Container) {
                $assets += Get-ChildItem -LiteralPath $folder -Recurse -File |
                    Where-Object { $_.Extension -in @('.json', '.toml', '.png', '.svg', '.txt', '.md', '.css', '.js', '.woff2') } |
                    ForEach-Object { [IO.Path]::GetRelativePath($workspace, $_.FullName) }
            }
        }

        $arguments = @(
            '--noconfirm',
            '--onefile',
            '--console',
            '--name', 'agora-backend-x86_64-pc-windows-msvc',
            '--distpath', $bin,
            '--workpath', (Join-Path $work 'pyinstaller-build'),
            '--specpath', $work,
            '--paths', $workspace,
            '--icon', (Join-Path $PSScriptRoot 'src-tauri/icons/icon.ico')
        )
        foreach ($asset in $assets) {
            $destination = Split-Path -Parent $asset
            if (-not $destination) { $destination = '.' }
            $source = Join-Path $workspace $asset
            $arguments += @('--add-data', "${source}:${destination}")
        }
        foreach ($package in @('backend', 'providers', 'integrations', 'characters', 'memory')) {
            if (Test-Path (Join-Path $package '__init__.py')) {
                $arguments += @('--collect-submodules', $package)
            }
        }
        python -m PyInstaller @arguments (Join-Path $workspace 'agora.py')
    } finally {
        Pop-Location
    }
    Push-Location $PSScriptRoot
    try {
        $arguments = @('build', '--ci', '--target', 'x86_64-pc-windows-msvc')
        if ($SkipBundle) { $arguments += '--no-bundle' }
        & $tauri @arguments -- --locked
        if (-not $SkipBundle) {
            $installer = Get-ChildItem (Join-Path $env:CARGO_TARGET_DIR 'x86_64-pc-windows-msvc/release/bundle/nsis') -Filter '*-setup.exe' |
                Sort-Object LastWriteTime -Descending |
                Select-Object -First 1
            if (-not $installer) { throw 'Tauri yükleyicisi bulunamadı.' }
            Copy-Item -LiteralPath $installer.FullName -Destination $dist -Force
            Write-Output (Join-Path $dist $installer.Name)
        }
    } finally {
        Pop-Location
    }
} finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:CARGO_TARGET_DIR = $previousCargoTarget
    $env:PYINSTALLER_CONFIG_DIR = $previousPyInstallerConfig
}
