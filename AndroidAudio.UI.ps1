$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework
trap {
    [System.Windows.MessageBox]::Show($_.Exception.Message, 'Audio Forwarder') | Out-Null
    exit 1
}

. (Join-Path $PSScriptRoot 'AndroidAudio.Common.ps1')
$launcher = Join-Path $PSScriptRoot 'Start-AndroidAudio.ps1'
$powerShell = Join-Path $PSHOME 'powershell.exe'
$cliArguments = @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $launcher + '"'))

$markup = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'AndroidAudio.xaml'), [Text.Encoding]::UTF8)
$window = [System.Windows.Markup.XamlReader]::Parse($markup)
$ui = @{}
foreach ($name in 'State', 'StatusDetail', 'StartStop', 'ConnectAddress', 'PairSection', 'PairAddress', 'PairCode', 'PairButton', 'SoundSettings') {
    $ui[$name] = $window.FindName($name)
}

$script:worker = $null
$script:prepared = $false
$timer = [System.Windows.Threading.DispatcherTimer]::new()
$timer.Interval = [TimeSpan]::FromMilliseconds(100)

function Set-Status([string]$Title, [string]$Detail = '') {
    $ui.State.Text = $Title
    $ui.StatusDetail.Text = $Detail
    $ui.StatusDetail.Visibility = if ($Detail) { 'Visible' } else { 'Collapsed' }
}

function Update-Controls {
    $running = $script:worker -and $script:worker.Kind -eq 'stream'
    $idle = -not $script:worker
    $ui.StartStop.IsEnabled = $idle -or $running
    $ui.StartStop.Content = if ($running) { 'Stop listening' } elseif ($script:prepared) {
        'Start listening'
    } elseif ($idle) { 'Retry setup' } else { 'Preparing...' }
    $ui.ConnectAddress.IsEnabled = $idle
    $ui.PairButton.IsEnabled = $idle -and $script:prepared
}

function Start-Worker([string]$Kind, [string]$File, [string[]]$Arguments, [string]$InputLine = '') {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $File
    $info.Arguments = $Arguments -join ' '
    $info.WorkingDirectory = $PSScriptRoot
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = [Diagnostics.Process]::Start($info)
    try {
        $script:worker = @{
            Kind = $Kind
            Process = $process
            Started = [DateTime]::UtcNow
            Ready = $false
            Pipes = @(
                @{ Reader = $process.StandardOutput; Next = $process.StandardOutput.ReadLineAsync() },
                @{ Reader = $process.StandardError; Next = $process.StandardError.ReadLineAsync() }
            )
            Lines = [Collections.Generic.List[string]]::new()
        }
        if ($InputLine) { $process.StandardInput.WriteLine($InputLine) }
        $process.StandardInput.Close()
        $timer.Start()
        Update-Controls
    } catch {
        Stop-Worker
        throw
    }
}

function Stop-Worker {
    $timer.Stop()
    if (-not $script:worker) { return }
    $process = $script:worker.Process
    try {
        if (-not $process.HasExited) { $process.Kill() }
    } catch [InvalidOperationException] {
        # The process exited while it was being stopped.
    } finally {
        $process.Dispose()
        $script:worker = $null
        Update-Controls
    }
}

function Start-Setup {
    Set-Status 'Preparing audio tools' 'The first run may need to download scrcpy.'
    Start-Worker 'prepare' $powerShell ($cliArguments + '-Prepare')
}

