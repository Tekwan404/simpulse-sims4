param(
    [switch]$Install,
    [ValidatePattern('^v?[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.]+)?$')][string]$Version
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$dist = Join-Path $root "dist"
$overlayOut = Join-Path $dist "SimPulseOverlay"
$uiSrc = Join-Path $root "ui"
$uiOut = Join-Path $overlayOut "ui"

$node = $env:SIMPULSE_NODE
if (-not $node) {
    $nodeCmd = Get-Command node -CommandType Application -ErrorAction SilentlyContinue
    if (-not $nodeCmd) { throw "Node.js 24+ not found. Install it or set SIMPULSE_NODE." }
    $node = $nodeCmd.Source
}
& $node -e 'if (+process.versions.node.split(".")[0] < 24) process.exit(1); require("node:sqlite")'
if ($LASTEXITCODE -ne 0) { throw "SimPulse requires Node.js 24+ with node:sqlite." }

$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $csc -PathType Leaf)) { throw "64-bit .NET Framework C# compiler not found." }
$wvPkgDir = Join-Path $root "tools\webview2\pkg"
$wvLib = Join-Path $wvPkgDir "lib\net462"
$wvNative = Join-Path $wvPkgDir "runtimes\win-x64\native"

if (-not (Test-Path "$wvLib\Microsoft.Web.WebView2.Core.dll")) {
    Write-Host "[0/4] Downloading Microsoft.Web.WebView2 SDK ..."
    $wvDir = Join-Path $root "tools\webview2"
    New-Item -ItemType Directory -Force -Path $wvDir | Out-Null
    $nupkg = Join-Path $wvDir "webview2.nupkg"
    curl.exe -fsSL --retry 2 --max-time 120 "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.2903.40/microsoft.web.webview2.1.0.2903.40.nupkg" -o $nupkg
    if ($LASTEXITCODE -ne 0) { throw "WebView2 SDK download failed." }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path $wvPkgDir) { Remove-Item -Recurse -Force $wvPkgDir }
    [System.IO.Compression.ZipFile]::ExtractToDirectory($nupkg, $wvPkgDir)
}

Write-Host "[1/4] Building SimPulseOverlay.exe ..."
New-Item -ItemType Directory -Force -Path $overlayOut | Out-Null
& $csc /nologo /target:winexe /platform:x64 /optimize+ `
    /out:"$overlayOut\SimPulseOverlay.exe" `
    /r:"$wvLib\Microsoft.Web.WebView2.Core.dll" `
    /r:"$wvLib\Microsoft.Web.WebView2.WinForms.dll" `
    /r:System.Windows.Forms.dll `
    /r:System.Drawing.dll `
    "$root\overlay_host\SimPulseOverlay.cs"
if ($LASTEXITCODE -ne 0) { throw "csc failed" }

Copy-Item "$wvLib\Microsoft.Web.WebView2.Core.dll" $overlayOut -Force
Copy-Item "$wvLib\Microsoft.Web.WebView2.WinForms.dll" $overlayOut -Force
Copy-Item "$wvNative\WebView2Loader.dll" $overlayOut -Force

Write-Host "[2/4] Copying UI assets ..."
if (Test-Path $uiOut) { Remove-Item -Recurse -Force $uiOut }
Copy-Item -Recurse -Force $uiSrc $uiOut

Write-Host "[3/4] Building SimPulse.package (DBPF 2.1) ..."
& $node "$root\tools\build_package.js"
if ($LASTEXITCODE -ne 0) { throw "build_package.js failed" }

