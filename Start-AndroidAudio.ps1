[CmdletBinding()]
param(
    [switch]$Pair,

    [string]$ConnectAddress,

    [switch]$Prepare,

    [switch]$Resolve
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
. (Join-Path $PSScriptRoot 'AndroidAudio.Common.ps1')

if ($ConnectAddress) { Assert-AndroidAddress $ConnectAddress }
Initialize-AndroidTools
if ($Prepare) { exit 0 }

$serial = $null
if (-not $Pair -and -not $ConnectAddress) {
    $wireless = @(Get-ConnectedAndroidDevices)
    if ($wireless.Count -eq 1) {
        $serial = $wireless[0]
    } elseif ($Resolve) {
        throw 'Enter the address from the main Wireless debugging screen to choose a device.'
    } elseif ($wireless.Count -eq 0) {
        $Pair = (Read-Host 'Pair this Android with the PC for the first time? [y/N]') -match '^y(?:es)?$'
    }
}

if ($Pair) {
    Write-Host 'On Android, open Developer options > Wireless debugging > Pair device with pairing code.'
    $pairAddress = (Read-Host 'IP address and port from the pairing dialog').Trim()
    Assert-AndroidAddress $pairAddress
    & $adb pair $pairAddress
    if ($LASTEXITCODE -ne 0) { throw 'Pairing failed. Open a fresh pairing dialog and try again.' }
}

if (-not $serial) {
    if (-not $ConnectAddress) {
        Write-Host 'On Android, return to the main Wireless debugging screen.'
        $ConnectAddress = (Read-Host 'IP address and port from the main screen').Trim()
        Assert-AndroidAddress $ConnectAddress
    }
    Connect-AndroidDevice $ConnectAddress
    $serial = $ConnectAddress
}

if ($Resolve) {
    Write-Output "DEVICE=$serial"
    exit 0
}
Write-Host 'Forwarding Android audio to the default Windows output. Press Ctrl+C to stop.'
& $scrcpy "--serial=$serial" @audioArguments
exit $LASTEXITCODE
