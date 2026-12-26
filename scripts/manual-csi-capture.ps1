param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('quiet', 'seated', 'near_hand', 'pass', 'table_tap', 'voice')]
    [string]$Label,
    [string]$Port = 'COM4',
    [switch]$MarkKeys,
    [switch]$NoPrompt
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Python = 'D:\Espressif\python_env\idf5.5_py3.11_env\Scripts\python.exe'
$BuildReport = Join-Path $Root 'tmp\agent-development\build-runs\build-8i2ghyjz\report.json'

if (-not (Test-Path -LiteralPath $Python)) {
    throw "ESP-IDF Python environment not found: $Python"
}
if (-not (Test-Path -LiteralPath $BuildReport)) {
    throw "CSI build report not found: $BuildReport"
}
if ($MarkKeys -and $Label -notin @('near_hand', 'pass')) {
    throw '-MarkKeys requires near_hand or pass'
}

Push-Location $Root
try {
    $args = @('-B', '-m', 'scripts.sensor_lab',
        '--build-report', $BuildReport,
        '--port', $Port,
        '--label', $Label)
    if ($MarkKeys) { $args += '--mark-keys' }
    if ($NoPrompt) { $args += '--no-prompt' }
    & $Python @args
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}
finally {
    Pop-Location
}
