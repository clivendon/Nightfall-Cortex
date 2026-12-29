# Local development builds only. Preserve existing executable paths.
[CmdletBinding()]
param(
  [string]$Version,
  [string]$Binary,
  [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$localAppData = [Environment]::GetFolderPath("LocalApplicationData")
$installRoot = Join-Path $localAppData "Programs\LarpCode CLI"
$binDir = Join-Path $installRoot "bin"
$executable = Join-Path $binDir "larpcode.exe"
$shim = Join-Path ([Environment]::GetFolderPath("UserProfile")) ".local\bin\larpcode.cmd"

function Get-UserPath {
  $value = [Environment]::GetEnvironmentVariable("Path", "User")
  if ($value) { return $value }
  return ""
}

function Remove-FromUserPath {
  $entries = @((Get-UserPath) -split ";" | Where-Object { $_ -and $_.TrimEnd("\") -ine $binDir.TrimEnd("\") })
  [Environment]::SetEnvironmentVariable("Path", ($entries -join ";"), "User")
}

function Add-ToUserPath {
  $entries = @((Get-UserPath) -split ";" | Where-Object { $_ })
  if ($entries | Where-Object { $_.TrimEnd("\") -ieq $binDir.TrimEnd("\") }) { return }
  [Environment]::SetEnvironmentVariable("Path", (@($entries) + $binDir) -join ";", "User")
}

if ($Uninstall) {
  $running = @()
  try { $running = @(Get-CimInstance Win32_Process -Filter "Name = 'larpcode.exe'" -ErrorAction Stop) } catch {}
  $running | Where-Object { $_.CommandLine -match "serve --service" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  if ($running.Count) { Start-Sleep -Milliseconds 750 }
  $remaining = @()
  try { $remaining = @(Get-CimInstance Win32_Process -Filter "Name = 'larpcode.exe'" -ErrorAction Stop) } catch {}
  if ($remaining.Count) {
    throw "Close every window using this CLI, then run the uninstall again."
  }
  if (Test-Path -LiteralPath $executable) {
    try {
      Remove-Item -LiteralPath $executable -Force -ErrorAction Stop
    } catch {
      throw "Close every window using this CLI, then run the uninstall again."
    }
  }
  Remove-FromUserPath
  if (Test-Path -LiteralPath $shim) {
    $shimText = Get-Content -LiteralPath $shim -Raw -ErrorAction SilentlyContinue
    if ($shimText -match "larpcode\.exe") { Remove-Item -LiteralPath $shim -Force -ErrorAction SilentlyContinue }
  }
  if (Test-Path -LiteralPath $installRoot) {
    Remove-Item -LiteralPath $installRoot -Recurse -Force -ErrorAction SilentlyContinue
  }
  Write-Host ""
  Write-Host "LarpCode CLI removed from this account." -ForegroundColor Green
  Write-Host "Open a new terminal for the PATH change to take effect."
  return
}

$localVersion = $null
if ($Binary -and -not $Version) {
  $source = (Resolve-Path -LiteralPath $Binary -ErrorAction Stop).Path
  if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
    throw "The local build was not found at $source."
  }
} else {
  throw "Download Nightfall Relay at https://github.com/clivendon/Nightfall-Relay#start-here"
}

$temporary = Join-Path ([IO.Path]::GetTempPath()) ("larpcode-cli-" + [Guid]::NewGuid().ToString("N") + ".exe")
try {
    Write-Host "Installing Nightfall CLI from a local build..." -ForegroundColor Cyan
    Copy-Item -LiteralPath $source -Destination $temporary -Force
    $probe = @(& $temporary --version 2>&1)
    $probeExit = $LASTEXITCODE
    $localVersion = $probe | Select-Object -First 1
    if ($probeExit -ne 0 -or -not $localVersion) {
      throw "The local build did not run. Rebuild it with 'bun run build' and try again."
    }

  New-Item -ItemType Directory -Force -Path $binDir | Out-Null
  if (Test-Path -LiteralPath $executable) {
    $backup = "$executable.old-$PID"
    try {
      Move-Item -LiteralPath $executable -Destination $backup -Force
    } catch {
      throw "Close every window using this CLI, then run this installer again."
    }
    try {
      Move-Item -LiteralPath $temporary -Destination $executable -Force
      Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue
    } catch {
      if (Test-Path -LiteralPath $backup) {
        Move-Item -LiteralPath $backup -Destination $executable -Force -ErrorAction SilentlyContinue
      }
      throw
    }
  } else {
    Move-Item -LiteralPath $temporary -Destination $executable -Force
  }
} finally {
  if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue }
}

Add-ToUserPath
$env:Path = "$binDir;$env:Path"

Write-Host ""
  Write-Host "$localVersion (local build) installed." -ForegroundColor Green
Write-Host "  $executable"
Write-Host ""
Write-Host "Open a new terminal, then run:"
Write-Host "  larpcode --help"
