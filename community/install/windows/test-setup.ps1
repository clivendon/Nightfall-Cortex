# Pure file operations. Never calls Setup, opens the terminal, or changes shortcuts.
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
    function Release($version) {
        [IO.File]::WriteAllText($bin, $version)
        [IO.File]::WriteAllLines("$src/$Manifest", [string[]]@("$(Digest $bin)  app/$Exe","$(Digest $asset)  app/assets/test file.txt"))
    }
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
