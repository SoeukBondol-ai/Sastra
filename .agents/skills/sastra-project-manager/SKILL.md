---
name: sastra-project-manager
description: Plan Sastra development in GitHub Projects, triage issues, assign priorities, track sprint progress and coordinate PR reviews without auto-merging.
---

# Sastra project management

Use when planning issues, sprint work, priorities or dependencies for the Sastra project.

1. Read `docs/project-management.md`, `docs/roadmap.md` and current GitHub issues before making a plan.
2. Locate the actual user-owned GitHub Project number using `gh project list --owner SoeukBondol-ai`. Never invent a project number.
3. Check repository and project privacy; never make either public.
4. Use board fields Status, Priority, Area, Estimate, Sprint and Assignees when available. Do not overwrite assigned fields without approval.
5. Keep issue scopes small, with concrete acceptance criteria and dependency notes.
6. When requested and authorized, add new issues with `gh issue create`, associate with the board using `gh project item-add`, and update status using `gh project item-edit`.
7. For PR tracking, request a human review, record test evidence and link the issue in the PR body. Never auto-merge or close issues prematurely.
8. If board API access or authentication is unavailable, produce exact commands and distinguish planned changes from completed changes.

No secrets or project access tokens belong in repository files.
