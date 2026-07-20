param(
    [string]$Python = "",
    [string]$OutputDir = "dist_nuitka_py313",
    [int]$Jobs = [Math]::Min([Environment]::ProcessorCount, 12),
    [switch]$ShowScons,
    [switch]$UseClang,
    [switch]$LowMemory,
    [switch]$Force,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RequirementsBasename = "requirements-windows.txt"
$ReleaseMetadataRelativePath = "installer/windows/release-metadata.json"

function Assert-NoBundledConfig {
    param([string]$Root)

    $BundledConfig = Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction Stop |
        Where-Object { $_.Name -in @("config.ini", "config_default.ini") } |
        Select-Object -First 1
    if ($BundledConfig) {
        throw "Standalone build contains a user or developer configuration file: $($BundledConfig.FullName)"
    }
}

function Add-PythonCandidate {
    param(
        [System.Collections.Generic.List[object]]$Candidates,
        [string]$Path,
        [string]$Source
    )

    if ([string]::IsNullOrWhiteSpace($Path)) {
        return
    }

    $Candidates.Add([pscustomobject]@{
        Path = [Environment]::ExpandEnvironmentVariables($Path)
        Source = $Source
    }) | Out-Null
}

function Resolve-PythonCandidatePath {
    param([string]$Candidate)

    if ([string]::IsNullOrWhiteSpace($Candidate)) {
        return $null
    }

    $Expanded = [Environment]::ExpandEnvironmentVariables($Candidate)
    try {
        $Resolved = Resolve-Path -LiteralPath $Expanded -ErrorAction Stop
        if (Test-Path -LiteralPath $Resolved.Path -PathType Leaf) {
            return $Resolved.Path
        }
    }
    catch {
        # Fall back to PATH lookup below.
    }

    $Command = Get-Command $Expanded -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Command -and $Command.CommandType -eq "Application") {
        return $Command.Source
    }

    return $null
}

function Test-BuildPython {
    param(
        [string]$PythonPath,
        [string]$ProjectRoot
    )

    $CheckCode = @"
import ctypes
import json
import sys
from pathlib import Path

project_root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(project_root))

try:
    import nuitka
    import qfluentwidgets
    import superqt
    from PyQt6 import QtCore
    from modules.ui.dependencies import validate_ui_dependencies
    validate_ui_dependencies()
except Exception as exc:
    raise SystemExit(f"{type(exc).__name__}: {exc}")

print(json.dumps({
    "executable": sys.executable,
    "prefix": sys.prefix,
    "base_prefix": sys.base_prefix,
    "real_prefix": getattr(sys, "real_prefix", None),
    "version": sys.version.split()[0],
    "qt": QtCore.QT_VERSION_STR,
}, ensure_ascii=False))
"@

    $CheckScript = Join-Path ([System.IO.Path]::GetTempPath()) "frheed-python-check-$PID.py"
    Set-Content -Path $CheckScript -Value $CheckCode -Encoding UTF8
    $PreviousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $Output = & $PythonPath $CheckScript $ProjectRoot 2>&1
        $ExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $PreviousErrorActionPreference
        Remove-Item -Path $CheckScript -Force -ErrorAction SilentlyContinue
    }
    if ($ExitCode -ne 0) {
        return [pscustomobject]@{
            Ok = $false
            Info = $null
            Error = (($Output | Out-String).Trim())
        }
    }

    try {
        $Info = $Output | Select-Object -Last 1 | ConvertFrom-Json
        return [pscustomobject]@{
            Ok = $true
            Info = $Info
            Error = ""
        }
    }
    catch {
        return [pscustomobject]@{
            Ok = $false
            Info = $null
            Error = "Python check returned invalid JSON: $($Output | Out-String)"
        }
    }
}