function Handle-WorkerResult($Completed) {
    $exitCode = $Completed.Process.ExitCode
    $lines = $Completed.Lines -join "`n"
    Stop-Worker

    switch ($Completed.Kind) {
        'prepare' {
            $script:prepared = $exitCode -eq 0
            Update-Controls
            if ($script:prepared) {
                Set-Status 'Ready to connect' 'Pair your Android here if this is your first time.'
            } else {
                Set-Status 'Setup failed' 'Check your internet connection, then retry setup.'
            }
        }
        'pair' {
            if ($exitCode -eq 0 -and $lines -match 'Successfully paired') {
                $ui.PairSection.IsExpanded = $false
                $ui.PairAddress.Clear()
                Set-Status 'Android paired' 'Use the connection address shown on the main Wireless debugging screen.'
                $ui.ConnectAddress.Focus() | Out-Null
            } else {
                Set-Status 'Pairing failed' 'Open a fresh pairing dialog on Android and use its new address and code.'
            }
        }
        'resolve' {
            if ($exitCode -eq 0 -and $lines -match '(?m)^DEVICE=([a-zA-Z0-9._:-]+)$') {
                $serial = $Matches[1]
                Set-Status 'Starting playback' 'Keep Wireless debugging enabled on Android.'
                Start-Worker 'stream' $scrcpy (@("--serial=$serial") + $audioArguments)
            } else {
                Set-Status 'Could not connect' 'Enter the current address from the main Wireless debugging screen and check that both devices share Wi-Fi.'
            }
        }
        'stream' {
            Set-Status 'Playback ended' 'Check the Android connection, then start listening again.'
        }
    }
}

$timer.Add_Tick({
    try {
        $current = $script:worker
        if (-not $current) { return }
        foreach ($pipe in $current.Pipes) {
            for ($count = 0; $count -lt 32 -and $pipe.Next -and $pipe.Next.IsCompleted; $count++) {
                $line = $pipe.Next.GetAwaiter().GetResult()
                if ($null -eq $line) { $pipe.Next = $null; break }
                if ($current.Lines.Count -ge 64) { $current.Lines.RemoveAt(0) }
                $current.Lines.Add($line)
                if ($line -match '\[server\] INFO: Device:') { $current.Ready = $true }
                $pipe.Next = $pipe.Reader.ReadLineAsync()
            }
        }
        if ($current.Process.HasExited -and -not ($current.Pipes | Where-Object { $_.Next })) {
            Handle-WorkerResult $current
        } elseif ($current.Kind -eq 'stream' -and $current.Ready -and
                  ([DateTime]::UtcNow - $current.Started).TotalSeconds -ge 2 -and
                  $ui.State.Text -ne 'Listening') {
            Set-Status 'Listening' 'Play something on Android to hear it through this PC.'
        } elseif ($current.Kind -in 'pair', 'resolve' -and
                  ([DateTime]::UtcNow - $current.Started).TotalSeconds -ge 20) {
            Stop-Worker
            Set-Status 'Connection timed out' 'Check Wireless debugging on Android and try again.'
        }
    } catch {
        Stop-Worker
        Set-Status 'Audio Forwarder stopped' $_.Exception.Message
    }
})

$ui.StartStop.Add_Click({
    try {
        if ($script:worker) {
            Stop-Worker
            Set-Status 'Playback stopped'
        } elseif (-not $script:prepared) {
            Start-Setup
        } else {
            $address = $ui.ConnectAddress.Text.Trim()
            $arguments = $cliArguments + '-Resolve'
            if ($address) {
                Assert-AndroidAddress $address
                $arguments += @('-ConnectAddress', $address)
            }
            Set-Status 'Connecting to Android'
            Start-Worker 'resolve' $powerShell $arguments
        }
    } catch {
        Set-Status 'Could not start listening' $_.Exception.Message
    }
})

$ui.PairButton.Add_Click({
    try {
        $address = $ui.PairAddress.Text.Trim()
        Assert-AndroidAddress $address
        if ($ui.PairCode.Password -notmatch '^[0-9]{6}$') {
            Set-Status 'Enter the six-digit code' 'Use the code from the pairing dialog on your Android.'
            $ui.PairCode.Focus() | Out-Null
            return
        }
        Set-Status 'Pairing with Android'
        try {
            Start-Worker 'pair' $adb @('pair', $address) $ui.PairCode.Password
        } finally {
            $ui.PairCode.Clear()
        }
    } catch {
        Set-Status 'Could not pair' $_.Exception.Message
    }
})

$ui.SoundSettings.Add_Click({ Start-Process 'ms-settings:sound' })
$window.Add_Loaded({ Start-Setup })
$window.Add_Closed({ Stop-Worker })
$window.ShowDialog() | Out-Null
