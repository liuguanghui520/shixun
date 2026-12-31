# Starts ONLY a private 127.0.0.1 service on a random free port. No adb or device.
[CmdletBinding()]
param([string]$Python,[string]$JdkHome,[string]$JsonJar)
$ErrorActionPreference='Stop'
if (-not $Python) {
    if (Test-Path -LiteralPath 'D:\GPT\CSPDev\py313\Scripts\python.exe') {
        $Python = 'D:\GPT\CSPDev\py313\Scripts\python.exe'
    } else { $Python = 'python' }
}
$driver = Join-Path $PSScriptRoot 'jvm/loopback_check.py'
$extra = @()
if ($JdkHome) { $extra += @('--jdk', $JdkHome) }
if ($JsonJar) { $extra += @('--jar', $JsonJar) }
& $Python -B -X utf8 $driver @extra
if ($LASTEXITCODE -ne 0) { throw "Loopback HTTP check failed ($LASTEXITCODE)." }
