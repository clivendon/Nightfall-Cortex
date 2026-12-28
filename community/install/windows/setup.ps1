#requires -Version 5.1
param([switch]$Uninstall, [switch]$Connect)

$ErrorActionPreference = 'Stop'
$Name = 'LarpCode Community'
$Exe = 'larpcode-community.exe'
$Manifest = 'SHA256SUMS.txt'
$Marker = 'LarpCode Community per-user installer v1'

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
        throw 'Open LarpCode Community Connect in an interactive terminal.'
    }
    Write-Host 'LarpCode Community Connect'
    Write-Host '  1  Pair an Android phone'
    Write-Host '  2  Gmail     3  Calendar     4  Drive'
    Write-Host '  5  All three Google apps (read only)'
    Write-Host '  6  Check local Google settings'
    $choice = Read-Host 'Choose 1-6 or press Enter to exit'
    $options = @(Connect-Arguments $choice)
    if (!$options.Count) { return }
    $root = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) $Name
    Assert-Plain $root
    Assert-Plain $PSScriptRoot
    if ((Join-Path $root (Build-Id $PSScriptRoot)) -ne $PSScriptRoot) {
        throw 'Use the installed LarpCode Community Connect shortcut.'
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

function Assert-Shortcut($link, $path, $remove, $powershell, $builds, $connectPath) {
    $owned = $false
    foreach ($build in $builds) {
        if ($path -eq $connectPath) {
            $owned = $link.TargetPath -eq $powershell -and $link.Arguments -eq ('-NoProfile -File "' + $build + '\setup.ps1" -Connect')
        } elseif ($path -eq $remove) {
            $owned = $link.TargetPath -eq $powershell -and $link.Arguments -eq ('-NoProfile -File "' + $build + '\setup.ps1" -Uninstall')
        } else {
            $owned = $link.TargetPath -eq (Join-Path $build "app\$Exe") -and !$link.Arguments
        }
        if ($owned) { break }
    }
    if (!$owned -or $link.Description -ne $Marker) { throw "Keeping an unrelated shortcut: $path" }
}

function Setup {
    $root = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) $Name
    if (!(Test-Path -LiteralPath $root)) {
        if ($Uninstall) { throw 'No installation found.' }
        $null = [IO.Directory]::CreateDirectory($root)
    }
    Assert-Plain $root
    $builds = @(Installed-Builds $root)
    $programs = [Environment]::GetFolderPath('Programs')
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $shell = New-Object -ComObject WScript.Shell
    $start = Join-Path $programs "$Name.lnk"
    $remove = Join-Path $programs "Uninstall $Name.lnk"
    $icon = Join-Path $desktop "$Name.lnk"
    $connectPath = Join-Path $programs "$Name Connect.lnk"
    $links = @($start, $remove, $connectPath)
    if ((Test-Path -LiteralPath $icon) -or (!$Uninstall -and (Read-Host 'Add a desktop shortcut too? [y/N]') -eq 'y')) {
        $links += $icon
    }
    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    foreach ($path in $links) {
        if (!(Test-Path -LiteralPath $path)) { continue }
        Assert-Plain $path
        $link = $shell.CreateShortcut($path)
        Assert-Shortcut $link $path $remove $powershell $builds $connectPath
    }
    if ($Uninstall) {
        if (!$builds.Count -or (Read-Host 'Remove LarpCode Community? Your profile and chats will stay. [y/N]') -ne 'y') { return }
        Remove-Builds $builds
        foreach ($path in $links) { [IO.File]::Delete($path) }
        if (![IO.Directory]::GetFileSystemEntries($root).Length) { [IO.Directory]::Delete($root) }
        Write-Host 'LarpCode Community removed. Your profile and chats are unchanged.'
        return
    }
    Write-Host 'Checking release files and installing for your account...'
    $build = Install-Build $PSScriptRoot $root
    foreach ($path in $links) {
        $link = $shell.CreateShortcut($path)
        $link.Description = $Marker
        $link.WorkingDirectory = [Environment]::GetFolderPath('UserProfile')
        if ($path -eq $connectPath) {
            $link.TargetPath = $powershell
            $link.Arguments = '-NoProfile -File "' + $build + '\setup.ps1" -Connect'
        } elseif ($path -eq $remove) {
            $link.TargetPath = $powershell
            $link.Arguments = '-NoProfile -File "' + $build + '\setup.ps1" -Uninstall'
        } else {
            $link.TargetPath = Join-Path $build "app\$Exe"
            $link.Arguments = ''
        }
        $link.Save()
    }
    Write-Host 'Installed. Open LarpCode Community from the Start menu.'
    Write-Host 'For Android or Google apps, open LarpCode Community Connect.'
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
