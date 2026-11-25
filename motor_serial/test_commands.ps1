param([string]$Port = 'COM6')
$ErrorActionPreference = 'Stop'
$serial = [System.IO.Ports.SerialPort]::new($Port,115200)

function Read-For([int]$Milliseconds = 350) {
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    $log = [System.Text.StringBuilder]::new()
    while ($timer.ElapsedMilliseconds -lt $Milliseconds) {
        [void]$log.Append($serial.ReadExisting())
        Start-Sleep -Milliseconds 10
    }
    $log.ToString()
}

function Exchange([string]$Command) {
    $serial.Write($Command)
    $reply = Read-For
    if ($reply -match 'MOTOR START|assert failed|rst:0x|Rebooting') {
        throw "Unexpected run or reset during a zero-duty/invalid-command test: $reply"
    }
    $reply
}

try {
    $serial.Open()
    Start-Sleep -Seconds 2
    $startup = $serial.ReadExisting()
    if ($startup -match 'ERROR|assert failed') { throw "Firmware startup error: $startup" }
    if ((Exchange 's') -notmatch 'MOTOR STOP STBY=0') { throw 'No stop acknowledgement.' }

    foreach ($command in @('m 0 100 50','m 0 10000 40000')) {
        $reply = Exchange "$command`n"
        if ($reply -notmatch 'ACK MANUAL duty=0' -or $reply -notmatch 'MOTOR STOP STBY=0' -or
            $reply -match 'ERROR') { throw "Valid zero-duty boundary command failed: $reply" }
    }
    foreach ($command in @('m 101 1000 20000','m -1 1000 20000','m 0 99 20000',
                            'm 0 10001 20000','m 0 1000 49','m 0 1000 40001',
                            'm 0 1000','m 0 1000 20000 x','m 99999999999999999999 1000 20000',
                            'm 0x0 1000 20000',('m ' + ('9' * 80)))) {
        $reply = Exchange "$command`n"
        if ($reply -notmatch 'ERROR COMMAND' -or $reply -match 'ACK MANUAL') {
            throw "Invalid command was not rejected: $command -> $reply"
        }
    }
    $reply = Exchange 'm 100 1000'
    if ($reply -match 'ACK MANUAL') { throw 'Partial command accepted before newline.' }
    if ((Exchange 's') -notmatch 'MOTOR STOP STBY=0') { throw 'Stop did not clear partial input.' }
    $reply = Exchange "`nm 0 1000 20000`n"
    if ($reply -notmatch 'ACK MANUAL duty=0' -or $reply -match 'ERROR') { throw "Parser did not recover: $reply" }
    $reply = Exchange "m 0s fcr`n"
    if ($reply -notmatch 'MOTOR STOP STBY=0') { throw 'Embedded stop was not acknowledged.' }
    $reply = Exchange "m 0 1000 20000`n"
    if ($reply -notmatch 'ACK MANUAL duty=0') { throw 'Parser did not recover after embedded stop.' }
    Write-Output 'PASS: zero-duty bounds, invalid ranges, signed/overflowing values, extra/missing fields, long-line recovery, partial-frame stop.'
    Write-Output 'No motor-start command was accepted during these checks.'
} finally {
    if ($serial.IsOpen) {
        try { $serial.Write("s`n") } finally { $serial.Close() }
    }
    $serial.Dispose()
}
