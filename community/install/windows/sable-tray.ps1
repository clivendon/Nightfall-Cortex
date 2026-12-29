#requires -Version 5.1
# Optional per-session controller. The CLI owns server discovery, authentication and shutdown.
$ErrorActionPreference = 'Stop'

function Get-SableStatus([string]$Text, [int]$Code) {
    if ($Code -ne 0) { return 'Unknown' }
    $line = $Text.Trim()
    if ($line -ceq 'stopped') { return 'Not detected' }
    # Discard the actual endpoint. Reject diagnostics, multiline output and credentials.
    if ($line -cmatch '^https?://(?:[a-zA-Z0-9.-]+|\[[0-9A-Fa-f:]+\]):[0-9]{1,5}/?$') {
        $url = $null
        if ([Uri]::TryCreate($line, [UriKind]::Absolute, [ref]$url) -and $url.Port -gt 0) { return 'Running' }
    }
    return 'Unknown'
}

function New-SableCommand([string]$Exe, [ValidateSet('status','start','stop')] [string]$Action) {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $Exe
    $info.Arguments = 'service ' + $Action
    $info.WorkingDirectory = [Environment]::GetFolderPath('UserProfile')
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.RedirectStandardInput = $true
    return $info
}

function Set-SableStatus($UI, [string]$Status) {
    $UI.Status.Text = "Server: $Status"
    $UI.Icon.Text = "Nightfall Cortex - Server: $Status"
    $free = !$UI.Work -and !$UI.Dialog
    $UI.Refresh.Enabled = $free
    $UI.Start.Enabled = $free -and $Status -eq 'Not detected'
    $UI.Stop.Enabled = $free -and $Status -eq 'Running'
    $UI.Open.Enabled = !$UI.Dialog -and !$UI.Pending -and (!$UI.Work -or $UI.Work.Action -eq 'status')
}

function Show-SableNote($UI, [string]$Message) {
    $UI.Icon.ShowBalloonTip(5000, 'Nightfall Cortex', $Message, [Windows.Forms.ToolTipIcon]::Info)
}

function Start-SableCommand($UI, [ValidateSet('status','start','stop')] [string]$Action) {
    if ($UI.Work -or $UI.Dialog) { return }
    $process = $null
    try {
        $process = [Diagnostics.Process]::Start((New-SableCommand $UI.Exe $Action))
        # Drain both pipes without blocking the message loop. Never forward stdout or stderr.
        $errors = $process.StandardError.BaseStream.CopyToAsync([IO.Stream]::Null)
        $output = if ($Action -eq 'status') { $process.StandardOutput.ReadToEndAsync() }
                  else { $process.StandardOutput.BaseStream.CopyToAsync([IO.Stream]::Null) }
        $process.StandardInput.Close()
        $UI.Work = @{
            Action = $Action; Process = $process; Output = $output; Errors = $errors
            Watch = [Diagnostics.Stopwatch]::StartNew(); Warned = $false
        }
        $UI.Timer.Interval = 200
        Set-SableStatus $UI (@{ status = 'Checking'; start = 'Starting'; stop = 'Stopping' }[$Action])
    } catch {
        if ($process) { $process.Dispose() }
        $UI.Work = $null
        $UI.Timer.Interval = 60000
        $change = $UI.Pending -or $UI.Expected -or $Action -ne 'status'
        $UI.Expected = $null
        $UI.Pending = $null
        Set-SableStatus $UI 'Unknown'
        if ($change) { Show-SableNote $UI 'Could not verify the command. Refresh status before trying again.' }
    }
}

function Update-SableTray($UI) {
    if ($UI.Dialog) { return }
    $work = $UI.Work
    if (!$work) { Start-SableCommand $UI 'status'; return }
    $status = 'Unknown'
    $success = $false
    try {
        if (!$work.Process.HasExited -or !$work.Output.IsCompleted -or !$work.Errors.IsCompleted) {
            if ($work.Watch.Elapsed.TotalSeconds -lt 30) { return }
            if ($work.Action -ne 'status') {
                if (!$work.Warned) {
                    $work.Warned = $true
                    Show-SableNote $UI 'The server command is still pending. Wait before trying again.'
                }
                return
            }
            # Only the disposable status probe can be terminated. Never kill a server or a user's terminal.
            if (!$work.Process.HasExited) { $work.Process.Kill() }
        } elseif (!$work.Output.IsFaulted -and !$work.Errors.IsFaulted) {
            $success = $work.Process.ExitCode -eq 0
            if ($work.Action -eq 'status') {
                $status = Get-SableStatus $work.Output.Result $work.Process.ExitCode
            }
        }
    } catch { $success = $false }
    $work.Process.Dispose()
    $UI.Work = $null
    if ($work.Action -ne 'status') {
        $UI.Expected = if ($success -and $work.Action -eq 'start') { 'Running' }
                       elseif ($success) { 'Not detected' } else { 'Failed' }
        Start-SableCommand $UI 'status'
        return
    }
    # A terminal or paired device may have changed the server while the menu was open.
    $pending = $UI.Pending
    $UI.Pending = $null
    if (($pending -eq 'start' -and $status -eq 'Not detected') -or
        ($pending -eq 'stop' -and $status -eq 'Running')) {
        Start-SableCommand $UI $pending
        return
    }
    $UI.Timer.Interval = 60000
    Set-SableStatus $UI $status
    if ($pending) { Show-SableNote $UI 'Server status changed or is unavailable. No action taken.' }
    if ($UI.Expected) {
        if ($UI.Expected -ne $status) { Show-SableNote $UI 'Could not confirm the change. Refresh status and check Nightfall Cortex.' }
        elseif ($status -eq 'Running') { Show-SableNote $UI 'Server is running.' }
        else { Show-SableNote $UI 'Server stopped.' }
        $UI.Expected = $null
    }
}

