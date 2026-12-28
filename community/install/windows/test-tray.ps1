# Offline PowerShell tests. Child processes run this fixture only. No real server, UI or installer.
param([switch]$Fixture, [string]$Action, [string]$State)

if ($Fixture) {
    # Exercise both redirected pipes, including enough discarded output to fill a pipe.
    [Console]::Error.Write('x' * 90000)
    if ($Action -eq 'status') {
        if ($State -eq 'failed') { exit 1 }
        if ($State -eq 'on') { [Console]::WriteLine('http://127.0.0.1:4777') }
        else { [Console]::WriteLine('stopped') }
    } else { [Console]::Write('x' * 90000) }
    exit 0
}

. "$PSScriptRoot/sable-tray.ps1"
function Assert($condition) { if (!$condition) { throw "Unexpected result at $($MyInvocation.ScriptLineNumber)" } }

Assert ((Get-SableStatus "stopped`r`n" 0) -ceq 'Not detected')
Assert ((Get-SableStatus "http://127.0.0.1:4777`n" 0) -ceq 'Running')
Assert ((Get-SableStatus 'http://[::1]:4777' 0) -ceq 'Running')
Assert ((Get-SableStatus 'http://127.0.0.1:4777' 1) -ceq 'Unknown')
foreach ($bad in @('', "stopped`nerror", 'http://127.0.0.1:99999', 'https://user@example.invalid:443/', 'http://127.0.0.1:4777/pair', 'status: running')) {
    Assert ((Get-SableStatus $bad 0) -ceq 'Unknown')
}
$exe = 'C:\test space & name\larpcode-community.exe'
foreach ($verb in @('start','stop','status')) {
    $info = New-SableCommand $exe $verb
    Assert ($info.FileName -ceq $exe)
    Assert ($info.Arguments -ceq "service $verb")
    Assert ($info.CreateNoWindow -and !$info.UseShellExecute)
    Assert ($info.RedirectStandardInput -and $info.RedirectStandardOutput -and $info.RedirectStandardError)
}
$rejected = $false
try { $null = New-SableCommand $exe 'restart' } catch { $rejected = $true }
Assert $rejected

$view = @{
    Timer = @{}; Status = @{}; Icon = @{}; Refresh = @{}; Start = @{}; Stop = @{}; Open = @{}
    Calls = @(); Notes = @(); State = 'off'; Exe = $exe
}
$engine = [Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
$fixtureFile = $PSCommandPath
$make = (Get-Command New-SableCommand).ScriptBlock
function New-SableCommand($Exe, $Action) {
    $view.Calls += $Action
    if ($Action -eq 'start') { $view.State = 'on' }
    if ($Action -eq 'stop') { $view.State = 'off' }
    $info = & $make $engine $Action
    $info.Arguments = '-NoProfile -NonInteractive -File "' + $fixtureFile + '" -Fixture -Action ' + $Action + ' -State ' + $view.State
    return $info
}
function Show-SableNote($UI, $Message) { $UI.Notes += $Message }
function Wait-Fixture {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    while ($view.Work) {
        Assert ($timer.Elapsed.TotalSeconds -lt 20)
        Start-Sleep -Milliseconds 30
        Update-SableTray $view
    }
    Assert ($view.Timer.Interval -ge 30000)
    Assert ($view.Icon.Text -notmatch 'http|4777')
}
Update-SableTray $view
Assert (!$view.Stop.Enabled -and !$view.Start.Enabled)
Start-SableCommand $view 'start'
Wait-Fixture
Assert (($view.Calls -join ',') -ceq 'status')
Assert ($view.Start.Enabled -and !$view.Stop.Enabled)
$view.Dialog = $true
Update-SableTray $view
Assert ($view.Calls.Count -eq 1)
$view.Dialog = $false
$view.Pending = 'start'
Start-SableCommand $view 'status'
Wait-Fixture
Assert (($view.Calls -join ',') -ceq 'status,status,start,status')
Assert ($view.Stop.Enabled -and !$view.Start.Enabled)
Assert ($view.Notes[0] -ceq 'Server is running.')
$view.Pending = 'stop'
Start-SableCommand $view 'status'
Wait-Fixture
Assert (($view.Calls -join ',') -ceq 'status,status,start,status,status,stop,status')
Assert ($view.Start.Enabled -and !$view.Stop.Enabled)
Assert ($view.Notes[1] -ceq 'Server stopped.')
# A stale menu item or failed preflight must never change the server.
foreach ($state in @('off','failed')) {
    $view.Calls = @()
    $view.State = $state
    $view.Pending = 'stop'
    Start-SableCommand $view 'status'
    Wait-Fixture
    Assert (($view.Calls -join ',') -ceq 'status')
    Assert (!$view.Pending -and !$view.Stop.Enabled)
    Assert ($view.Notes[-1] -match 'No action taken')
}
Assert (!$view.Start.Enabled)
Write-Host 'PASS tray commands, redirects and passive status'
