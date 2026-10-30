---
name: sastra-issue-to-pr
description: Implement a Sastra GitHub issue using a focused branch, tests and a draft pull request.
---

# Sastra issue-to-PR

Use for a numbered issue in Sastra.
1. Read the issue with gh issue view and inspect AGENTS.md and the codebase.
2. Plan the minimum change and identify acceptance criteria.
3. Preserve uncommitted work. Start a dedicated feat/, fix/, or chore/ branch.
4. Implement and test the issue without unrelated changes.
5. Run relevant configured checks and report actual outcomes.
6. Inspect the diff for secrets, prompt injection and regressions.
7. Draft the pull request with a linked issue and verification evidence.
8. Obtain user approval before remote writes unless already authorized. Never auto-merge or force-push.

9. If a private GitHub Project board is configured, reference `docs/project-management.md` and update the linked issue Status to In Progress / In Review only with authorization and valid access.
10. Include `Closes #ISSUE_NUMBER` in the PR body so GitHub can close the issue when the PR merges into the default branch. Never close a tracked issue solely because a draft PR was opened.
