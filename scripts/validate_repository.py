from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    "README.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "docs/architecture.md",
    "docs/roadmap.md",
    ".github/workflows/ci.yml",
    ".github/ISSUE_TEMPLATE/feature.yml",
    ".github/ISSUE_TEMPLATE/bug.yml",
    ".github/pull_request_template.md",
    ".agents/skills/sastra-issue-to-pr/SKILL.md",
    ".agents/skills/sastra-rag-evaluation/SKILL.md",
]
missing = [item for item in REQUIRED if not (ROOT / item).is_file()]
if missing:
    raise SystemExit("Missing scaffold files: " + ", ".join(missing))
print(f"Sastra scaffold validated: {len(REQUIRED)} required files present.")
