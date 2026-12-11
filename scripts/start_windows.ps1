# Start the FinAlly container (Windows PowerShell).
#
# Usage: .\scripts\start_windows.ps1 [-Build] [-NoOpen]
#   -Build    Rebuild the Docker image even if it already exists
#   -NoOpen   Do not open the browser
#
# Idempotent: an existing "finally" container is removed and recreated.
# Data persists in <repo>\db (bind-mounted to /app/db).
[CmdletBinding()]
param(
    [switch]$Build,
    [switch]$NoOpen
)

$ErrorActionPreference = "Stop"

$Image = "finally"
$Container = "finally"
$Port = if ($env:PORT) { $env:PORT } else { "8000" }
$Url = "http://localhost:$Port"

# Resolve the repo root regardless of the caller's working directory.
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker is not running. Start Docker Desktop and try again."
    exit 1
}

if (-not (Test-Path ".env")) {
    Write-Warning ".env not found. Creating it from .env.example. Edit .env to add your OPENROUTER_API_KEY for real AI chat."
    Copy-Item ".env.example" ".env"
}

# If no real OpenRouter key is configured, run the LLM in mock mode so chat still works.
$ExtraEnv = @()
$envLines = Get-Content ".env"
$keyLine = $envLines | Where-Object { $_ -match '^\s*OPENROUTER_API_KEY=' } | Select-Object -Last 1
$mockLine = $envLines | Where-Object { $_ -match '^\s*LLM_MOCK=' } | Select-Object -Last 1
$key = if ($keyLine) { ($keyLine -split '=', 2)[1].Trim().Trim('"', "'") } else { "" }
$mock = if ($mockLine) { ($mockLine -split '=', 2)[1].Trim().Trim('"', "'").ToLower() } else { "" }
if ($mock -ne "true" -and ([string]::IsNullOrEmpty($key) -or $key -eq "your-openrouter-api-key-here")) {
    Write-Warning "OPENROUTER_API_KEY is not set in .env. Starting with LLM_MOCK=true (mock AI replies)."
    $ExtraEnv = @("-e", "LLM_MOCK=true")
}

New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "db") | Out-Null

docker image inspect $Image *> $null
$imageExists = ($LASTEXITCODE -eq 0)
if ($Build -or -not $imageExists) {
    Write-Host "Building Docker image '$Image'..."
    docker build -t $Image .
    if ($LASTEXITCODE -ne 0) { Write-Error "Docker build failed."; exit 1 }
}

docker container inspect $Container *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Host "Removing existing container '$Container'..."
    docker rm -f $Container | Out-Null
}

Write-Host "Starting container '$Container'..."
$dbPath = Join-Path $RepoRoot "db"
$runArgs = @("run", "-d", "--name", $Container, "-p", "${Port}:8000", "-v", "${dbPath}:/app/db", "--env-file", ".env") + $ExtraEnv + @($Image)
docker @runArgs | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "Failed to start container."; exit 1 }

Write-Host -NoNewline "Waiting for FinAlly to become ready"
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "$Url/api/health" -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) { $ready = $true; break }
    } catch { }
    Write-Host -NoNewline "."
    Start-Sleep -Seconds 1
}
Write-Host ""

if ($ready) {
    Write-Host "FinAlly is running at $Url"
    if (-not $NoOpen) { Start-Process $Url }
} else {
    Write-Warning "FinAlly did not respond yet. Check logs with: docker logs $Container"
}
