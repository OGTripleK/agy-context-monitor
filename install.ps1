<#
.SYNOPSIS
  Install, update, or uninstall the Antigravity Desktop Context Monitor plugin.

.DESCRIPTION
  Installs agy-context-monitor into "$HOME\.gemini\config\plugins\agy-context-monitor".
  - When run from a local checkout (plugin.json present), copies the plugin files
    (or creates a directory junction with -Link for live development).
  - When run standalone (e.g., via `irm ... | iex`), clones or updates from GitHub.

.PARAMETER Link
  Create a directory junction instead of copying (only when run from a local checkout).

.PARAMETER Uninstall
  Remove the installed plugin from "$HOME\.gemini\config\plugins\agy-context-monitor".
#>
[CmdletBinding()]
param(
  [switch]$Link,
  [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'

$PluginName = 'agy-context-monitor'
$RepoUrl    = 'https://github.com/OGTripleK/agy-context-monitor.git'
$PluginsDir = Join-Path $HOME '.gemini\config\plugins'
$TargetDir  = Join-Path $PluginsDir $PluginName

function Test-Python3 {
  foreach ($candidate in @(
    @{ Cmd = 'python';  Args = @('--version') },
    @{ Cmd = 'py';      Args = @('-3', '--version') },
    @{ Cmd = 'python3'; Args = @('--version') }
  )) {
    try {
      $out = & $candidate.Cmd @($candidate.Args) 2>&1 | Out-String
      if ($out -match '^Python 3\.') {
        return $out.Trim()
      }
    } catch { }
  }
  return $null
}

if ($Uninstall) {
  if (Test-Path $TargetDir) {
    $item = Get-Item $TargetDir -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
      cmd /c rmdir "$TargetDir" | Out-Null
    } else {
      Remove-Item -Path $TargetDir -Recurse -Force
    }
    Write-Host "Removed $TargetDir" -ForegroundColor Green
    Write-Host "Restart Antigravity Desktop to finish uninstalling."
  } else {
    Write-Host "Plugin is not installed at $TargetDir" -ForegroundColor Yellow
  }
  exit 0
}

$pyVersion = Test-Python3
if (-not $pyVersion) {
  Write-Warning "Python 3 was not found on PATH. The plugin requires Python 3 (https://www.python.org/downloads/)."
} else {
  Write-Host "Detected $pyVersion" -ForegroundColor DarkGray
}

New-Item -ItemType Directory -Path $PluginsDir -Force | Out-Null

$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$LocalManifest = Join-Path $ScriptDir 'plugin.json'

if (Test-Path $LocalManifest) {
  # Local checkout install
  if (Test-Path $TargetDir) {
    $item = Get-Item $TargetDir -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
      cmd /c rmdir "$TargetDir" | Out-Null
    } else {
      Remove-Item -Path $TargetDir -Recurse -Force
    }
  }

  if ($Link) {
    New-Item -ItemType Junction -Path $TargetDir -Target $ScriptDir | Out-Null
    Write-Host "Linked $TargetDir -> $ScriptDir" -ForegroundColor Green
  } else {
    New-Item -ItemType Directory -Path $TargetDir -Force | Out-Null
    $exclude = @('.git', '__pycache__', '.data', 'agy-context-monitor.zip')
    Get-ChildItem -Path $ScriptDir -Force | Where-Object { $exclude -notcontains $_.Name } | ForEach-Object {
      Copy-Item -Path $_.FullName -Destination $TargetDir -Recurse -Force
    }
    Write-Host "Installed to $TargetDir" -ForegroundColor Green
  }
} else {
  # Standalone remote install via git
  if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "git is required for remote installation. Install Git or run install.ps1 from a downloaded copy of the repo."
  }
  if (Test-Path (Join-Path $TargetDir '.git')) {
    Write-Host "Updating existing installation in $TargetDir..." -ForegroundColor Cyan
    git -C $TargetDir pull --ff-only
  } else {
    if (Test-Path $TargetDir) {
      Remove-Item -Path $TargetDir -Recurse -Force
    }
    Write-Host "Cloning $RepoUrl into $TargetDir..." -ForegroundColor Cyan
    git clone $RepoUrl $TargetDir
  }
  Write-Host "Installed to $TargetDir" -ForegroundColor Green
}

Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Restart Antigravity Desktop."
Write-Host "  2. Open Customizations -> Installed and enable 'Context Monitor'."
Write-Host "  3. Open any conversation and open 'Context Monitor' in the right-side panel."
