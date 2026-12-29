#requires -Version 5.1
param([switch]$Uninstall, [switch]$Connect)

$ErrorActionPreference = 'Stop'
$Name = 'Nightfall Cortex'
# Keep the existing per-user installation root and profile on upgrade.
$LegacyName = 'LarpCode Community'
$PreviousName = 'LarpCode Echo'
$RelayName = 'Nightfall Relay'
$SableName = 'Sable Relay'
$LegacyMarker = "$LegacyName per-user installer v1"
$Exe = 'larpcode-community.exe'
$Manifest = 'SHA256SUMS.txt'
$Marker = "$Name per-user installer v1"

function Assert-Plain($Path) {
    if ([IO.File]::GetAttributes($Path) -band [IO.FileAttributes]::ReparsePoint) {
        throw "Unexpected link in the installation path: $Path"
    }
}

function Digest($Path) {
    Assert-Plain $Path
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Payload($Base) {
    $list = Join-Path $Base $Manifest
    Assert-Plain $list
    $files = @{}
    foreach ($line in [IO.File]::ReadAllLines($list)) {
        if ($line -cnotmatch '^([0-9a-fA-F]{64})  (app/[a-zA-Z0-9_+@., /()-]+)$') {
            throw 'Invalid checksum list. Extract the complete Windows release again.'
        }
        $key = $Matches[2]
        $hash = $Matches[1]
        if ($files.ContainsKey($key)) { throw "Duplicate file: $key" }
        $path = $Base
        foreach ($part in $key.Split('/')) {
            if (!$part -or $part.TrimEnd(' ','.') -ne $part -or
                $part -match '^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)') {
                throw "Invalid file path: $key"
            }
            $path = Join-Path $path $part
            Assert-Plain $path
        }
        if ((Digest $path) -ne $hash) { throw "File check failed: $key" }
        $files.Add($key, $hash)
    }
    if (!$files.ContainsKey("app/$Exe")) { throw 'Missing terminal executable in checksum list.' }
    return $files
}

function Build-Id($Base) {
    $a = Digest (Join-Path $Base $Manifest)
    $b = Digest (Join-Path $Base 'setup.ps1')
    return 'build-' + $a.Substring(0,24) + '-' + $b.Substring(0,16)
}

function Install-Build($Source, $Root) {
    $files = Payload $Source
    # Check new shortcut targets here. Older, pre-tray builds must still uninstall.
    if (!$files.ContainsKey('app/sable-tray.ps1') -or !$files.ContainsKey('app/sable-relay.ico')) {
        throw 'Missing tray or icon. Extract a complete Windows release.'
    }
    $id = Build-Id $Source
    $dst = Join-Path $Root $id
    if (Test-Path -LiteralPath $dst) {
        Assert-Plain $dst
        if ((Build-Id $dst) -ne $id) { throw 'Existing installation changed. No overwrite.' }
        $null = Payload $dst
        return $dst
    }
    $stage = Join-Path $Root ('stage-' + [guid]::NewGuid().ToString('N'))
    $null = [IO.Directory]::CreateDirectory($stage)
    try {
        foreach ($key in (@($files.Keys) + @($Manifest,'setup.ps1'))) {
            $out = Join-Path $stage $key
            $null = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($out))
            [IO.File]::Copy((Join-Path $Source $key),$out,$false)
        }
        if ((Build-Id $stage) -ne $id) { throw 'Package changed during installation.' }
        $null = Payload $stage
        [IO.Directory]::Move($stage,$dst)
    } finally {
        if ([IO.Directory]::Exists($stage)) { [IO.Directory]::Delete($stage,$true) }
    }
    return $dst
}

function Installed-Builds($Root) {
    foreach ($dir in [IO.Directory]::GetDirectories($Root,'build-*')) {
        if ([IO.Path]::GetFileName($dir) -cnotmatch '^build-[a-f0-9]{24}-[a-f0-9]{16}$') { continue }
        Assert-Plain $dir
        # An earlier uninstall may have kept an unrelated file in this folder.
        if (![IO.File]::Exists((Join-Path $dir $Manifest)) -and ![IO.File]::Exists((Join-Path $dir 'setup.ps1'))) { continue }
        if ((Build-Id $dir) -ne [IO.Path]::GetFileName($dir)) { throw "Changed installation: $dir" }
        $dir
    }
}

function Remove-Builds($Builds) {
    # Verify all builds before deleting anything. Never recursively delete installed folders.
    $paths = @()
    foreach ($dir in $Builds) {
        $files = Payload $dir
        foreach ($key in (@($files.Keys) + @($Manifest,'setup.ps1'))) {
            $path = Join-Path $dir $key
            [IO.File]::Open($path,'Open','Read','None').Dispose()
            $paths += $path
        }
    }
    foreach ($path in $paths) { [IO.File]::Delete($path) }
    foreach ($dir in $Builds) {
        foreach ($path in $paths) {
            if (!$path.StartsWith($dir + [IO.Path]::DirectorySeparatorChar)) { continue }
            $parent = [IO.Path]::GetDirectoryName($path)
            while ($parent -ne $dir -and [IO.Directory]::Exists($parent) -and
                   [IO.Directory]::GetFileSystemEntries($parent).Length -eq 0) {
                [IO.Directory]::Delete($parent)
                $parent = [IO.Path]::GetDirectoryName($parent)
            }
        }
        if (![IO.Directory]::GetFileSystemEntries($dir).Length) { [IO.Directory]::Delete($dir) }
    }
}

