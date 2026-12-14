#!/usr/bin/env bash
# Aplica las políticas de protección de ramas (dev, test, main) vía GitHub CLI (gh api).
# Uso: ./.github/devsecops/setup_branch_protection.sh owner/mi-repo-microservicios
set -euo pipefail

REPO="${1:?Indica el repositorio en formato owner/repo}"

for BRANCH in dev test main; do
  echo "Configurando protección de rama '$BRANCH' en $REPO..."
  gh api -X PUT "repos/${REPO}/branches/${BRANCH}/protection" --input - <<'JSON' >/dev/null
{
  "required_status_checks": {
    "strict": true,
    "contexts": [
      "1. Validar flujo de ramas y políticas",
      "2. Análisis de vulnerabilidades (Modelo SEMMA)",
      "Veredicto DevSecOps (Check obligatorio)"
    ]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": true,
    "required_approving_review_count": 0
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
  echo "  OK -> $BRANCH protegida."
done
