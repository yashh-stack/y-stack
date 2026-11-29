# y-stack One-Command PowerShell Installer for Antigravity & Windows Environments
$ErrorActionPreference = "Stop"

Write-Host "⚡ Installing y-stack skills, workflows, and rules..." -ForegroundColor Cyan

$HomeDir = [System.Environment]::GetFolderPath([System.Environment+SpecialFolder]::UserProfile)
$TargetConfig = Join-Path $HomeDir ".gemini\config"
$TargetAgents = Join-Path $HomeDir ".agents"

New-Item -ItemType Directory -Path (Join-Path $TargetConfig "skills") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $TargetConfig "workflows") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $TargetAgents "skills") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $TargetAgents "workflows") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $TargetAgents "rules") -Force | Out-Null

Copy-Item -Path "skills\*" -Destination (Join-Path $TargetConfig "skills") -Recurse -Force
Copy-Item -Path "skills\*" -Destination (Join-Path $TargetAgents "skills") -Recurse -Force
Copy-Item -Path "workflows\*" -Destination (Join-Path $TargetConfig "workflows") -Recurse -Force
Copy-Item -Path "workflows\*" -Destination (Join-Path $TargetAgents "workflows") -Recurse -Force

Copy-Item -Path "rules\GEMINI.md" -Destination (Join-Path $HomeDir ".gemini\GEMINI.md") -Force
Copy-Item -Path "rules\GEMINI.md" -Destination (Join-Path $TargetConfig "GEMINI.md") -Force
Copy-Item -Path "rules\traceops-invariants.md" -Destination (Join-Path $TargetAgents "rules\traceops-invariants.md") -Force

Write-Host "✅ y-stack installed successfully! Ready for /architect, /build-ship, and /buildathon-pack." -ForegroundColor Green
