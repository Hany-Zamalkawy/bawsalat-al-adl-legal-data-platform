<#
.SYNOPSIS
    Mizan / Bawsalat Al-Adl — Unified Windows PowerShell Management CLI
.EXAMPLE
    .\scripts\manage.ps1 test
    .\scripts\manage.ps1 profile
    .\scripts\manage.ps1 up
    .\scripts\manage.ps1 dbt-build
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet("help", "lint", "test", "profile", "migrate", "seed", "dbt-build", "frontend-build", "up", "down", "reset")]
    [string]$Command = "help"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $RepoRoot

try {
    switch ($Command) {
        "lint" {
            ruff check config.py models.py text_utils.py law_data_quality.py db_loader.py main.py pipeline api tests
        }
        "test" {
            pytest -v
        }
        "profile" {
            python -c "import json; from pipeline.corpus_analytics import profile_local_datasets; print(json.dumps(profile_local_datasets(), ensure_ascii=False, indent=2))"
        }
        "migrate" {
            python -m api.migrate
        }
        "seed" {
            python -m api.import_seed
        }
        "dbt-build" {
            docker compose --profile warehouse run --rm dbt
        }
        "frontend-build" {
            Push-Location "$RepoRoot\frontend"
            npm install --no-audit --no-fund
            npm run build
            Pop-Location
        }
        "up" {
            if (-not (Test-Path "$RepoRoot\.env")) {
                Write-Warning ".env not found! Copy .env.example to .env and set PG_PASSWORD and ADMIN_TOKEN first."
                exit 1
            }
            docker compose up -d --build
        }
        "down" {
            docker compose down
        }
        "reset" {
            docker compose down -v
        }
        Default {
            Write-Host "Mizan / Bawsalat Al-Adl — Windows Engineering CLI" -ForegroundColor Cyan
            Write-Host "Usage: .\scripts\manage.ps1 <command>"
            Write-Host "  lint            Run Ruff linter"
            Write-Host "  test            Run Pytest suite (Data Engineering + SCD2 + FastAPI)"
            Write-Host "  profile         Inspect curated Datasets & SCD2 metrics offline"
            Write-Host "  migrate         Apply PostgreSQL migrations"
            Write-Host "  seed            Load unified legal datasets into PostgreSQL"
            Write-Host "  dbt-build       Execute dbt star-schema build & contract tests via Docker"
            Write-Host "  frontend-build  Build React Stitch RTL frontend"
            Write-Host "  up              Start Docker Compose stack (Postgres/pgvector + FastAPI + React)"
            Write-Host "  down            Stop Docker Compose stack"
            Write-Host "  reset           Stop stack and delete Postgres volume"
        }
    }
}
finally {
    Pop-Location
}