function Connect-Arguments([string]$Choice) {
    switch -Exact ($Choice) {
        '1' { return @('pair', '--remote') }
        '2' { return @('setup', 'gmail') }
        '3' { return @('setup', 'calendar') }
        '4' { return @('setup', 'drive') }
        '5' { return @('setup', 'gmail', 'calendar', 'drive') }
        '6' { return @('status') }
    }
}

function Connect-Menu {
    if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
        throw 'Open Nightfall Cortex Connect in an interactive terminal.'
    }
    Write-Host 'Nightfall Cortex Connect'
    Write-Host '  1  Pair an Android phone'
    Write-Host '  2  Gmail     3  Calendar     4  Drive'
    Write-Host '  5  All three Google apps (read only)'
    Write-Host '  6  Check local Google settings'
    $choice = Read-Host 'Choose 1-6 or press Enter to exit'
    $options = @(Connect-Arguments $choice)
    if (!$options.Count) { return }
    $root = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) $LegacyName
    Assert-Plain $root
    Assert-Plain $PSScriptRoot
    if ((Join-Path $root (Build-Id $PSScriptRoot)) -ne $PSScriptRoot) {
        throw 'Use the installed Nightfall Cortex Connect shortcut.'
    }
    $files = Payload $PSScriptRoot
    if ($choice -eq '1') {
        Write-Host 'Finish active tasks first. Pairing can restart the service.'
        Write-Host 'The HTTPS tunnel stays online. Anyone with the unused link can control your server.'
        if ((Read-Host 'Continue with remote pairing? [y/N]') -ne 'y') { return }
        & (Join-Path $PSScriptRoot "app\$Exe") @options
    } else {
        $script = 'app/community/integrations/google.py'
        if (!$files.ContainsKey($script)) { throw 'Google setup is missing. Install a complete release.' }
        $python = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
        if (!$python) { throw 'Install Python 3.8 or newer with the Windows py launcher to set up Google apps.' }
        & $python.Source -3 -IB (Join-Path $PSScriptRoot $script) @options
    }
    $result = $LASTEXITCODE
    $null = Read-Host 'Press Enter to close'
    exit $result
}

function Tray-Arguments($build) {
    return '-NoProfile -NonInteractive -STA -WindowStyle Hidden -File "' + $build + '\app\sable-tray.ps1"'
}

function Assert-Shortcut($link, $path, $remove, $powershell, $builds, $connectPath, $expected = $Marker, $trayPath = $null) {
    $owned = $false
    foreach ($build in $builds) {
        if ($trayPath -and $path -eq $trayPath) {
            $owned = $link.TargetPath -eq $powershell -and $link.Arguments -eq (Tray-Arguments $build)
        } elseif ($path -eq $connectPath) {
            $owned = $link.TargetPath -eq $powershell -and $link.Arguments -eq ('-NoProfile -File "' + $build + '\setup.ps1" -Connect')
        } elseif ($path -eq $remove) {
            $owned = $link.TargetPath -eq $powershell -and $link.Arguments -eq ('-NoProfile -File "' + $build + '\setup.ps1" -Uninstall')
        } else {
            $owned = $link.TargetPath -eq (Join-Path $build "app\$Exe") -and !$link.Arguments
        }
        if ($owned) { break }
    }
    if (!$owned -or $link.Description -cne $expected) { throw "Keeping an unrelated shortcut: $path" }
}

function Shortcut-Paths($programs, $desktop, $title) {
    $paths = @{
        Start = Join-Path $programs "$title.lnk"
        Connect = Join-Path $programs "$title Connect.lnk"
        Remove = Join-Path $programs "Uninstall $title.lnk"
        Icon = Join-Path $desktop "$title.lnk"
    }
    if ($title -eq $Name -or $title -eq $SableName -or $title -eq $RelayName) { $paths.Tray = Join-Path $programs "$title Tray.lnk" }
    return $paths
}

function Owned-Links($shell, $paths, $powershell, $builds, [switch]$Legacy) {
    if ($paths -is [array]) {
        foreach ($group in $paths) { Owned-Links $shell $group $powershell $builds -Legacy:$Legacy }
        return
    }
    foreach ($path in $paths.Values) {
        if (!(Test-Path -LiteralPath $path)) { continue }
        try {
            Assert-Plain $path
            $link = $shell.CreateShortcut($path)
            $expected = if (!$Legacy) { $Marker }
                elseif ([IO.Path]::GetFileNameWithoutExtension($paths.Start) -eq $PreviousName) { "$PreviousName per-user installer v1" }
                elseif ([IO.Path]::GetFileNameWithoutExtension($paths.Start) -eq $SableName) { "$SableName per-user installer v1" }
                elseif ([IO.Path]::GetFileNameWithoutExtension($paths.Start) -eq $RelayName) { "$RelayName per-user installer v1" }
                else { $LegacyMarker }
            Assert-Shortcut $link $path $paths.Remove $powershell $builds $paths.Connect $expected $paths.Tray
            $path
        } catch {
            # An unrelated old shortcut is outside Nightfall Cortex's namespace. A conflict
            # at the new destination must stop installation before any writes.
            if (!$Legacy) { throw }
        }
    }
}

