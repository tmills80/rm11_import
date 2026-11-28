<#
.SYNOPSIS
    Install the RootsMagic 11 import addon into the local Gramps.

.DESCRIPTION
    Copies the addon's runtime files into the Gramps user plugin
    directory, so that Gramps finds it the next time it starts.

    Gramps only loads an addon whose `gramps_target_version` matches the
    running Gramps exactly, so this script checks that the addon matches
    the Gramps it finds before it copies anything.

.EXAMPLE
    .\install.ps1
    .\install.ps1 -Python C:\path\to\gramps-venv\Scripts\python.exe
#>
[CmdletBinding()]
param(
    # The Python that has Gramps installed. Defaults to the addon's own
    # virtual environment, then to whatever `python` is on the path.
    [string]$Python
)

$ErrorActionPreference = 'Stop'

$addonDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$addonName = 'Rm11Import'

# --- work out which Gramps this is for ------------------------------------
if (-not $Python) {
    $local = Join-Path $addonDir '.venv\Scripts\python.exe'
    if (Test-Path $local) {
        $Python = $local
    } else {
        $Python = 'python'
    }
}

$version = & $Python -c "import gramps.version as v; print('%d.%d' % v.VERSION_TUPLE[0:2])" 2>$null
if (-not $version) {
    throw "Could not work out the Gramps version from '$Python'. Is Gramps installed for it?"
}
$target = "$version".Trim()

$gprFile = Join-Path $addonDir "$addonName.gpr.py"
$gprText = Get-Content $gprFile -Raw
if ($gprText -notmatch 'gramps_target_version\s*=\s*"([\d.]+)"') {
    throw "Could not read gramps_target_version from $gprFile"
}
$addonTarget = $Matches[1]

if ($addonTarget -ne $target) {
    throw ("The addon targets Gramps $addonTarget but the Gramps found is $target. " +
           "Gramps refuses to load an addon that does not match its own version exactly.")
}

# --- where Gramps looks for addons ----------------------------------------
$configRoot = if ($env:GRAMPSHOME) {
    $env:GRAMPSHOME
} else {
    Join-Path $env:APPDATA 'gramps'
}
$versionSegment = $target -replace '\.', ''
$pluginDir = Join-Path $configRoot "gramps$versionSegment\plugins"
$destDir = Join-Path $pluginDir $addonName

Write-Host "Installing $addonName for Gramps $target"
Write-Host "  into $destDir"

if (Test-Path $destDir) {
    Remove-Item -Recurse -Force $destDir
}
New-Item -ItemType Directory -Force -Path $destDir | Out-Null

# The runtime files. The tests and the build metadata do not belong in
# an installed addon.
foreach ($file in @("$addonName.py", "$addonName.gpr.py")) {
    Copy-Item (Join-Path $addonDir $file) $destDir
}
foreach ($package in @('rmimport', 'rmread')) {
    Copy-Item -Recurse -Force (Join-Path $addonDir $package) $destDir
}

# Byte-compiled leftovers are not worth carrying across.
Get-ChildItem -Recurse -Directory -Filter '__pycache__' $destDir |
    ForEach-Object { Remove-Item -Recurse -Force $_.FullName }

Write-Host "Done. Start Gramps and use File > Import > RootsMagic 11."
Write-Host "Gramps picks up new addons at start-up; if it is already running, restart it."