function Confirm-SableChange($UI, [ValidateSet('start','stop')] [string]$Action) {
    if ($UI.Work -or $UI.Dialog) { return }
    $question = if ($Action -eq 'stop') {
        'Stop the server? This disconnects open chats and paired phones and can interrupt work. Save first. Pairing stays enabled for the next start.'
    } else {
        'Start the server? If remote access is enabled, this can reconnect the internet tunnel and paired devices.'
    }
    $UI.Dialog = $true
    try {
        $answer = [Windows.Forms.MessageBox]::Show($question, 'Nightfall Cortex', 'YesNo', 'Warning', 'Button2')
    } finally { $UI.Dialog = $false }
    if ($answer -eq 'Yes') {
        $UI.Pending = $Action
        Start-SableCommand $UI 'status'
    }
}

function Open-SableWindow($UI) {
    if (!$UI.Open.Enabled) { return }
    try {
        Start-Process -FilePath $UI.Exe -WindowStyle Normal -WorkingDirectory ([Environment]::GetFolderPath('UserProfile'))
        if (!$UI.Work) { $UI.Timer.Interval = 4000 }
    } catch { Show-SableNote $UI 'Could not open Nightfall Cortex. Check the installed files.' }
}

function Show-SableTray {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $gate = [Threading.Mutex]::new($false, "Local\SableRelay.Tray.$sid")
    $held = $false
    $ui = @{}
    try {
        try { $held = $gate.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held = $true }
        if (!$held) {
            [void][Windows.Forms.MessageBox]::Show('Nightfall Cortex Tray is already running. Look beside the clock or in hidden icons.', 'Nightfall Cortex')
            return
        }
        [Windows.Forms.Application]::EnableVisualStyles()
        $ui.Exe = Join-Path $PSScriptRoot 'larpcode-community.exe'
        if (![IO.File]::Exists($ui.Exe)) { throw 'Missing app.' }
        $ui.Image = [Drawing.Icon]::new((Join-Path $PSScriptRoot 'sable-relay.ico'), 32, 32)
        $ui.Icon = [Windows.Forms.NotifyIcon]::new()
        $ui.Icon.Icon = $ui.Image
        $ui.Menu = [Windows.Forms.ContextMenuStrip]::new()
        $ui.Status = $ui.Menu.Items.Add('Server: Checking')
        $ui.Status.Enabled = $false
        $ui.Refresh = $ui.Menu.Items.Add('Refresh status')
        [void]$ui.Menu.Items.Add([Windows.Forms.ToolStripSeparator]::new())
        $ui.Open = $ui.Menu.Items.Add('Open Nightfall Cortex')
        $ui.Start = $ui.Menu.Items.Add('Start server...')
        $ui.Stop = $ui.Menu.Items.Add('Stop server...')
        [void]$ui.Menu.Items.Add([Windows.Forms.ToolStripSeparator]::new())
        $ui.Quit = $ui.Menu.Items.Add('Quit tray (leave server as is)')
        $ui.Icon.ContextMenuStrip = $ui.Menu
        $ui.Timer = [Windows.Forms.Timer]::new()
        $ui.Timer.Add_Tick({ Update-SableTray $ui })
        $ui.Refresh.Add_Click({ Start-SableCommand $ui 'status' })
        $ui.Open.Add_Click({ Open-SableWindow $ui })
        $ui.Icon.Add_DoubleClick({ Open-SableWindow $ui })
        $ui.Start.Add_Click({ Confirm-SableChange $ui 'start' })
        $ui.Stop.Add_Click({ Confirm-SableChange $ui 'stop' })
        $ui.Quit.Add_Click({ [Windows.Forms.Application]::ExitThread() })
        Start-SableCommand $ui 'status'
        $ui.Icon.Visible = $true
        $ui.Timer.Start()
        [Windows.Forms.Application]::Run()
    } catch {
        [void][Windows.Forms.MessageBox]::Show('Nightfall Cortex Tray could not start. Check the installed files or open Nightfall Cortex from Start.', 'Nightfall Cortex')
    } finally {
        if ($ui.Timer) { $ui.Timer.Stop(); $ui.Timer.Dispose() }
        if ($ui.Icon) { $ui.Icon.Visible = $false; $ui.Icon.Dispose() }
        if ($ui.Menu) { $ui.Menu.Dispose() }
        if ($ui.Image) { $ui.Image.Dispose() }
        if ($ui.Work) { $ui.Work.Process.Dispose() }
        if ($held) { $gate.ReleaseMutex() }
        $gate.Dispose()
    }
}

if ($MyInvocation.InvocationName -ne '.') { Show-SableTray }
