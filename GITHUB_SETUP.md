# Getting the checklist into GitHub

Four ways to do it, from least to most effort. You can combine them.

---

## Option 1 — Just commit `TASKS.md` (2 minutes)

GitHub renders `- [ ]` as real checkboxes in any Markdown file. Commit the file and tick
boxes by editing it in the browser or your editor.

```bash
git add TASKS.md && git commit -m "Add build checklist" && git push
```

**Good for:** solo work, zero ceremony.
**Limitation:** no filtering, no assignment, no progress bar, and every tick is a commit.

---

## Option 2 — One tracking issue per phase (10 minutes)

Create an issue per phase and paste that phase's task lines into the body. GitHub renders
them as an interactive task list with a live progress counter ("12 of 21"), and you tick
boxes directly in the issue without committing anything.

If you convert a checklist item into its own issue (hover the item, click the circle icon),
GitHub links them as **sub-issues** and rolls progress up to the parent automatically.

**Good for:** lightweight tracking with progress visibility.

---

## Option 3 — Bulk-create issues with the importer script (recommended)

`import_tasks_to_github.py` parses `TASKS.md` and creates a milestone per phase, labels per
module, and one issue per task.

```bash
# 1. Install and authenticate the GitHub CLI
brew install gh          # or: winget install GitHub.cli / apt install gh
gh auth login

# 2. From inside your repo, preview first
python import_tasks_to_github.py TASKS.md --dry-run

# 3. Import everything
python import_tasks_to_github.py TASKS.md

# Or import phase by phase so the backlog stays readable
python import_tasks_to_github.py TASKS.md --phase "Phase 0"
python import_tasks_to_github.py TASKS.md --phase "Phase 1"
```

Useful details:

- **Idempotent.** It reads existing issue titles and skips any task ID it already finds, so
  you can add tasks to `TASKS.md` later and re-run it safely.
- **Titles are prefixed with the task ID** (`[P2-13] CuPy port of the tick kernel`), which is
  what makes deduplication and cross-referencing work.
- **Labels** are created automatically with per-phase colours: `phase-0` … `phase-4`,
  `module-1` … `module-5`, plus `gpu`, `market`, `execution`, `analytics` and so on.
- **Milestones** map one-to-one onto the phases, so `github.com/<you>/<repo>/milestones`
  becomes your phase progress dashboard with a percentage bar per phase.

Filtering then works the way you'd want:

```bash
gh issue list --label gpu --state open
gh issue list --milestone "Phase 2 — GPU Simulation Engine"
```

---

## Option 4 — GitHub Projects board (best for actually working day to day)

Once the issues exist, add a Project (Projects v2) for a Kanban or table view:

1. Repo → **Projects** → **New project** → Board.
2. Add a workflow: **Settings → Workflows → Auto-add to project**, filtered to `is:issue is:open`,
   so every new issue lands in the backlog automatically.
3. Add custom fields worth having here: `Estimate` (number), `Blocked by` (text), and
   `Model impact` (single select: none / calibration / edge) — the last one keeps you honest
   about which tasks actually move predictive performance versus which are plumbing.
4. Group the board by Milestone to see phases as swimlanes.

---

## Suggested workflow once set up

- Work one milestone at a time; don't open Phase 3 issues while Phase 2's gate report is unwritten.
- Reference the task ID in commits and branches: `git checkout -b P2-13-cupy-tick-kernel`, then
  `git commit -m "P2-13: branch-free tick kernel"`. Add `Closes #42` in the PR body so merging
  ticks the box for you.
- The three gate tasks — `P1-16`, `P2-21` and `P3-21` — are decision points, not deliverables.
  Treat a failed gate as a real answer, not a reason to skip ahead.
- Keep `TASKS.md` in the repo as the canonical plan even after importing; regenerate issues from
  it whenever you add scope.
