# PowerShell 5.1+ and JDK 8. No Gradle, emulator, network or local.properties required.
# Use -Smoke for the asset/JSON probe alone, or -JdkHome and -JsonJar to override discovery.
[CmdletBinding()]
param(
    [string]$JdkHome,
    [string]$JsonJar,
    [switch]$Smoke
)
$ErrorActionPreference = 'Stop'
$checks = (Get-Item -LiteralPath $PSScriptRoot).FullName
$main = Join-Path (Split-Path -Parent $checks) 'app/src/main'
$javaRoot = Join-Path $main 'java'
$assets = Join-Path $main 'assets'
$src = Join-Path $javaRoot 'com/chongqing/cspstation'
if (-not $JdkHome) {
    foreach ($dir in @($env:JDK8, 'C:\Program Files\Java\jdk1.8.0_251', $env:JAVA_HOME)) {
        if ($dir -and (Test-Path -LiteralPath (Join-Path $dir 'bin/javac.exe'))) {
            $JdkHome = $dir
            break
        }
    }
}
if (-not $JdkHome) { throw 'Set -JdkHome to your JDK 8 folder.' }
$javac = (Get-Item -LiteralPath (Join-Path $JdkHome 'bin/javac.exe')).FullName
$java = (Get-Item -LiteralPath (Join-Path $JdkHome 'bin/java.exe')).FullName
if (-not $JsonJar) {
    $caches = @($env:GRADLE_USER_HOME, 'D:\GPT\CSPDev\cache\gradle', (Join-Path $HOME '.gradle'))
    foreach ($cache in $caches) {
        if (-not $cache) { continue }
        $dir = Join-Path $cache 'caches/modules-2/files-2.1/org.json/json/20180813'
        if (Test-Path -LiteralPath $dir) {
            $jar = Get-ChildItem -LiteralPath $dir -Filter 'json-20180813.jar' -File -Recurse | Select-Object -First 1
            if ($jar) { $JsonJar = $jar.FullName; break }
        }
    }
}
if (-not $JsonJar) { throw 'Pass -JsonJar pointing to the local org.json:json:20180813 jar.' }
$JsonJar = (Get-Item -LiteralPath $JsonJar).FullName
$expected = '518080049BA83181914419D11A25D9BC9833A2D729B6A6E7469FA52851356DA8'
if ((Get-FileHash -LiteralPath $JsonJar -Algorithm SHA256).Hash -ne $expected) {
    throw 'Unexpected JSON library. Use the binary Maven org.json:json:20180813 jar.'
}

$sources = @(
    (Join-Path $checks 'jvm/android/content/Context.java'),
    (Join-Path $checks 'jvm/RunCheck.java'),
    (Join-Path $src 'Station.java')
)
$targets = @('StationCheck')
if (-not $Smoke) {
    $sources += Join-Path $checks 'jvm/android/os/SystemClock.java'
    $sources += Join-Path $src 'DemoEngine.java'
    $targets += 'DemoEngineCheck'
    $targets += 'DriveCheck'
    $targets += 'OrdersCheck'
    $sources += Join-Path $src 'DashboardOrders.java'
    if (Test-Path -LiteralPath (Join-Path $checks 'FleetCheck.java')) {
        $targets += 'FleetCheck'
        $sources += Join-Path $src 'BoardData.java'
    }
    foreach ($target in $targets[1..($targets.Length-1)]) {
        $sources += Join-Path $checks ($target + '.java')
    }
}
foreach ($file in $sources) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing test input $file" }
}

$work = Join-Path $checks ('.jvm-' + [guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $work)
try {
    Write-Output ("Compiling with " + $javac + " and " + [IO.Path]::GetFileName($JsonJar))
    & $javac -encoding UTF-8 -source 8 -target 8 -proc:none -classpath $JsonJar -sourcepath $javaRoot -d $work @sources
    if ($LASTEXITCODE -ne 0) { throw "Compilation failed ($LASTEXITCODE)." }
    foreach ($target in $targets) {
        & $java '-Dfile.encoding=UTF-8' -ea -classpath "$work;$JsonJar" com.chongqing.cspstation.RunCheck $assets $target
        if ($LASTEXITCODE -ne 0) { throw "$target failed ($LASTEXITCODE)." }
        Write-Output "PASS $target"
    }
} finally {
    # Delete only this invocation's classes under checks.
    $created = Get-Item -LiteralPath $work -Force
    if ($created.Parent.FullName -eq $checks -and $created.FullName -eq $work -and
        $created.Name -match '^\.jvm-[a-f0-9]{32}$' -and -not ($created.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Remove-Item -LiteralPath $created.FullName -Recurse -Force
    }
}
