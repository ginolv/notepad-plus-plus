# Build a Windows MSI from the PyInstaller onedir bundle (M9).
#
# Prerequisites: `make release` has produced dist/notepad-plus-plus/,
# and the WiX v4 .NET tool is available (`dotnet tool install --global wix`;
# this script installs it on demand).  Run from the project root:
#
#     make release-msi        (Windows only)
#
# Output: dist/notepad-plus-plus_<version>_<arch>.msi
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$App = "notepad-plus-plus"
$Exe = "npp"
$Dist = Join-Path $Root "dist\$App"

if (-not (Test-Path (Join-Path $Dist $Exe))) {
    Write-Error "error: $Dist\$Exe not found -- run 'make release' first"
    exit 1
}

# --- version + arch --------------------------------------------------------
$Version = (& python -c "import npp; print(npp.__version__)").Trim()
if (-not $Version -or $Version -eq "") { $Version = "0.1.0" }
$Arch = $env:PROCESSOR_ARCHITECTURE
if ($Arch -eq "ARM64") { $WixArch = "arm64" } else { $WixArch = "x64" }
$Out = Join-Path $Root "dist\$App-$Version-$($WixArch).msi"

# --- WiX --------------------------------------------------------------------
$wix = Get-Command wix -ErrorAction SilentlyContinue
if (-not $wix) {
    Write-Host "WiX not found -- installing the .NET tool"
    dotnet tool install --global wix | Out-Null
    $wix = Get-Command wix -ErrorAction SilentlyContinue
}
if (-not $wix) {
    Write-Error "error: WiX tool 'wix' is not available (dotnet tool install --global wix failed)"
    exit 1
}

$Stage = Join-Path $env:TEMP ("npp-msi-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $Stage | Out-Null

# --- generate the .wxs tree (recursive, deterministic) ---------------------
$sb = New-Object System.Text.StringBuilder
[void]$sb.AppendLine('<?xml version="1.0" encoding="UTF-8"?>')
[void]$sb.AppendLine('<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs">')
[void]$sb.AppendLine("  <Package Name=`"Notepad++`" Manufacturer=`"notepad-plus-plus`" Version=`"$Version`" UpgradeCode=`"{A1B2C3D4-0000-4000-8000-000000000001}`" Scope=`"perMachine`">")
[void]$sb.AppendLine('    <MajorUpgrade DowngradeErrorMessage="A newer version is already installed." />')
[void]$sb.AppendLine('    <StandardDirectory Id="ProgramFiles64Folder">')
[void]$sb.AppendLine("      <Directory Id=`"INSTALLFOLDER`" Name=`"$App`">")

$script:DirCounter = 0
function Emit-Dir($FsDir, $Indent) {
    $pad = " " * $Indent
    $script:DirCounter++
    $dirId = "Dir$($script:DirCounter)"
    $rel = $FsDir.FullName.Substring($Dist.Length).TrimStart("\", "/")
    $name = if ($rel -eq "") { $App } else { Split-Path $rel -Leaf }
    [void]$sb.AppendLine("$pad<Directory Id=`"$dirId`" Name=`"$name`">")
    $subDirs = Get-ChildItem -LiteralPath $FsDir.FullName -Directory | Sort-Object Name
    $files = Get-ChildItem -LiteralPath $FsDir.FullName -File | Sort-Object Name
    foreach ($f in $files) {
        $cid = "C$($script:DirCounter)_$($f.Name -replace '[^A-Za-z0-9_.-]', '_')"
        $src = $f.FullName
        $id = "F$($script:DirCounter)_$($f.Name -replace '[^A-Za-z0-9_.-]', '_')"
        [void]$sb.AppendLine("$pad  <Component Id=`"$cid`" Guid=`"*`">")
        [void]$sb.AppendLine("$pad    <File Id=`"$id`" Source=`"$src`" KeyPath=`"yes`" />")
        [void]$sb.AppendLine("$pad  </Component>")
    }
    foreach ($d in $subDirs) { Emit-Dir -FsDir $d -Indent ($Indent + 2) }
    [void]$sb.AppendLine("$pad</Directory>")
}
Emit-Dir -FsDir (Get-Item $Dist) -Indent 6

[void]$sb.AppendLine("      </Directory>")
[void]$sb.AppendLine("    </StandardDirectory>")
[void]$sb.AppendLine("  </Package>")
[void]$sb.AppendLine("</Wix>")

$Wxs = Join-Path $Stage "app.wxs"
Set-Content -LiteralPath $Wxs -Value $sb.ToString() -Encoding UTF8

# --- build ------------------------------------------------------------------
Write-Host "building MSI with WiX (version $Version, arch $WixArch)"
& $wix.Source build $Wxs -o $Out -arch $WixArch
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Remove-Item -Recurse -Force $Stage
Write-Host "built: $Out"
