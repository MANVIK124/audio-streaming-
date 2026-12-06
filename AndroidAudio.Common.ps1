$androidAudioRelease = '5.0.1'
$toolsRoot = Join-Path $PSScriptRoot '.tools'
$toolDir = Join-Path $toolsRoot "scrcpy-win64-v$androidAudioRelease"
$installedMarker = Join-Path $toolDir '.download-verified'
$adb = Join-Path $toolDir 'adb.exe'
$scrcpy = Join-Path $toolDir 'scrcpy.exe'
$audioArguments = @('--no-window', '--no-control', '--require-audio', '--audio-codec=raw', '--audio-buffer=200')

function Assert-AndroidAddress([string]$Address) {
    if ($Address -notmatch '^((?:\d{1,3}\.){3}\d{1,3}):(\d{1,5})$') {
        throw 'Enter the IPv4 address and port shown on Android, for example 192.168.1.50:37001.'
    }
    $ipAddress = $null
    if (-not [Net.IPAddress]::TryParse($Matches[1], [ref]$ipAddress) -or
        [int]$Matches[2] -lt 1 -or [int]$Matches[2] -gt 65535) {
        throw 'The IPv4 address or port is invalid.'
    }
}

function Initialize-AndroidTools {
    if ((Test-Path -LiteralPath $adb -PathType Leaf) -and
        (Test-Path -LiteralPath $scrcpy -PathType Leaf) -and
        (Test-Path -LiteralPath $installedMarker -PathType Leaf)) { return }

    $archiveName = "scrcpy-win64-v$androidAudioRelease.zip"
    $expectedHash = 'b12a2c4ee8be317422451fc7dcf8ee20a71b5ea7ef9ad73ddd825a25316227a5'
    New-Item -ItemType Directory -Path $toolsRoot -Force | Out-Null
    $archive = Join-Path $toolsRoot $archiveName
    $url = "https://github.com/Genymobile/scrcpy/releases/download/v$androidAudioRelease/$archiveName"
    Write-Host "Downloading scrcpy $androidAudioRelease from Genymobile..."
    Invoke-WebRequest -Uri $url -OutFile $archive -UseBasicParsing
    $actualHash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
    if ($actualHash -ne $expectedHash) {
        throw 'The scrcpy download did not match the expected SHA-256 checksum.'
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $toolsRoot -Force
    New-Item -ItemType File -Path $installedMarker -Force | Out-Null
    Remove-Item -LiteralPath $archive
}

function Get-ConnectedAndroidDevices {
    $devices = @(& $adb devices)
    if ($LASTEXITCODE -ne 0) { throw 'ADB could not list devices.' }
    foreach ($line in $devices) {
        if ($line -match '^(\S+(?::\d+|\._adb-tls-connect\._tcp\.?))\s+device\s*$') {
            $Matches[1]
        }
    }
}

function Connect-AndroidDevice([string]$Address) {
    & $adb connect $Address | Write-Host
    $deviceState = & $adb -s $Address get-state
    if ($LASTEXITCODE -ne 0 -or $deviceState -ne 'device') {
        throw 'Check that both devices share Wi-Fi and use the current address from the main Wireless debugging screen.'
    }
}
