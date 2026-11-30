# aionos one-command local launcher (Windows PowerShell). Requires Docker Desktop.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Write-Host "Install Docker Desktop: https://docs.docker.com/get-docker/"; exit 1 }
docker info *> $null; if ($LASTEXITCODE -ne 0) { Write-Host "Start Docker Desktop and retry."; exit 1 }

function New-Secret([int]$n) { -join ((48..57 + 65..90 + 97..122) | Get-Random -Count $n | ForEach-Object { [char]$_ }) }

if (-not (Test-Path .env)) {
  $envText = Get-Content .env.example -Raw
  $envText = $envText -replace '(?m)^SECRET_KEY=.*', ("SECRET_KEY=" + (New-Secret 60))
  $envText = $envText -replace '(?m)^POSTGRES_PASSWORD=.*', ("POSTGRES_PASSWORD=" + (New-Secret 32))
  Write-Host "Microsoft Entra ID sign-in. Register an app in the Entra admin center with redirect URI"
  Write-Host "  http://localhost:3000/api/v1/auth/entra/callback   (platform: Web), then paste its values:"
  $tid = Read-Host "Directory (tenant) ID"
  $cid = Read-Host "Application (client) ID"
  $csecSecure = Read-Host "Client secret value" -AsSecureString
  $csec = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($csecSecure))
  $envText = $envText -replace '(?m)^ENTRA_TENANT_ID=.*', ("ENTRA_TENANT_ID=" + $tid.Trim())
  $envText = $envText -replace '(?m)^ENTRA_CLIENT_ID=.*', ("ENTRA_CLIENT_ID=" + $cid.Trim())
  $envText = $envText -replace '(?m)^ENTRA_CLIENT_SECRET=.*', ("ENTRA_CLIENT_SECRET=" + $csec.Replace('$', '$$'))
  $secure = Read-Host "Groq API key for AI features (press Enter to skip)" -AsSecureString
  $key = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
  if ($key) {
    $envText = $envText -replace '(?m)^AI_PROVIDER=.*', 'AI_PROVIDER=groq'
    $envText = $envText -replace '(?m)^AI_API_KEY=.*', ("AI_API_KEY=" + $key)
  }
  Set-Content -Path .env -Value $envText -NoNewline
  Write-Host "Created .env (secrets generated locally; keep this file private)."
}

Write-Host "Building and starting aionos... first run takes a few minutes."
docker compose up --build -d
for ($i = 0; $i -lt 90; $i++) {
  try { Invoke-WebRequest -UseBasicParsing http://localhost:3000/login | Out-Null
        Write-Host "aionos is running -> http://localhost:3000"; Write-Host "Stop with: docker compose down"; exit 0 } catch { Start-Sleep 2 }
}
Write-Host "Still starting. Check: docker compose ps ; docker compose logs api web"