function Test-PlatformRequirements {
    param(
        [string]$PythonPath,
        [string]$RequirementsPath
    )

    $CheckCode = @"
from __future__ import annotations

import importlib.metadata as metadata
import re
import sys
from pathlib import Path

requirements_path = Path(sys.argv[1])
problems = []
for line_number, raw_line in enumerate(requirements_path.read_text(encoding="utf-8").splitlines(), 1):
    line = raw_line.strip()
    if not line or line.startswith("#") or line.startswith("-"):
        continue
    match = re.match(r"^([A-Za-z0-9_.-]+)==([^;#\s]+)", line)
    if not match:
        continue
    package_name, expected_version = match.groups()
    try:
        actual_version = metadata.version(package_name)
    except metadata.PackageNotFoundError:
        problems.append(f"line {line_number}: {package_name}=={expected_version} is not installed")
    else:
        if actual_version != expected_version:
            problems.append(
                f"line {line_number}: {package_name} expected {expected_version}, found {actual_version}"
            )

if problems:
    print("\n".join(problems))
    raise SystemExit(1)
"@

    $CheckScript = Join-Path ([System.IO.Path]::GetTempPath()) "frheed-requirements-check-$PID.py"
    Set-Content -Path $CheckScript -Value $CheckCode -Encoding UTF8
    $PreviousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $Output = & $PythonPath $CheckScript $RequirementsPath 2>&1
        $ExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $PreviousErrorActionPreference
        Remove-Item -Path $CheckScript -Force -ErrorAction SilentlyContinue
    }

    if ($ExitCode -ne 0) {
        throw "Python environment does not match $RequirementsBasename. Run: $PythonPath -m pip install -r $RequirementsBasename`n$(($Output | Out-String).Trim())"
    }
}

function Get-PyLauncherPython {
    param([string]$VersionArg)

    $PyLauncher = Get-Command py -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $PyLauncher) {
        return $null
    }

    $Output = & $PyLauncher.Source $VersionArg -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0) {
        return ($Output | Select-Object -First 1)
    }

    return $null
}

function Get-CondaEnvPythonCandidates {
    $Conda = Get-Command conda -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $Conda) {
        return @()
    }

    try {
        $EnvJson = & $Conda.Source env list --json 2>$null | ConvertFrom-Json
        $EnvPaths = @($EnvJson.envs)
    }
    catch {
        return @()
    }

    $Candidates = foreach ($EnvPath in $EnvPaths) {
        $PythonExe = Join-Path $EnvPath "python.exe"
        if (Test-Path -LiteralPath $PythonExe) {
            [pscustomobject]@{
                Path = $PythonExe
                Name = Split-Path $EnvPath -Leaf
            }
        }
    }

    return @($Candidates | Sort-Object @{ Expression = { if ($_.Name -match '^(FRHEED|FHREED)') { 0 } else { 1 } } }, Name)
}

function Select-BuildPython {
    param(
        [string]$RequestedPython,
        [bool]$RequestedExplicitly,
        [string]$ProjectRoot
    )

    $Candidates = [System.Collections.Generic.List[object]]::new()

    if ($RequestedExplicitly) {
        Add-PythonCandidate $Candidates $RequestedPython "-Python"
    }
    else {
        Add-PythonCandidate $Candidates $env:FRHEED_PYTHON "FRHEED_PYTHON"
        if ($env:VIRTUAL_ENV) {
            Add-PythonCandidate $Candidates (Join-Path $env:VIRTUAL_ENV "Scripts/python.exe") "active VIRTUAL_ENV"
        }
        if ($env:CONDA_PREFIX) {
            Add-PythonCandidate $Candidates (Join-Path $env:CONDA_PREFIX "python.exe") "active CONDA_PREFIX"
        }

        foreach ($LocalEnv in @(".venv", "venv", "env")) {
            Add-PythonCandidate $Candidates (Join-Path $ProjectRoot "$LocalEnv/Scripts/python.exe") "project $LocalEnv"
        }

        foreach ($CondaCandidate in Get-CondaEnvPythonCandidates) {
            Add-PythonCandidate $Candidates $CondaCandidate.Path "conda env $($CondaCandidate.Name)"
        }

        foreach ($CommandName in @("python.exe", "python")) {
            $Command = Get-Command $CommandName -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($Command -and $Command.CommandType -eq "Application") {
                Add-PythonCandidate $Candidates $Command.Source "PATH $CommandName"
            }
        }

        foreach ($VersionArg in @("-3.13", "-3.12", "-3.11", "-3")) {
            Add-PythonCandidate $Candidates (Get-PyLauncherPython $VersionArg) "py launcher $VersionArg"
        }
    }

    $Tried = [System.Collections.Generic.List[object]]::new()
    $Seen = @{}
    foreach ($Candidate in $Candidates) {
        $CandidatePath = Resolve-PythonCandidatePath $Candidate.Path
        if (-not $CandidatePath) {
            $Tried.Add([pscustomobject]@{
                Path = $Candidate.Path
                Source = $Candidate.Source
                Error = "not found"
            }) | Out-Null
            continue
        }

        $Key = $CandidatePath.ToLowerInvariant()
        if ($Seen.ContainsKey($Key)) {
            continue
        }
        $Seen[$Key] = $true

        $Check = Test-BuildPython -PythonPath $CandidatePath -ProjectRoot $ProjectRoot
        if ($Check.Ok) {
            return [pscustomobject]@{
                Path = $CandidatePath
                Source = $Candidate.Source
                Info = $Check.Info
                Tried = $Tried
            }
        }

        $Tried.Add([pscustomobject]@{
            Path = $CandidatePath
            Source = $Candidate.Source
            Error = $Check.Error
        }) | Out-Null
    }

    $Message = "No suitable Python environment found. Need a Python that can import Nuitka, ctypes, and PyQt6.QtCore. Install Windows dependencies with: python -m pip install -r requirements-windows.txt."
    if ($Tried.Count -gt 0) {
        $Message += "`nTried candidates:"
        foreach ($Attempt in $Tried) {
            $Message += "`n- [$($Attempt.Source)] $($Attempt.Path): $($Attempt.Error)"
        }
    }
    $Message += "`nPass -Python <path-to-python.exe> or set FRHEED_PYTHON to override auto-detection."
    throw $Message
}

