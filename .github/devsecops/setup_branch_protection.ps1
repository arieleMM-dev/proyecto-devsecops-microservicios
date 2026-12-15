<#
.SYNOPSIS
  Aplica las políticas de protección de ramas (dev, test, main) vía GitHub CLI (`gh api`).
  Cumple Sección 4.2 (sin push directo, solo PR, checks obligatorios, sin bypass de admins, CODEOWNERS).
.EXAMPLE
  .\.github\devsecops\setup_branch_protection.ps1 -Repo "owner/mi-repo-microservicios"
#>
param(
  [Parameter(Mandatory = $true)]
  [string]$Repo
)

$ErrorActionPreference = "Stop"
$branches = @("dev", "test", "main")
$contexts = @(
  "1. Validar flujo de ramas y políticas",
  "2. Análisis de vulnerabilidades (Modelo SEMMA)",
  "Veredicto DevSecOps (Check obligatorio)"
)

foreach ($branch in $branches) {
  Write-Host "Configurando protección de rama '$branch' en $Repo..."
  $body = @{
    required_status_checks = @{
      strict   = $true
      contexts = $contexts
    }
    enforce_admins = $true
    required_pull_request_reviews = @{
      dismiss_stale_reviews           = $true
      require_code_owner_reviews      = $true
      required_approving_review_count = 1
    }
    restrictions        = $null
    allow_force_pushes  = $false
    allow_deletions     = $false
  } | ConvertTo-Json -Depth 6

  $body | gh api -X PUT "repos/$Repo/branches/$branch/protection" --input - | Out-Null
  Write-Host "  OK -> $branch protegida."
}
