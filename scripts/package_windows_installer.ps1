[CmdletBinding()]
param(
    [string]$Python = "",
    [string]$OutputDir = "dist_windows_release",
    [int]$Jobs = [Math]::Min([Environment]::ProcessorCount, 12),
    [switch]$InstallInnoSetup,
    [switch]$SkipStandalone,
    [switch]$Force,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$InnoSetupVersion = "6.7.3"
$InnoSetupPackageId = "JRSoftware.InnoSetup"

function Resolve-ReleasePython {
    param(
        [string]$RequestedPython,
        [string]$ProjectRoot
    )

    $Candidates = [System.Collections.Generic.List[string]]::new()
    if (-not [string]::IsNullOrWhiteSpace($RequestedPython)) {
        $Candidates.Add($RequestedPython) | Out-Null
    }
    else {
        foreach ($Candidate in @(
            $env:FRHEED_PYTHON,
            $(if ($env:VIRTUAL_ENV) { Join-Path $env:VIRTUAL_ENV "Scripts/python.exe" }),
            $(if ($env:CONDA_PREFIX) { Join-Path $env:CONDA_PREFIX "python.exe" }),
            (Join-Path $ProjectRoot ".venv/Scripts/python.exe"),
            "python.exe",
            "python"
        )) {
            if (-not [string]::IsNullOrWhiteSpace($Candidate)) {
                $Candidates.Add($Candidate) | Out-Null
            }
        }
    }

    $Seen = @{}
    $Failures = [System.Collections.Generic.List[string]]::new()
    foreach ($Candidate in $Candidates) {
        $Resolved = $null
        try {
            if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
                $Resolved = (Resolve-Path -LiteralPath $Candidate).Path
            }
            else {
                $Command = Get-Command $Candidate -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($Command -and $Command.CommandType -eq "Application") {
                    $Resolved = $Command.Source
                }
            }
        }
        catch {
            $Resolved = $null
        }
        if (-not $Resolved -or $Seen.ContainsKey($Resolved.ToLowerInvariant())) {
            continue
        }
        $Seen[$Resolved.ToLowerInvariant()] = $true

        $Check = & $Resolved -c "import ctypes, platform, sys; import nuitka; from PyQt6 import QtCore; assert platform.machine().upper() in {'AMD64', 'X86_64'}; assert sys.version_info[:2] == (3, 13); print(sys.executable)" 2>&1
        if ($LASTEXITCODE -eq 0) {
            return (($Check | Select-Object -Last 1).ToString()).Trim()
        }
        $Failures.Add("$Resolved`: $(($Check | Out-String).Trim())") | Out-Null
    }

    throw "No Windows Python 3.13 AMD64 environment with Nuitka and PyQt6 was found.`n- $($Failures -join "`n- ")"
}

function Find-InnoCompiler {
    $Candidates = [System.Collections.Generic.List[string]]::new()
    $Command = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Command) {
        $Candidates.Add($Command.Source) | Out-Null
    }

    $BaseDirectories = @($env:ProgramFiles, ${env:ProgramFiles(x86)})
    if ($env:LOCALAPPDATA) {
        $BaseDirectories += (Join-Path $env:LOCALAPPDATA "Programs")
    }

    foreach ($Base in $BaseDirectories) {
        if ([string]::IsNullOrWhiteSpace($Base)) {
            continue
        }
        foreach ($Version in @("6", "7")) {
            $Candidates.Add((Join-Path $Base "Inno Setup $Version/ISCC.exe")) | Out-Null
        }
        Get-ChildItem -LiteralPath $Base -Directory -Filter "Inno Setup *" -ErrorAction SilentlyContinue |
            ForEach-Object { $Candidates.Add((Join-Path $_.FullName "ISCC.exe")) | Out-Null }
    }

    foreach ($Candidate in $Candidates | Select-Object -Unique) {
        if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
            return (Resolve-Path -LiteralPath $Candidate).Path
        }
    }
    return $null
}

function Install-InnoCompiler {
    $Winget = Get-Command "winget.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $Winget) {
        throw "Inno Setup is missing and winget.exe is unavailable. Install Inno Setup $InnoSetupVersion manually."
    }

    & $Winget.Source install `
        --id $InnoSetupPackageId `
        --exact `
        --version $InnoSetupVersion `
        --silent `
        --accept-package-agreements `
        --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
        throw "winget failed to install Inno Setup $InnoSetupVersion (exit code $LASTEXITCODE)."
    }
}

function Normalize-WindowsVersion {
    param([string]$Value)

    $Match = [regex]::Match($Value.Trim(), '^(\d+)\.(\d+)\.(\d+)\.(\d+)')
    if (-not $Match.Success) {
        return $Value.Trim()
    }
    return ((1..4 | ForEach-Object { [int]$Match.Groups[$_].Value }) -join '.')
}

function Assert-ReleaseBinaryMetadata {
    param(
        [string]$Path,
        [string]$NumericVersion,
        [pscustomobject]$Metadata
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Expected release binary does not exist: $Path"
    }
    $VersionInfo = (Get-Item -LiteralPath $Path).VersionInfo
    $Checks = [ordered]@{
        FileVersion = $NumericVersion
        ProductVersion = $NumericVersion
        ProductName = $Metadata.product_name
        CompanyName = $Metadata.publisher
        FileDescription = $Metadata.description
    }
    $Problems = [System.Collections.Generic.List[string]]::new()
    foreach ($Property in $Checks.Keys) {
        $Actual = ([string]$VersionInfo.$Property).Trim()
        $Expected = [string]$Checks[$Property]
        if ($Property -in @("FileVersion", "ProductVersion")) {
            $Actual = Normalize-WindowsVersion $Actual
        }
        elseif (
            $Property -eq "FileDescription" -and
            $Actual.Length -eq 60 -and
            $Expected.StartsWith($Actual, [System.StringComparison]::Ordinal)
        ) {
            # Inno Setup 6 exposes text version fields as fixed 60-character strings.
            continue
        }
        if ($Actual -ne $Expected) {
            $Problems.Add("$Property expected '$Expected', found '$Actual'") | Out-Null
        }
    }
    if ($Problems.Count -gt 0) {
        throw "Release metadata validation failed for $Path`:`n- $($Problems -join "`n- ")"
    }
}