function Find-RccExe {
    param([string[]]$PythonRoots)

    $Candidates = [System.Collections.Generic.List[string]]::new()
    foreach ($Root in $PythonRoots) {
        foreach ($RelativePath in @(
            "Library/bin/rcc.exe",
            "Library/lib/qt6/rcc.exe",
            "Lib/site-packages/qt6_applications/Qt/bin/rcc.exe"
        )) {
            $Candidates.Add((Join-Path $Root $RelativePath)) | Out-Null
        }
    }

    $Command = Get-Command rcc.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Command -and $Command.CommandType -eq "Application") {
        $Candidates.Add($Command.Source) | Out-Null
    }

    foreach ($Candidate in $Candidates | Select-Object -Unique) {
        if (-not (Test-Path -LiteralPath $Candidate -PathType Leaf)) {
            continue
        }

        $CandidateDir = Split-Path $Candidate -Parent
        $PathParts = [System.Collections.Generic.List[string]]::new()
        $PathParts.Add($CandidateDir) | Out-Null
        foreach ($PythonRoot in $PythonRoots) {
            if ($Candidate.StartsWith($PythonRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
                foreach ($RelativePath in @("Library/bin", "Lib/site-packages/qt6_applications/Qt/bin")) {
                    $DllDir = Join-Path $PythonRoot $RelativePath
                    if (Test-Path -LiteralPath $DllDir) {
                        $PathParts.Add($DllDir) | Out-Null
                    }
                }
            }
        }

        $PreviousPath = $env:PATH
        $env:PATH = "$(($PathParts | Select-Object -Unique) -join ';');$PreviousPath"
        $PreviousErrorActionPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            & $Candidate --version *> $null
            if ($LASTEXITCODE -eq 0) {
                return $Candidate
            }
        }
        finally {
            $ErrorActionPreference = $PreviousErrorActionPreference
            $env:PATH = $PreviousPath
        }
    }

    return $null
}

