#!/usr/bin/env python3
"""
Import TASKS.md into GitHub as milestones, labels and issues.

Requires the GitHub CLI (`gh`), authenticated:  gh auth login

Usage:
    python import_tasks_to_github.py TASKS.md --dry-run
    python import_tasks_to_github.py TASKS.md
    python import_tasks_to_github.py TASKS.md --repo owner/name --phase "Phase 1"

The script is idempotent: it reads existing issue titles first and skips any task
whose ID already exists, so you can re-run it after adding new tasks to TASKS.md.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field

H2_RE = re.compile(r"^##\s+(?P<name>.+?)\s*(?:\{milestone:\s*(?P<ms>[^}]+)\})?\s*$")
H3_RE = re.compile(r"^###\s+(?P<name>.+?)\s*(?:\{labels:\s*(?P<labels>[^}]+)\})?\s*$")
TASK_RE = re.compile(
    r"^- \[(?P<done>[ xX])\] `(?P<id>[A-Za-z0-9-]+)` \*\*(?P<title>.+?)\*\*\s+—\s+(?P<body>.+?)\s*$"
)

# Stable colours per label prefix so the issue list stays readable.
LABEL_COLOURS = {
    "phase-0": "ededed",
    "phase-1": "1d76db",
    "phase-2": "0e8a16",
    "phase-3": "fbca04",
    "phase-4": "d93f0b",
    "ongoing": "5319e7",
}
DEFAULT_COLOUR = "c5def5"


@dataclass
class Task:
    id: str
    title: str
    body: str
    done: bool
    milestone: str
    section: str
    labels: list[str] = field(default_factory=list)

    @property
    def issue_title(self) -> str:
        return f"[{self.id}] {self.title}"

    @property
    def issue_body(self) -> str:
        return (
            f"{self.body}\n\n"
            f"---\n"
            f"**Task ID:** `{self.id}`  \n"
            f"**Section:** {self.section}  \n"
            f"**Milestone:** {self.milestone}\n\n"
            f"_Imported from `TASKS.md`._\n"
        )


def parse_tasks(path: str) -> list[Task]:
    tasks: list[Task] = []
    milestone = "Backlog"
    section = "General"
    labels: list[str] = []

    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.rstrip("\n")

            m2 = H2_RE.match(line)
            if m2:
                milestone = (m2.group("ms") or m2.group("name")).strip()
                continue

            m3 = H3_RE.match(line)
            if m3:
                section = m3.group("name").strip()
                raw_labels = m3.group("labels") or ""
                labels = [l.strip() for l in raw_labels.split(",") if l.strip()]
                continue

            mt = TASK_RE.match(line)
            if mt:
                tasks.append(
                    Task(
                        id=mt.group("id"),
                        title=mt.group("title").strip(),
                        body=mt.group("body").strip(),
                        done=mt.group("done").lower() == "x",
                        milestone=milestone,
                        section=section,
                        labels=list(labels),
                    )
                )
    return tasks


def _checked(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{proc.stderr.strip()}")
    return proc


def detect_repo() -> str:
    proc = _checked(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"])
    return proc.stdout.strip()


def ensure_labels(repo: str, labels: set[str], dry_run: bool) -> None:
    existing = set()
    proc = subprocess.run(
        ["gh", "label", "list", "--repo", repo, "--limit", "200", "--json", "name"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        existing = {item["name"] for item in json.loads(proc.stdout)}

    for label in sorted(labels - existing):
        colour = LABEL_COLOURS.get(label, DEFAULT_COLOUR)
        print(f"  label: {label}")
        if dry_run:
            continue
        subprocess.run(
            [
                "gh",
                "label",
                "create",
                label,
                "--repo",
                repo,
                "--color",
                colour,
                "--description",
                "Auto-created from TASKS.md",
            ],
            capture_output=True,
            text=True,
            check=False,
        )


def ensure_milestones(repo: str, milestones: list[str], dry_run: bool) -> None:
    proc = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{repo}/milestones",
            "--paginate",
            "-q",
            ".[].title",
            "-X",
            "GET",
            "-f",
            "state=all",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    existing = set(filter(None, (proc.stdout or "").splitlines()))

    for ms in milestones:
        if ms in existing:
            continue
        print(f"  milestone: {ms}")
        if dry_run:
            continue
        subprocess.run(
            ["gh", "api", "-X", "POST", f"repos/{repo}/milestones", "-f", f"title={ms}"],
            capture_output=True,
            text=True,
            check=False,
        )


def existing_task_ids(repo: str) -> set[str]:
    proc = subprocess.run(
        [
            "gh",
            "issue",
            "list",
            "--repo",
            repo,
            "--state",
            "all",
            "--limit",
            "1000",
            "--json",
            "title",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return set()
    ids = set()
    for item in json.loads(proc.stdout):
        m = re.match(r"^\[([A-Za-z0-9-]+)\]", item["title"])
        if m:
            ids.add(m.group(1))
    return ids


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("tasks_file", nargs="?", default="TASKS.md")
    ap.add_argument("--repo", help="owner/name (defaults to the current repo)")
    ap.add_argument("--phase", help="only import tasks whose milestone contains this string")
    ap.add_argument("--dry-run", action="store_true", help="print what would be created")
    args = ap.parse_args()

    tasks = parse_tasks(args.tasks_file)
    if not tasks:
        print("No tasks parsed. Check the TASKS.md formatting.", file=sys.stderr)
        return 1

    if args.phase:
        tasks = [t for t in tasks if args.phase.lower() in t.milestone.lower()]

    repo = args.repo or detect_repo()
    print(f"Repository: {repo}")
    print(f"Parsed {len(tasks)} tasks\n")

    print("Ensuring labels and milestones:")
    ensure_labels(repo, {l for t in tasks for l in t.labels}, args.dry_run)
    seen: list[str] = []
    for t in tasks:
        if t.milestone not in seen:
            seen.append(t.milestone)
    ensure_milestones(repo, seen, args.dry_run)

    already = set() if args.dry_run else existing_task_ids(repo)
    created = skipped = 0

    print("\nCreating issues:")
    for t in tasks:
        if t.id in already:
            skipped += 1
            continue
        print(f"  {t.issue_title}")
        if args.dry_run:
            created += 1
            continue
        cmd = [
            "gh",
            "issue",
            "create",
            "--repo",
            repo,
            "--title",
            t.issue_title,
            "--body",
            t.issue_body,
            "--milestone",
            t.milestone,
        ]
        for label in t.labels:
            cmd += ["--label", label]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            print(f"    FAILED: {proc.stderr.strip()}", file=sys.stderr)
        else:
            created += 1

    print(f"\nDone. Created {created}, skipped {skipped} (already present).")
    if args.dry_run:
        print("This was a dry run; nothing was written to GitHub.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
