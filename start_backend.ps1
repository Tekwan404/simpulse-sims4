param(
    [ValidateRange(1,65535)][int]$Port = 41938,
    [string]$DataDirectory
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$node = $env:SIMPULSE_NODE
if (-not $node) {
    $cmd = Get-Command node -CommandType Application -ErrorAction SilentlyContinue
    if (-not $cmd) { throw "Node.js 24+ not found. Install it or set SIMPULSE_NODE." }
    $node = $cmd.Source
}
& $node -e 'if (+process.versions.node.split(".")[0] < 24) process.exit(1); require("node:sqlite")'
if ($LASTEXITCODE -ne 0) { throw "SimPulse requires Node.js 24+ with node:sqlite." }

if (-not $DataDirectory) {
    $docs = [Environment]::GetFolderPath("MyDocuments")
    if (-not $docs) { throw "Cannot resolve Windows Documents. Set -DataDirectory explicitly." }
    $DataDirectory = Join-Path $docs "Electronic Arts\The Sims 4\SimPulseData"
}
New-Item -ItemType Directory -Force -Path $DataDirectory | Out-Null
$env:SIMPULSE_DB_PATH = Join-Path (Resolve-Path -LiteralPath $DataDirectory).Path "simpulse.db"
$env:SIMPULSE_HOST = "127.0.0.1"
$env:SIMPULSE_PORT = "$Port"
Write-Host "Starting SimPulse Backend on http://127.0.0.1:$Port ..."
& $node "$root\backend\src\server.js"
exit $LASTEXITCODE
