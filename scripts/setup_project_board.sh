#!/usr/bin/env bash
set -euo pipefail

# Usage: bash scripts/setup_project_board.sh PROJECT_NUMBER
# Initializes a private user-owned GitHub Projects board for Sastra.
OWNER="SoeukBondol-ai"
REPO="SoeukBondol-ai/Sastra"
PROJECT_NUMBER="${1:-}"

if [[ -z "$PROJECT_NUMBER" || ! "$PROJECT_NUMBER" =~ ^[0-9]+$ ]]; then
  echo "Usage: bash scripts/setup_project_board.sh PROJECT_NUMBER" >&2
  exit 2
fi
command -v gh >/dev/null || { echo "Install and authenticate GitHub CLI first." >&2; exit 1; }
gh auth status >/dev/null

visibility="$(gh repo view "$REPO" --json visibility --jq '.visibility')"
if [[ "$visibility" != "PRIVATE" ]]; then
  echo "Refusing to configure a repository that is not private: $REPO ($visibility)" >&2
  exit 1
fi

gh project view "$PROJECT_NUMBER" --owner "$OWNER" >/dev/null
# Project visibility is independent of repository visibility.
gh project edit "$PROJECT_NUMBER" --owner "$OWNER" --visibility PRIVATE >/dev/null
if ! gh project link "$PROJECT_NUMBER" --owner "$OWNER" --repo "$REPO" >/dev/null 2>&1; then
  echo "Project link may already exist; verify it in the Project UI." >&2
fi

has_field() {
  gh project field-list "$PROJECT_NUMBER" --owner "$OWNER" --format json --jq '.fields[].name' |
    grep -Fx -- "$1" >/dev/null
}

if ! has_field "Priority"; then
  gh project field-create "$PROJECT_NUMBER" --owner "$OWNER" --name Priority --data-type SINGLE_SELECT \
    --single-select-options "P0 Critical,P1 High,P2 Normal,P3 Low" >/dev/null
fi
if ! has_field "Area"; then
  gh project field-create "$PROJECT_NUMBER" --owner "$OWNER" --name Area --data-type SINGLE_SELECT \
    --single-select-options "Backend,Frontend,Retrieval,Infrastructure,Research,Quality" >/dev/null
fi
if ! has_field "Estimate"; then
  gh project field-create "$PROJECT_NUMBER" --owner "$OWNER" --name Estimate --data-type NUMBER >/dev/null
fi

# A small consistent label taxonomy for searching issues in the repository.
gh label create "type:feature" --repo "$REPO" --color "1D76DB" --description "Product feature" --force >/dev/null
gh label create "type:maintenance" --repo "$REPO" --color "6F42C1" --description "Maintenance and infrastructure" --force >/dev/null
gh label create "type:test" --repo "$REPO" --color "0E8A16" --description "Tests and quality assurance" --force >/dev/null
gh label create "type:bug" --repo "$REPO" --color "B60205" --description "Bug or regression" --force >/dev/null

# Baseline project classification. Review before running against an existing active board.
for issue in 1 2 3 4 5 6 7 8; do
  url="https://github.com/$REPO/issues/$issue"
  case "$issue" in
    1) priority="P1 High"; area="Infrastructure"; estimate="3"; kind="type:maintenance" ;;
    2) priority="P1 High"; area="Backend"; estimate="5"; kind="type:feature" ;;
    3) priority="P1 High"; area="Retrieval"; estimate="5"; kind="type:feature" ;;
    4) priority="P1 High"; area="Backend"; estimate="3"; kind="type:feature" ;;
    5) priority="P2 Normal"; area="Quality"; estimate="3"; kind="type:test" ;;
    6) priority="P1 High"; area="Infrastructure"; estimate="2"; kind="type:maintenance" ;;
    7) priority="P2 Normal"; area="Frontend"; estimate="5"; kind="type:feature" ;;
    8) priority="P2 Normal"; area="Infrastructure"; estimate="2"; kind="type:maintenance" ;;
  esac

  if ! gh project item-add "$PROJECT_NUMBER" --owner "$OWNER" --url "$url" >/dev/null 2>&1; then
    echo "Issue #$issue may already be in the project. Attempting to configure it." >&2
  fi
  gh project item-edit "$PROJECT_NUMBER" --owner "$OWNER" --url "$url" --field Priority --value "$priority" >/dev/null
  gh project item-edit "$PROJECT_NUMBER" --owner "$OWNER" --url "$url" --field Area --value "$area" >/dev/null
  gh project item-edit "$PROJECT_NUMBER" --owner "$OWNER" --url "$url" --field Estimate --number "$estimate" >/dev/null
  gh issue edit "$issue" --repo "$REPO" --add-label "$kind" >/dev/null
  echo "Configured issue #$issue ($priority / $area / $estimate)"
done

echo
echo "Project setup complete. Verify that the project is PRIVATE."
echo "In GitHub Projects, configure Status choices and add a weekly Sprint iteration field."
echo "Enable built-in auto-add and issue-closed -> Done workflows in Project > Workflows."
