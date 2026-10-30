# Sastra project management

## Private-by-default planning

Use a GitHub Projects **Team planning** project named **Sastra Development**, owned by `SoeukBondol-ai`, with **PRIVATE** visibility. The Git repository is also private; project visibility is a separate setting.

GitHub Projects fields:
- **Status** (existing single-select field): `Backlog`, `Ready`, `In Progress`, `In Review`, `Done`. Edit the Status options in Project settings if needed.
- **Priority** (single select): `P0 Critical`, `P1 High`, `P2 Normal`, `P3 Low`.
- **Area** (single select): `Backend`, `Frontend`, `Retrieval`, `Infrastructure`, `Research`, `Quality`.
- **Estimate** (number): small story-point estimates (1, 2, 3, 5, 8).
- **Sprint** (iteration): one week per iteration. GitHub CLI field-create cannot create an iteration field: create this in the Project's table view using + / New field / Iteration.
- **Assignees** (built-in): assign one primary team member, with other members reviewing the pull request.

Recommended views: Board (group by Status), Backlog (table sorted by Priority), Current Sprint (filter Sprint = current iteration), Roadmap (iteration-based).

## Set up fields and import existing issues

Prerequisites: GitHub CLI installed and authenticated with access to the Sastra repository and the project.

```bash
gh auth status
gh auth refresh -s project
gh project list --owner SoeukBondol-ai
bash scripts/setup_project_board.sh PROJECT_NUMBER
```

The script verifies the repository is PRIVATE, sets the project PRIVATE, links the project to the repo, creates missing Priority/Area/Estimate fields, imports issues #1-#7, assigns baseline values and type labels. It does **not** create a project or overwrite member assignments. It initializes values on the first run: if your board is already actively managed, review the script before rerunning.

The project number is the number in its URL: `github.com/users/SoeukBondol-ai/projects/NUMBER`.

## Built-in workflows — enable in the Project UI

Open the project → upper-right menu → **Workflows**:

1. **Auto-add to project**: select repository `SoeukBondol-ai/Sastra`, filter `is:issue`, and turn on. This affects matching new/updated issues; it does not backfill old ones. The script imports the existing seven.
2. **Item added to project**: default Status `Backlog` (or GitHub's default Todo if you haven't customized options).
3. **Issue closed** → **Done**: turn on.
4. **Pull request merged** → **Done**: turn on if you also track PR items in your project. For linked issues, closing via `Closes #N` will trigger the issue-closed rule.

Keep **auto-close issue when Status changes to Done** disabled unless the team explicitly decides that manually marking Done should close the GitHub issue. Prefer merging verified PRs to close issues.

The repository workflow `.github/workflows/issue-triage.yml` adds a `type:*` label to new or reopened issues based on their title. It uses the default repository GITHUB_TOKEN with `issues: write` only; it does not require a Project PAT or grant access to private documents.

## Human review and Codex workflow

Issue → Ready (human planning) → In Progress (assignee) → linked draft PR → In Review (human) → reviewed and merged → issue auto-closed → Done.

Use the skill `$sastra-issue-to-pr` for a GitHub issue and `$sastra-project-manager` for planning. Codex may prepare branches, test changes and draft PRs only with appropriate repository permissions and approval. No automatic PR merging is configured.

Set repository branch rules separately in Settings / Rules / Rulesets when your GitHub account plan supports it; require pull requests and repository checks before merge.

## Security

Never paste GitHub tokens into chat, issues, workflow files or AGENTS.md. GitHub Projects user-owned board automation with GraphQL generally requires broader project-capable credentials; this starter avoids storing such a secret in GitHub Actions.

## References
- https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-built-in-automations
- https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/adding-items-automatically
- https://cli.github.com/manual/gh_project
