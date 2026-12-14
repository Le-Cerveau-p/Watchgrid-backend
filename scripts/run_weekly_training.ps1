param(
    [switch]$ReuseCollaborative
)

$ErrorActionPreference = "Stop"
$backend = Split-Path -Parent $PSScriptRoot
Set-Location $backend

if (-not $env:DATABASE_URL) {
    $env:DATABASE_URL = "sqlite:///./movierec.live3.db"
}

$arguments = @("scripts/train_recommendation_artifacts.py")
if ($ReuseCollaborative) {
    $arguments += "--reuse-collaborative"
}

python @arguments 2>&1 | Tee-Object -FilePath (Join-Path $backend "recommendation-training.log")
if ($LASTEXITCODE -ne 0) {
    throw "Recommendation training failed with exit code $LASTEXITCODE"
}
