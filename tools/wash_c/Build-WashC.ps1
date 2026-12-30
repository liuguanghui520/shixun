# Default is a read-only source preflight. No implicit compilation, publication or selection.
[CmdletBinding()]
param(
    [ValidateSet('Check','Build','Verify','Stage','Select','Inspect')]
    [string]$Action = 'Check',
    [ValidatePattern('^[0-9a-f]{16}$')]
    [string]$Version
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -LiteralPath (Split-Path -LiteralPath $PSScriptRoot)
$tempPath = Join-Path $root '.cache\washC\delivery\tmp'
if ([IO.Path]::GetPathRoot($root) -ine 'D:\') { throw 'Use a D: project folder' }
if (!(Test-Path -LiteralPath $tempPath)) { [void][IO.Directory]::CreateDirectory($tempPath) }
$python = Join-Path $root '.venv\Scripts\python.exe'
$arguments = @('-I','-B','-u',(Join-Path $PSScriptRoot 'delivery.py'),$Action)
if ($Version) { $arguments += @('--version',$Version) }
$previous = @($env:TEMP,$env:TMP,$env:TMPDIR)
try {
    $env:TEMP = $env:TMP = $env:TMPDIR = $tempPath
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw "Wash C $Action failed ($LASTEXITCODE)" }
} finally {
    $env:TEMP, $env:TMP, $env:TMPDIR = $previous
}