Write-Host "[4/4] Packaging SimPulse.ts4script ..."
$scriptZip = Join-Path $dist "SimPulse.ts4script"
if (Test-Path $scriptZip) { Remove-Item -Force $scriptZip }
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$scriptRoot = (Resolve-Path (Join-Path $root "ts4_script")).Path
$zipStream = [System.IO.File]::Create($scriptZip)
$archive = New-Object System.IO.Compression.ZipArchive($zipStream, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    Get-ChildItem -Path $scriptRoot -Recurse -File | Where-Object {
        $_.Extension -eq ".py" -and $_.FullName -notmatch '\\__pycache__\\'
    } | ForEach-Object {
        $rel = $_.FullName.Substring($scriptRoot.Length + 1).Replace('\', '/')
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $_.FullName, $rel, [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
    }
} finally {
    $archive.Dispose()
    $zipStream.Dispose()
}

$distBackend = Join-Path $dist "backend\src"
New-Item -ItemType Directory -Force -Path $distBackend | Out-Null
Copy-Item "$root\backend\src\*.js" $distBackend -Force

if ($Version) {
    $tag = "v" + $Version.TrimStart('v')
    $zipName = "SimPulse-$tag-win64.zip"
    $zipPath = Join-Path $dist $zipName
    $tempPath = Join-Path $dist (".$zipName." + [guid]::NewGuid().ToString("N") + ".tmp")
    $releaseFiles = @(
        Get-Item -LiteralPath (Join-Path $dist "SimPulse.package"), (Join-Path $dist "SimPulse.ts4script")
        Get-ChildItem -LiteralPath $overlayOut -Recurse -File
        Get-ChildItem -LiteralPath $distBackend -File -Filter "*.js"
    )
    $stream = [System.IO.File]::Open($tempPath, [System.IO.FileMode]::CreateNew)
    try {
        $release = New-Object System.IO.Compression.ZipArchive($stream, [System.IO.Compression.ZipArchiveMode]::Create, $true)
        try {
            foreach ($file in ($releaseFiles | Sort-Object -Property FullName)) {
                $rel = $file.FullName.Substring($dist.Length + 1).Replace('\', '/')
                $entry = $release.CreateEntry("SimPulse/$rel", [System.IO.Compression.CompressionLevel]::Optimal)
                $entry.LastWriteTime = [DateTimeOffset]::Parse("2000-01-01T00:00:00+00:00")
                $inputStream = [System.IO.File]::OpenRead($file.FullName)
                try {
                    $entryStream = $entry.Open()
                    try { $inputStream.CopyTo($entryStream) } finally { $entryStream.Dispose() }
                } finally { $inputStream.Dispose() }
            }
        } finally { $release.Dispose() }
    } catch {
        $stream.Dispose()
        Remove-Item -LiteralPath $tempPath -Force -ErrorAction SilentlyContinue
        throw
    } finally { $stream.Dispose() }
    Move-Item -LiteralPath $tempPath -Destination $zipPath -Force
    $sha = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    "$sha  $zipName" | Set-Content -LiteralPath (Join-Path $dist "SHA256SUMS.txt") -Encoding Ascii
}

Write-Host "Build complete:"
Get-ChildItem $dist | Select-Object Name, Length

if ($Install) {
    $docs = [Environment]::GetFolderPath('MyDocuments')
    $modsDir = Join-Path $docs "Electronic Arts\The Sims 4\Mods\SimPulse"
    Write-Host "Installing to $modsDir ..."
    New-Item -ItemType Directory -Force -Path $modsDir | Out-Null
    Copy-Item "$dist\SimPulse.package" $modsDir -Force
    Copy-Item "$dist\SimPulse.ts4script" $modsDir -Force
    $targetOverlay = Join-Path $modsDir "SimPulseOverlay"
    if (Test-Path $targetOverlay) { Remove-Item -Recurse -Force $targetOverlay }
    Copy-Item -Recurse -Force $overlayOut $targetOverlay
    $targetBackend = Join-Path $modsDir "backend\src"
    New-Item -ItemType Directory -Force -Path $targetBackend | Out-Null
    Copy-Item "$distBackend\*.js" $targetBackend -Force
    Write-Host "Installed SimPulse mod successfully."
}