function Assert-NoBundledConfig {
    param([string]$Root)

    $BundledConfig = Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction Stop |
        Where-Object { $_.Name -in @("config.ini", "config_default.ini") } |
        Select-Object -First 1
    if ($BundledConfig) {
        throw "Installer source contains a user or developer configuration file: $($BundledConfig.FullName)"
    }
}

if ($Jobs -lt 1) {
    throw "Jobs must be >= 1."
}

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $ProjectRoot
$PythonPath = Resolve-ReleasePython -RequestedPython $Python -ProjectRoot $ProjectRoot

$MetadataPath = Join-Path $ProjectRoot "installer/windows/release-metadata.json"
$Metadata = Get-Content -LiteralPath $MetadataPath -Raw -Encoding UTF8 | ConvertFrom-Json
$VersionOutput = & $PythonPath -c "from modules.version import __version__; print(__version__)" 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Unable to read modules.version: $(($VersionOutput | Out-String).Trim())"
}
$AppVersion = (($VersionOutput | Select-Object -Last 1).ToString()).Trim()
if ($AppVersion -notmatch '^\d{4}\.\d{2}\.\d{2}\.\d{4}$') {
    throw "Application version '$AppVersion' must use YYYY.MM.DD.NNNN format."
}
$VersionParts = @($AppVersion.Split('.') | ForEach-Object { [int]$_ })
if ($VersionParts.Count -ne 4 -or ($VersionParts | Where-Object { $_ -lt 0 -or $_ -gt 65535 })) {
    throw "Application version '$AppVersion' cannot be encoded as a Windows four-part version."
}
$NumericVersion = $VersionParts -join '.'

if ([System.IO.Path]::IsPathRooted($OutputDir)) {
    $ReleaseRoot = [System.IO.Path]::GetFullPath($OutputDir)
}
else {
    $ReleaseRoot = [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot $OutputDir))
}
$StandaloneOutput = Join-Path $ReleaseRoot "nuitka"
$StandaloneDir = Join-Path $StandaloneOutput "FRHEED.dist"
$StandaloneExe = Join-Path $StandaloneDir "FRHEED.exe"
$InstallerOutput = Join-Path $ReleaseRoot "installer"
$InstallerScript = Join-Path $ProjectRoot "installer/windows/FRHEED.iss"
$IconPath = Join-Path $ProjectRoot "icons/updated FRHEED icon.ico"
$LicensePath = Join-Path $ProjectRoot "LICENSE"
$InstallNotesPath = Join-Path $ProjectRoot "installer/windows/INSTALL_NOTES.txt"
$InstallerName = "$($Metadata.product_name)-Setup-v$AppVersion-win-x64.exe"
$InstallerPath = Join-Path $InstallerOutput $InstallerName

foreach ($RequiredPath in @($MetadataPath, $InstallerScript, $IconPath, $LicensePath, $InstallNotesPath)) {
    if (-not (Test-Path -LiteralPath $RequiredPath -PathType Leaf)) {
        throw "Required release input is missing: $RequiredPath"
    }
}

$InnoCompiler = Find-InnoCompiler
if (-not $InnoCompiler -and $InstallInnoSetup -and -not $DryRun) {
    Install-InnoCompiler
    $InnoCompiler = Find-InnoCompiler
}
if (-not $InnoCompiler -and -not $DryRun) {
    throw "Inno Setup $InnoSetupVersion is required. Rerun with -InstallInnoSetup or install package $InnoSetupPackageId."
}

Write-Host "FRHEED Windows release"
Write-Host "Python:          $PythonPath"
Write-Host "Version:         $AppVersion ($NumericVersion)"
Write-Host "Publisher:       $($Metadata.publisher)"
Write-Host "Release root:    $ReleaseRoot"
Write-Host "Inno compiler:   $(if ($InnoCompiler) { $InnoCompiler } else { '<not installed; dry run only>' })"