function Ensure-QtResources {
    param(
        [string]$ProjectRoot,
        [string[]]$PythonRoots
    )

    $QrcPath = Join-Path $ProjectRoot "resources/resources.qrc"
    $RccPath = Join-Path $ProjectRoot "resources/resources.rcc"
    if (-not (Test-Path -LiteralPath $QrcPath)) {
        return
    }

    if ((Test-Path -LiteralPath $RccPath) -and
        ((Get-Item -LiteralPath $RccPath).LastWriteTime -ge (Get-Item -LiteralPath $QrcPath).LastWriteTime)) {
        return
    }

    $RccExe = Find-RccExe -PythonRoots $PythonRoots
    if (-not $RccExe) {
        Write-Warning "resources/resources.rcc is missing or older than resources.qrc, but no working rcc.exe was found. Importing resources_rc may fail to register icons."
        return
    }

    Write-Host "Generating Qt resources: $RccPath"
    $RccRoot = Split-Path $RccExe -Parent
    $RccPathParts = [System.Collections.Generic.List[string]]::new()
    $RccPathParts.Add($RccRoot) | Out-Null
    foreach ($PythonRoot in $PythonRoots) {
        if ($RccExe.StartsWith($PythonRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            foreach ($RelativePath in @("Library/bin", "Lib/site-packages/qt6_applications/Qt/bin")) {
                $DllDir = Join-Path $PythonRoot $RelativePath
                if (Test-Path -LiteralPath $DllDir) {
                    $RccPathParts.Add($DllDir) | Out-Null
                }
            }
        }
    }

    $PreviousPath = $env:PATH
    $env:PATH = "$(($RccPathParts | Select-Object -Unique) -join ';');$PreviousPath"
    try {
        & $RccExe -binary $QrcPath -o $RccPath
        if ($LASTEXITCODE -ne 0) {
            throw "rcc.exe failed while generating $RccPath"
        }
    }
    finally {
        $env:PATH = $PreviousPath
    }
}

if ($Jobs -lt 1) {
    throw "Jobs must be >= 1."
}

$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $ProjectRoot
$RequirementsPath = Join-Path $ProjectRoot $RequirementsBasename
if (-not (Test-Path -LiteralPath $RequirementsPath)) {
    throw "Missing $RequirementsBasename. Restore the Windows requirements file first."
}

$PythonSelection = Select-BuildPython `
    -RequestedPython $Python `
    -RequestedExplicitly ($PSBoundParameters.ContainsKey("Python") -and -not [string]::IsNullOrWhiteSpace($Python)) `
    -ProjectRoot $ProjectRoot.Path
$PythonPath = $PythonSelection.Path
$PythonInfo = $PythonSelection.Info
Test-PlatformRequirements -PythonPath $PythonPath -RequirementsPath $RequirementsPath

$ReleaseMetadataPath = Join-Path $ProjectRoot $ReleaseMetadataRelativePath
if (-not (Test-Path -LiteralPath $ReleaseMetadataPath -PathType Leaf)) {
    throw "Missing Windows release metadata: $ReleaseMetadataRelativePath"
}
$ReleaseMetadata = Get-Content -LiteralPath $ReleaseMetadataPath -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($Field in @(
    "product_name",
    "publisher",
    "description",
    "homepage_url",
    "support_url",
    "updates_url",
    "app_id",
    "app_user_model_id",
    "copyright"
)) {
    if ([string]::IsNullOrWhiteSpace($ReleaseMetadata.$Field)) {
        throw "Windows release metadata field '$Field' is missing or empty."
    }
}

$VersionOutput = & $PythonPath -c "from modules.version import __version__; print(__version__)" 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Unable to read the FRHEED version from modules.version:`n$(($VersionOutput | Out-String).Trim())"
}
$AppVersion = (($VersionOutput | Select-Object -Last 1).ToString()).Trim()
if ($AppVersion -notmatch '^\d{4}\.\d{2}\.\d{2}\.\d{4}$') {
    throw "Application version '$AppVersion' must use YYYY.MM.DD.NNNN format."
}
$VersionParts = @($AppVersion.Split('.') | ForEach-Object { [int]$_ })
if ($VersionParts.Count -ne 4 -or ($VersionParts | Where-Object { $_ -lt 0 -or $_ -gt 65535 })) {
    throw "Application version '$AppVersion' cannot be encoded as a Windows four-part version."
}
$WindowsNumericVersion = ($VersionParts -join '.')

$EnvRoot = $PythonInfo.prefix
$PythonRoots = [System.Collections.Generic.List[string]]::new()
foreach ($Root in @($PythonInfo.prefix, $PythonInfo.base_prefix, $PythonInfo.real_prefix)) {
    if (-not [string]::IsNullOrWhiteSpace($Root) -and (Test-Path -LiteralPath $Root)) {
        $PythonRoots.Add((Resolve-Path -LiteralPath $Root).Path) | Out-Null
    }
}

$PyVenvConfig = Join-Path $EnvRoot "pyvenv.cfg"
if (Test-Path $PyVenvConfig) {
    $HomeLine = Get-Content $PyVenvConfig |
        Where-Object { $_ -match '^\s*home\s*=' } |
        Select-Object -First 1
    if ($HomeLine) {
        $VenvHome = ($HomeLine -replace '^\s*home\s*=\s*', '').Trim()
        if (Test-Path -LiteralPath $VenvHome) {
            $PythonRoots.Add((Resolve-Path -LiteralPath $VenvHome).Path) | Out-Null
        }
    }
}
$PythonRoots = @($PythonRoots | Select-Object -Unique)
Ensure-QtResources -ProjectRoot $ProjectRoot.Path -PythonRoots $PythonRoots

