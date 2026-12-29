# Disposable files and mock shortcuts only. Never calls Setup or opens the terminal.
. "$PSScriptRoot/setup.ps1"
function Assert($condition) { if (!$condition) { throw 'Unexpected result.' } }
function Rejected($action) {
    try { & $action } catch { return }
    throw 'Expected rejection.'
}
$work = Join-Path ([IO.Path]::GetTempPath()) ('test-' + [guid]::NewGuid())
try {
    $src = Join-Path $work 'release with spaces'
    $root = Join-Path $work 'install & test'
    $null = [IO.Directory]::CreateDirectory((Join-Path $src 'app/assets'))
    $null = [IO.Directory]::CreateDirectory($root)
    [IO.File]::Copy("$PSScriptRoot/setup.ps1","$src/setup.ps1")
    $bin = "$src/app/$Exe"
    $asset = "$src/app/assets/test file.txt"
    [IO.File]::WriteAllText($asset, 'hello')
    [IO.File]::Copy("$PSScriptRoot/sable-tray.ps1","$src/app/sable-tray.ps1")
    [IO.File]::WriteAllText("$src/app/sable-relay.ico", 'fixture icon')
    function Release($version) {
        [IO.File]::WriteAllText($bin, $version)
        $lines = @("$(Digest $bin)  app/$Exe","$(Digest $asset)  app/assets/test file.txt")
        foreach ($name in @('sable-tray.ps1','sable-relay.ico')) {
            $lines += "$(Digest (Join-Path $src "app/$name"))  app/$name"
        }
        [IO.File]::WriteAllLines("$src/$Manifest", [string[]]$lines)
    }
    [IO.File]::WriteAllText($bin, 'legacy')
    [IO.File]::WriteAllText("$src/$Manifest", "$(Digest $bin)  app/$Exe")
    Assert ((Payload $src).Count -eq 1)
    Rejected { Install-Build $src $root }
    Release 'first'
    [IO.File]::WriteAllText($bin,'tampered')
    Rejected { Install-Build $src $root }
    Assert (![IO.Directory]::GetFileSystemEntries($root).Length)
    Release 'first'
    [IO.File]::AppendAllText("$src/$Manifest", "$(Digest $bin)  app/../setup.ps1")
    Rejected { Install-Build $src $root }
    Release 'first'
    $first = Install-Build $src $root
    Assert ($first -eq (Install-Build $src $root))
    [IO.File]::WriteAllText("$first/app/$Exe",'changed')
    Rejected { Install-Build $src $root }
    Rejected { Remove-Builds @($first) }
    Assert ([IO.File]::ReadAllText("$first/app/$Exe") -eq 'changed')
    [IO.File]::WriteAllText("$first/app/$Exe",'first')
    Release 'second'
    $second = Install-Build $src $root
    Assert ($second -ne $first)
    [IO.File]::WriteAllText("$first/app/notes.txt",'preserve')
    [IO.File]::WriteAllText("$root/notes.txt",'preserve')
    $builds = @(Installed-Builds $root)
    Assert ($builds.Count -eq 2)
    $link = @{TargetPath=(Join-Path $first "app\$Exe"); Arguments=''; Description=$Marker}
    Assert-Shortcut $link 'start' 'remove' 'powershell.exe' $builds
    $link.Description = 'Different shortcut'
    Rejected { Assert-Shortcut $link 'start' 'remove' 'powershell.exe' $builds }
    $link.Description = $Marker
    $link.TargetPath = 'powershell.exe'
    $link.Arguments = '-NoProfile -File "' + $first + '\setup.ps1" -Uninstall'
    Assert-Shortcut $link 'remove' 'remove' 'powershell.exe' $builds
    $link.Arguments = '-NoProfile -File "other.ps1" -Uninstall'
    Rejected { Assert-Shortcut $link 'remove' 'remove' 'powershell.exe' $builds }
    $link.Arguments = '-NoProfile -File "' + $second + '\setup.ps1" -Connect'
    Assert-Shortcut $link 'connect' 'remove' 'powershell.exe' $builds 'connect'
    Rejected { Assert-Shortcut $link 'remove' 'remove' 'powershell.exe' $builds 'connect' }
    $link.Arguments += ' -Uninstall'
    Rejected { Assert-Shortcut $link 'connect' 'remove' 'powershell.exe' $builds 'connect' }
    $link.Arguments = '-NoProfile -File "other.ps1" -Connect'
    Rejected { Assert-Shortcut $link 'connect' 'remove' 'powershell.exe' $builds 'connect' }
    Assert ((@(Connect-Arguments '1') -join ' ') -eq 'pair --remote')
    Assert ((@(Connect-Arguments '2') -join ' ') -eq 'setup gmail')
    Assert ((@(Connect-Arguments '3') -join ' ') -eq 'setup calendar')
    Assert ((@(Connect-Arguments '4') -join ' ') -eq 'setup drive')
    Assert ((@(Connect-Arguments '5') -join ' ') -eq 'setup gmail calendar drive')
    Assert ((@(Connect-Arguments '6') -join ' ') -eq 'status')
    Assert (@(Connect-Arguments '1 --yes').Count -eq 0)
    Assert (@(Connect-Arguments '').Count -eq 0)
    # Simulate an existing installation and four Community links, without COM.
    $programs = Join-Path $work 'fixture programs'
    $desktop = Join-Path $work 'fixture desktop'
    $null = [IO.Directory]::CreateDirectory($programs)
    $null = [IO.Directory]::CreateDirectory($desktop)
    $legacy = Shortcut-Paths $programs $desktop $LegacyName
    $current = Shortcut-Paths $programs $desktop $Name
    Assert ($current.Start -eq (Join-Path $programs 'Nightfall Cortex.lnk'))
    Assert ($current.Connect -eq (Join-Path $programs 'Nightfall Cortex Connect.lnk'))
    Assert ($current.Remove -eq (Join-Path $programs 'Uninstall Nightfall Cortex.lnk'))
    Assert ($current.Icon -eq (Join-Path $desktop 'Nightfall Cortex.lnk'))
    Assert ($current.Tray -eq (Join-Path $programs 'Nightfall Cortex Tray.lnk'))
    Assert (!$legacy.Tray)
    Assert ($LegacyName -eq 'LarpCode Community')
    Assert ($Exe -eq 'larpcode-community.exe')
    $shell = [pscustomobject]@{ Items = @{} }
    Add-Member -InputObject $shell -MemberType ScriptMethod -Name CreateShortcut -Value {
        param($path)
        if (!$this.Items.ContainsKey($path)) {
            $item = [pscustomobject]@{Path=$path; TargetPath=''; Arguments=''; Description=''; WorkingDirectory=''; IconLocation=''}
            Add-Member -InputObject $item -MemberType ScriptMethod -Name Save -Value {
                [IO.File]::WriteAllText($this.Path, 'mock shortcut')
            }
            $this.Items[$path] = $item
        }
        return $this.Items[$path]
    }
    foreach ($path in $legacy.Values) {
        $item = $shell.CreateShortcut($path)
        $item.Description = 'LarpCode Community per-user installer v1'
        if ($path -eq $legacy.Connect -or $path -eq $legacy.Remove) {
            $item.TargetPath = 'powershell.exe'
            $arg = if ($path -eq $legacy.Connect) { '-Connect' } else { '-Uninstall' }
            $item.Arguments = '-NoProfile -File "' + $first + '\setup.ps1" ' + $arg
        } else {
            $item.TargetPath = Join-Path $first "app\$Exe"
        }
        $item.Save()
    }
    $previous = Shortcut-Paths $programs $desktop $PreviousName
    $item = $shell.CreateShortcut($previous.Icon)
    $item.Description = 'LarpCode Echo per-user installer v1'
    $item.TargetPath = Join-Path $first "app\$Exe"
    $item.Save()
    $sable = Shortcut-Paths $programs $desktop $SableName
    $item = $shell.CreateShortcut($sable.Tray)
    $item.Description = 'Sable Relay per-user installer v1'
    $item.TargetPath = 'powershell.exe'
    $item.Arguments = Tray-Arguments $first
    $item.Save()
    $relay = Shortcut-Paths $programs $desktop $RelayName
    $item = $shell.CreateShortcut($relay.Tray)
    $item.Description = 'Nightfall Relay per-user installer v1'
    $item.TargetPath = 'powershell.exe'
    $item.Arguments = Tray-Arguments $first
    $item.Save()
    $groups = @($legacy, $previous, $sable, $relay)
    $old = @(Owned-Links $shell $groups 'powershell.exe' $builds -Legacy)
    Assert ($old.Count -eq 7)
    # A conflict at a new name must block replacement and keep the old links.
    $blocked = $shell.CreateShortcut($current.Start)
    $blocked.Description = 'Unrelated'
    $blocked.Save()
    Rejected { Owned-Links $shell $current 'powershell.exe' $builds }
    Assert ($blocked.Description -eq 'Unrelated')
    foreach ($path in $old) { Assert ([IO.File]::Exists($path)) }
    [IO.File]::Delete($current.Start)
    # The user edits a legacy shortcut after preflight. It must survive.
    $shell.CreateShortcut($legacy.Connect).Arguments = '-NoProfile -File "other.ps1" -Connect'
    $newPaths = @($current.Start, $current.Connect, $current.Remove, $current.Icon, $current.Tray)
    Write-Links $shell $current $groups $newPaths 'powershell.exe' $builds $old $second $work
    Assert (@(Owned-Links $shell $current 'powershell.exe' @($second)).Count -eq 5)
    $tray = $shell.CreateShortcut($current.Tray)
    Assert ($tray.TargetPath -eq 'powershell.exe')
    Assert ($tray.Arguments -ceq ('-NoProfile -NonInteractive -STA -WindowStyle Hidden -File "' + $second + '\app\sable-tray.ps1"'))
    Assert ($tray.Arguments -notmatch 'ExecutionPolicy|RunAs')
    $tray.Arguments += ' other'
    Rejected { Owned-Links $shell $current 'powershell.exe' @($second) }
    $tray.Arguments = Tray-Arguments $second
    Assert (![IO.File]::Exists($previous.Icon))
    Assert (![IO.File]::Exists($sable.Tray))
    Assert (![IO.File]::Exists($relay.Tray))
    foreach ($path in $newPaths) {
        Assert ($shell.CreateShortcut($path).IconLocation -eq ((Join-Path $second 'app\sable-relay.ico') + ',0'))
    }
    Assert ([IO.File]::Exists($legacy.Connect))
    Assert (@(Owned-Links $shell $legacy 'powershell.exe' $builds -Legacy).Count -eq 0)
    foreach ($path in @($legacy.Start,$legacy.Remove,$legacy.Icon)) {
        Assert (![IO.File]::Exists($path))
    }
    # Reinstall without leaving duplicate shortcuts.
    Write-Links $shell $current $groups $newPaths 'powershell.exe' $builds @() $second $work
    Assert ([IO.Directory]::GetFiles($programs).Length -eq 5)
    Assert ([IO.Directory]::GetFiles($desktop).Length -eq 1)
    Remove-Builds $builds
    Assert (![IO.File]::Exists("$first/app/$Exe"))
    Assert (![IO.Directory]::Exists($second))
    Assert ([IO.File]::Exists("$first/app/notes.txt"))
    Assert ([IO.File]::Exists("$root/notes.txt"))
    Assert (@(Installed-Builds $root).Count -eq 0)
    Write-Host 'PASS Windows installer file checks'
} finally {
    if ([IO.Directory]::Exists($work)) { [IO.Directory]::Delete($work,$true) }
}
