<#
.SYNOPSIS
    Set D: paths for this Car shell and children started after this call.
.EXAMPLE
    . .\tools\Use-CarPaths.ps1
    $env:CAR_DOWNLOAD_DIR
.NOTES
    Run from the project root or a physical subdirectory. No installation,
    profile edits, global settings, file migration or PATH changes. CAR_*
    are destinations for explicit tool arguments, not a filesystem sandbox.
    For tools with their own output, log or installer options, supply those
    paths explicitly. Stop if a tool cannot keep its writes on D:.
#>
& {
    param([string] $Entry)
    $ErrorActionPreference = 'Stop'
    $root = [IO.Path]::GetDirectoryName([IO.Path]::GetDirectoryName($Entry))
    if ($root.Length -le 3 -or [IO.Path]::GetPathRoot($root) -ine 'D:\') {
        throw 'Extract the project to a physical subdirectory of D: first.'
    }
    $expected = "$root\tools\Use-CarPaths.ps1"
    if ($Entry -ine $expected -or (Get-Location).Provider.Name -ne 'FileSystem') {
        throw "Use $expected in the Car workspace on D:."
    }

    # Walk from the drive down. Never create children through a redirected
    # parent. Limit creation to fixed paths below this project.
    function Assert-CarPhysicalDirectory {
        param([string] $Path, [switch] $Create)
        $full = [IO.Path]::GetFullPath($Path)
        if ($full -ine $Path -or ($full -ine $root -and
            -not $full.StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase))) {
            throw "Outside the Car workspace: $Path"
        }
        $part = 'D:\'
        foreach ($segment in @('') + $full.Substring(3).Split('\')) {
            if ($segment) { $part = [IO.Path]::Combine($part, $segment) }
            if ($Create -and $part.Length -gt $root.Length -and -not [IO.Directory]::Exists($part)) {
                [void][IO.Directory]::CreateDirectory($part)
            }
            $attrs = [IO.File]::GetAttributes($part)
            if (($attrs -band [IO.FileAttributes]::ReparsePoint) -or
                -not ($attrs -band [IO.FileAttributes]::Directory)) {
                throw "Expected a physical directory: $part"
            }
        }
    }

    Assert-CarPhysicalDirectory "$root\tools"
    Assert-CarPhysicalDirectory (Get-Location).ProviderPath
    if (([IO.File]::GetAttributes($Entry) -band [IO.FileAttributes]::ReparsePoint) -or
        (Get-Item -Force -LiteralPath $Entry).LinkType) {
        throw "Linked script refused: $Entry"
    }

    $cache = "$root\.cache\car-shell"
    $tools = "$root\vendor\car-local"
    $downloads = "$root\downloads"
    $paths = [ordered]@{
        CAR_PROJECT_ROOT = $root
        CAR_OUTPUT_DIR = "$root\output"
        CAR_DOWNLOAD_DIR = $downloads
        CAR_LOG_DIR = "$cache\logs"
        CAR_TOOLS_DIR = $tools
        CAR_INSTALL_DIR = $tools
        CAR_CACHE_DIR = $cache
        TEMP = "$cache\tmp"
        TMP = "$cache\tmp"
        TMPDIR = "$cache\tmp"
        PYTHONPYCACHEPREFIX = "$cache\pycache"
        PYTHONUSERBASE = "$tools\python-user"
        PIP_CACHE_DIR = "$cache\pip"
        PIP_DEST = $downloads
        PIP_WHEEL_DIR = "$downloads\wheels"
        # This edition installs the server dependencies in the project venv.
        UV_CACHE_DIR = "$cache\uv"
        npm_config_cache = "$cache\npm"
        npm_config_logs_dir = "$cache\logs\npm"
        npm_config_prefix = "$tools\npm"
        YARN_CACHE_FOLDER = "$cache\yarn"
        DOTNET_CLI_HOME = "$cache\dotnet"
        DOTNET_BUNDLE_EXTRACT_BASE_DIR = "$cache\dotnet-bundles"
        NUGET_PACKAGES = "$cache\nuget\packages"
        NUGET_HTTP_CACHE_PATH = "$cache\nuget\http"
        NUGET_PLUGINS_CACHE_PATH = "$cache\nuget\plugins"
        NUGET_SCRATCH = "$cache\nuget\scratch"
        XDG_CACHE_HOME = "$cache\xdg\cache"
        XDG_DATA_HOME = "$cache\xdg\data"
        XDG_STATE_HOME = "$cache\xdg\state"
        UPM_CACHE_ROOT = "$cache\upm"
        UPM_NPM_CACHE_PATH = "$cache\upm\npm"
        UPM_CACHE_PATH = "$cache\upm\packages"
        BEE_CACHE_DIRECTORY = "$cache\bee"
        UNITY_SHADER_CACHE_PATH = "$cache\shaders"
    }
    foreach ($dir in ($paths.Values | Sort-Object -Unique)) {
        Assert-CarPhysicalDirectory $dir -Create
    }
    [Environment]::SetEnvironmentVariable('PIP_TARGET', $null, 'Process')
    foreach ($pair in $paths.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($pair.Key, $pair.Value, 'Process')
    }
} $PSCommandPath
