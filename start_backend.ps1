param(
    [int]$Port = 41938
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$node = "C:\Users\pokam\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe"
if (-not (Test-Path $node)) {
    $cmd = Get-Command node -ErrorAction SilentlyContinue
    if ($cmd) { $node = $cmd.Source } else { throw "Node.js 24+ not found" }
}

$env:SIMPULSE_PORT = "$Port"
Write-Host "Starting SimPulse Backend on http://127.0.0.1:$Port ..."
& $node "$root\backend\src\server.js"