$IconPath = Join-Path $ProjectRoot "icons/updated FRHEED icon.ico"
if (-not (Test-Path -LiteralPath $IconPath -PathType Leaf)) {
    throw "Missing Windows application icon: $IconPath"
}

if ([System.IO.Path]::IsPathRooted($OutputDir)) {
    $OutputRoot = [System.IO.Path]::GetFullPath($OutputDir)
}
else {
    $OutputRoot = [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot $OutputDir))
}
$ReportPath = Join-Path $OutputRoot "FRHEED-nuitka-report.xml"
$LockPath = Join-Path $OutputRoot "package_nuitka.lock"

if (-not (Test-Path -LiteralPath $OutputRoot)) {
    New-Item -ItemType Directory -Path $OutputRoot | Out-Null
}

if (-not $DryRun) {
    $ExistingBuilds = Get-CimInstance Win32_Process |
        Where-Object {
            $_.ProcessId -ne $PID -and
            $_.Name -in @("python.exe", "pythonw.exe", "zig.exe") -and
            $_.CommandLine -and
            $_.CommandLine.Contains("nuitka") -and
            $_.CommandLine.Contains("FRHEED.py") -and
            $_.CommandLine.Contains($ProjectRoot.Path)
        }

    if ($ExistingBuilds -and -not $Force) {
        $Pids = ($ExistingBuilds | Select-Object -ExpandProperty ProcessId) -join ", "
        throw "Another FRHEED Nuitka build appears to be running (PID: $Pids). Stop it first, or rerun with -Force if you are sure it is stale."
    }

    if (Test-Path $LockPath) {
        $LockPid = (Get-Content -Path $LockPath -ErrorAction SilentlyContinue | Select-Object -First 1)
        $LockProcess = $null
        if ($LockPid -match '^\d+$') {
            $LockProcess = Get-Process -Id ([int]$LockPid) -ErrorAction SilentlyContinue
        }

        if ($LockProcess -and -not $Force) {
            throw "Packaging lock exists for PID $LockPid. Stop that process first, or rerun with -Force if the lock is stale."
        }

        Remove-Item -Path $LockPath -Force -ErrorAction SilentlyContinue
    }
}

$Args = @(
    "-m", "nuitka",
    "--standalone",
    "--assume-yes-for-downloads",
    "--enable-plugin=pyqt6",
    "--enable-plugin=multiprocessing",
    "--windows-console-mode=attach",
    "--lto=no",
    "--jobs=$Jobs",
    "--output-dir=$OutputRoot",
    "--remove-output",
    "--report=$ReportPath",
    "--company-name=$($ReleaseMetadata.publisher)",
    "--product-name=$($ReleaseMetadata.product_name)",
    "--file-version=$WindowsNumericVersion",
    "--product-version=$WindowsNumericVersion",
    "--file-description=$($ReleaseMetadata.description)",
    "--copyright=$($ReleaseMetadata.copyright)",
    "--include-package=modules",
    "--include-package=qfluentwidgets",
    "--include-package=qframelesswindow",
    "--include-package=superqt",
    "--include-package=qtpy",
    "--include-module=modules.ui.system_notifications",
    "--include-module=modules.ui.native_notifications",
    "--include-module=winrt.system",
    "--include-module=winrt.windows.data.xml.dom",
    "--include-module=winrt.windows.ui.notifications",
    "--include-distribution-metadata=PyQt6-Fluent-Widgets",
    "--include-distribution-metadata=PyQt6-Frameless-Window",
    "--include-distribution-metadata=superqt",
    "--include-distribution-metadata=QtPy",
    "--include-package=MvImport",
    "--include-package=pypylon",
    "--include-package=freetype",
    "--include-module=ctypes",
    "--include-module=xml.parsers.expat",
    "--include-module=pyexpat",
    "--include-module=vispy.app.backends._pyqt6",
    "--include-package-data=vispy",
    "--include-package-data=qfluentwidgets",
    "--nofollow-import-to=*.tests",
    "--nofollow-import-to=*.test",
    "--nofollow-import-to=*.examples",
    "--nofollow-import-to=matplotlib.backends.backend_gtk*",
    "--nofollow-import-to=matplotlib.backends.backend_macosx",
    "--nofollow-import-to=matplotlib.backends.backend_tk*",
    "--noinclude-pytest-mode=nofollow",
    "--noinclude-unittest-mode=nofollow",
    "--noinclude-IPython-mode=nofollow",
    "--noinclude-dask-mode=nofollow",
    "--noinclude-numba-mode=nofollow",
    "--noinclude-setuptools-mode=nofollow",
    "--noinclude-data-files=*/tests/*",
    "--noinclude-data-files=*/test/*",
    "--noinclude-data-files=*/examples/*",
    "--include-data-dir=icons=icons",
    "--include-data-dir=resources=resources",
    "--include-data-file=rheed_spots.png=rheed_spots.png"
)