function Write-Links($shell, $current, $legacy, $links, $powershell, $builds, $old, $build, $working) {
    foreach ($path in $links) {
        if (Test-Path -LiteralPath $path) {
            Assert-Plain $path
            Assert-Shortcut ($shell.CreateShortcut($path)) $path $current.Remove $powershell $builds $current.Connect $Marker $current.Tray
        }
        $link = $shell.CreateShortcut($path)
        $link.Description = $Marker
        $link.WorkingDirectory = $working
        $link.IconLocation = (Join-Path $build 'app\sable-relay.ico') + ',0'
        if ($path -eq $current.Tray) {
            $link.TargetPath = $powershell
            $link.Arguments = Tray-Arguments $build
        } elseif ($path -eq $current.Connect) {
            $link.TargetPath = $powershell
            $link.Arguments = '-NoProfile -File "' + $build + '\setup.ps1" -Connect'
        } elseif ($path -eq $current.Remove) {
            $link.TargetPath = $powershell
            $link.Arguments = '-NoProfile -File "' + $build + '\setup.ps1" -Uninstall'
        } else {
            $link.TargetPath = Join-Path $build "app\$Exe"
            $link.Arguments = ''
        }
        $link.Save()
        Assert-Plain $path
        Assert-Shortcut ($shell.CreateShortcut($path)) $path $current.Remove $powershell @($build) $current.Connect $Marker $current.Tray
    }
    # Keep every old shortcut until its replacement is installed and verified.
    foreach ($path in (Owned-Links $shell $legacy $powershell $builds -Legacy)) {
        if ($old -contains $path) { [IO.File]::Delete($path) }
    }
}

function Setup {
    $root = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) $LegacyName
    if (!(Test-Path -LiteralPath $root)) {
        if ($Uninstall) { throw 'No installation found.' }
        $null = [IO.Directory]::CreateDirectory($root)
    }
    Assert-Plain $root
    $builds = @(Installed-Builds $root)
    $programs = [Environment]::GetFolderPath('Programs')
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $shell = New-Object -ComObject WScript.Shell
    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $current = Shortcut-Paths $programs $desktop $Name
    $legacy = @(
        Shortcut-Paths $programs $desktop $LegacyName
        Shortcut-Paths $programs $desktop $PreviousName
        Shortcut-Paths $programs $desktop $SableName
        Shortcut-Paths $programs $desktop $RelayName
    )
    $owned = @(Owned-Links $shell $current $powershell $builds)
    $old = @(Owned-Links $shell $legacy $powershell $builds -Legacy)
    if ($Uninstall) {
        if (!$builds.Count -or (Read-Host 'Remove Nightfall Cortex? Your profile and chats will stay. [y/N]') -ne 'y') { return }
        Remove-Builds $builds
        foreach ($path in (Owned-Links $shell $current $powershell $builds)) {
            if ($owned -contains $path) { [IO.File]::Delete($path) }
        }
        foreach ($path in (Owned-Links $shell $legacy $powershell $builds -Legacy)) {
            if ($old -contains $path) { [IO.File]::Delete($path) }
        }
        if (![IO.Directory]::GetFileSystemEntries($root).Length) { [IO.Directory]::Delete($root) }
        Write-Host 'Nightfall Cortex removed. Your profile and chats are unchanged.'
        return
    }
    $links = @($current.Start, $current.Remove, $current.Connect, $current.Tray)
    if ($owned -contains $current.Icon -or @($legacy | Where-Object { $old -contains $_.Icon }).Count -gt 0 -or
        (Read-Host 'Add a desktop shortcut too? [y/N]') -eq 'y') {
        $links += $current.Icon
    }
    Write-Host 'Checking release files and installing for your account...'
    $build = Install-Build $PSScriptRoot $root
    Write-Links $shell $current $legacy $links $powershell $builds $old $build ([Environment]::GetFolderPath('UserProfile'))
    Write-Host 'Installed. Open Nightfall Cortex from the Start menu.'
    Write-Host 'For server controls, open Nightfall Cortex Tray.'
    Write-Host 'For Android or Google apps, open Nightfall Cortex Connect.'
}

if ($MyInvocation.InvocationName -ne '.') {
    try {
        if ($Connect -and $Uninstall) { throw 'Choose one installer command.' }
        if ($Connect) { Connect-Menu } else { Setup }
    }
    catch {
        Write-Host "Setup stopped. $($_.Exception.Message)" -ForegroundColor Red
        if ($Uninstall -or $Connect) { $null = Read-Host 'Press Enter to close' }
        exit 1
    }
}
