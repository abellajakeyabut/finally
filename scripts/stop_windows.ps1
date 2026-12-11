# Stop and remove the FinAlly container (Windows PowerShell).
# Idempotent. Never touches db\ — your data persists.
$Container = "finally"

docker container inspect $Container *> $null
if ($LASTEXITCODE -eq 0) {
    docker rm -f $Container | Out-Null
    Write-Host "FinAlly stopped. Data in db\ is preserved."
} else {
    Write-Host "FinAlly is not running."
}