if (-not $SkipStandalone) {
    $NuitkaParameters = @{
        Python = $PythonPath
        OutputDir = $StandaloneOutput
        Jobs = $Jobs
    }
    if ($Force) {
        $NuitkaParameters.Force = $true
    }
    if ($DryRun) {
        $NuitkaParameters.DryRun = $true
    }
    & (Join-Path $ProjectRoot "scripts/package_nuitka_py313.ps1") @NuitkaParameters
}
elseif (-not $DryRun) {
    Assert-ReleaseBinaryMetadata -Path $StandaloneExe -NumericVersion $NumericVersion -Metadata $Metadata
}

$InnoArguments = @(
    "/DAppVersion=$AppVersion",
    "/DNumericVersion=$NumericVersion",
    "/DSourceDir=$StandaloneDir",
    "/DOutputDir=$InstallerOutput",
    "/DProductName=$($Metadata.product_name)",
    "/DPublisher=$($Metadata.publisher)",
    "/DDescription=$($Metadata.description)",
    "/DHomepageUrl=$($Metadata.homepage_url)",
    "/DSupportUrl=$($Metadata.support_url)",
    "/DUpdatesUrl=$($Metadata.updates_url)",
    "/DAppId=$($Metadata.app_id)",
    "/DAppUserModelId=$($Metadata.app_user_model_id)",
    "/DCopyrightText=$($Metadata.copyright)",
    "/DIconPath=$IconPath",
    "/DLicensePath=$LicensePath",
    "/DInstallNotesPath=$InstallNotesPath"
)

if ($DryRun) {
    Write-Host "Dry run Inno Setup command:"
    Write-Host "$(if ($InnoCompiler) { $InnoCompiler } else { 'ISCC.exe' }) $($InnoArguments -join ' ') $InstallerScript"
    return
}

Assert-ReleaseBinaryMetadata -Path $StandaloneExe -NumericVersion $NumericVersion -Metadata $Metadata
Assert-NoBundledConfig -Root $StandaloneDir
New-Item -ItemType Directory -Path $InstallerOutput -Force | Out-Null
Remove-Item -LiteralPath $InstallerPath -Force -ErrorAction SilentlyContinue

& $InnoCompiler @InnoArguments $InstallerScript
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup exited with code $LASTEXITCODE."
}
Assert-ReleaseBinaryMetadata -Path $InstallerPath -NumericVersion $NumericVersion -Metadata $Metadata

$InstallerFile = Get-Item -LiteralPath $InstallerPath
$Hash = Get-FileHash -LiteralPath $InstallerPath -Algorithm SHA256
$HashPath = "$InstallerPath.sha256"
Set-Content -LiteralPath $HashPath -Value "$($Hash.Hash.ToLowerInvariant())  $($InstallerFile.Name)" -Encoding ASCII

$SourceCommit = (& git -C $ProjectRoot rev-parse HEAD).Trim()
$SourceDirty = [bool](& git -C $ProjectRoot status --porcelain)
$PythonVersion = (& $PythonPath -c "import sys; print(sys.version.split()[0])").Trim()
$NuitkaVersion = (& $PythonPath -c "from importlib.metadata import version; print(version('Nuitka'))").Trim()
$QtVersion = (& $PythonPath -c "from PyQt6 import QtCore; print(QtCore.QT_VERSION_STR)").Trim()
$InnoInstallDirectory = (Split-Path -Parent $InnoCompiler).TrimEnd("\")
$InnoRegistration = Get-ItemProperty @(
    "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*"
    "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*"
    "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*"
) -ErrorAction SilentlyContinue | Where-Object {
    $_.DisplayName -like "Inno Setup*" -and
    $_.InstallLocation -and
    $_.InstallLocation.TrimEnd("\") -eq $InnoInstallDirectory
} | Select-Object -First 1
$InnoVersion = if ($InnoRegistration) {
    [string]$InnoRegistration.DisplayVersion
}
else {
    (Get-Item -LiteralPath $InnoCompiler).VersionInfo.ProductVersion.Trim()
}

$Manifest = [ordered]@{
    product_name = $Metadata.product_name
    publisher = $Metadata.publisher
    app_version = $AppVersion
    windows_numeric_version = $NumericVersion
    architecture = "win-x64"
    minimum_windows = "10.0.17763"
    unsigned = $true
    installer = $InstallerFile.Name
    installer_size_bytes = $InstallerFile.Length
    installer_sha256 = $Hash.Hash.ToLowerInvariant()
    source_commit = $SourceCommit
    source_dirty = $SourceDirty
    build_utc = (Get-Date).ToUniversalTime().ToString("o")
    python_version = $PythonVersion
    nuitka_version = $NuitkaVersion
    qt_version = $QtVersion
    inno_setup_version = $InnoVersion
}
$ManifestPath = Join-Path $ReleaseRoot "release-manifest.json"
$Manifest | ConvertTo-Json | Set-Content -LiteralPath $ManifestPath -Encoding UTF8

Write-Host "Windows release package completed."
Write-Host "Installer: $InstallerPath"
Write-Host "SHA256:   $($Hash.Hash.ToLowerInvariant())"
Write-Host "Manifest: $ManifestPath"