& $PythonPath -c "import importlib.util; raise SystemExit(0 if importlib.util.find_spec('hik_camera') else 1)" 2>$null
if ($LASTEXITCODE -eq 0) {
    $Args += "--include-package=hik_camera"
    $Args += "--include-package-data=hik_camera"
    $Args += "--include-package=boxx"
    $Args += "--include-package=process_raw"
    $Args += "--include-package=pidng"
    $Args += "--include-package=rawpy"
    $Args += "--include-package=colour_demosaicing"
}

$ResourcesModulePath = Join-Path $ProjectRoot "resources_rc.py"
if (Test-Path $ResourcesModulePath) {
    $Args += "--include-module=resources_rc"
}

if ($ShowScons) {
    $Args += "--show-scons"
}

if ($UseClang) {
    $Args += "--clang"
}

if ($LowMemory) {
    $Args += "--low-memory"
}

$Args += "--windows-icon-from-ico=$IconPath"

foreach ($DllName in @("ffi.dll", "ffi-7.dll", "ffi-8.dll", "expat.dll", "libexpat.dll")) {
    foreach ($DllRoot in $PythonRoots) {
        $DllPath = Join-Path $DllRoot "Library/bin/$DllName"
        if (Test-Path $DllPath) {
            $Args += "--include-data-file=$DllPath=$DllName"
            break
        }
    }
}

$Args += "FRHEED.py"

Write-Host "Using Python: $PythonPath"
Write-Host "Requirements: $RequirementsBasename"
Write-Host "Python source: $($PythonSelection.Source)"
Write-Host "Python version: $($PythonInfo.version)"
Write-Host "Qt version:     $($PythonInfo.qt)"
Write-Host "Python roots:   $($PythonRoots -join '; ')"
Write-Host "App version:    $AppVersion ($WindowsNumericVersion)"
Write-Host "Publisher:      $($ReleaseMetadata.publisher)"
Write-Host "Output dir:     $OutputRoot"
Write-Host "Jobs:           $Jobs"
if ($DryRun) {
    Write-Host "Dry run command:"
    Write-Host "$PythonPath $($Args -join ' ')"
    return
}

try {
    Set-Content -Path $LockPath -Value $PID
    & $PythonPath @Args
    if ($LASTEXITCODE -ne 0) {
        throw "Nuitka exited with code $LASTEXITCODE."
    }

    $ExecutablePath = Join-Path $OutputRoot "FRHEED.dist/FRHEED.exe"
    if (-not (Test-Path -LiteralPath $ExecutablePath -PathType Leaf)) {
        throw "Nuitka completed without producing $ExecutablePath"
    }
    Assert-NoBundledConfig -Root (Split-Path -Parent $ExecutablePath)

    $VersionInfo = (Get-Item -LiteralPath $ExecutablePath).VersionInfo
    $ExpectedProperties = [ordered]@{
        FileVersion = $WindowsNumericVersion
        ProductVersion = $WindowsNumericVersion
        ProductName = $ReleaseMetadata.product_name
        CompanyName = $ReleaseMetadata.publisher
        FileDescription = $ReleaseMetadata.description
    }
    $MetadataProblems = [System.Collections.Generic.List[string]]::new()
    foreach ($Property in $ExpectedProperties.Keys) {
        $Actual = [string]$VersionInfo.$Property
        $Expected = [string]$ExpectedProperties[$Property]
        if ($Actual -ne $Expected) {
            $MetadataProblems.Add("$Property expected '$Expected', found '$Actual'") | Out-Null
        }
    }
    if ($MetadataProblems.Count -gt 0) {
        throw "FRHEED.exe metadata validation failed:`n- $($MetadataProblems -join "`n- ")"
    }

    Write-Host "Standalone executable validated: $ExecutablePath"
}
finally {
    Remove-Item -Path $LockPath -Force -ErrorAction SilentlyContinue
}
