# Branches and merges: how to use the view

Dashboard v2's fourth tab (engine queue task 98). It shows, read-only, how work is branched across the three repos,
which AI is working where, the merge trains and the merge queue into the game's main, and Tor's health flags.

## Start it

```
python -m server
```

from the KindlingDashboard folder (or a worktree of it), then open <http://127.0.0.1:8751/#branches>.
Options as for the rest of v2: `--engine` (default `..\Kindling`), `--game` (default `D:\UnityProjects\KindlingDiscovery`),
`--port`. The data API is `GET /api/branches` (`?fresh=1` skips the 20-second cache).

## What it reads (nothing is written)

| Part | Source |
|---|---|
| Branching | `git for-each-ref`, `rev-list --left-right --count`, `merge-base` in the engine (`main` against `origin/main`), the work repo `copies/work` (trunk `kindling/work`) and the game's main checkout (`main` against `origin/main`) |
| Stacking | a branch that contains another open branch's tip is drawn from it, with only its own commits |
| Who works where | `git worktree list` in the engine, the dashboard and the work repo; `copies/*`; the persona from the branch name (`alva/86-...`), else the `Kindling-Step` trailer, else the queue task's Owner line |
| Locks | the lock files `tools/lock.py status` reads (`<engine>/logs/locks/*.json`, or `KINDLING_LOCK_DIR`); a lock is stale when its pid is gone or its `until` has passed. No lock is taken |
| Trains | every branch named `*merge-train*`; members from `git branch --merged <train>`, the order from the train's own first-parent merge commits, "carried" when an older train already had it; suite lines only from the train's own merge commits or `reports/merge-guide-*.md` |
| Merge order | the numbered steps of the newest `reports/merge-guide-*.md` in the engine |
| Work commits not in main | `kindling/work` since the work commit of the newest applied, committed or pushed `logs/merges/m-*/manifest.json`, with `Kindling-Job` and `Kindling-Step` |
| Preconditions | `merge_into_main.py --auto`'s checks, each recomputed: caught up, clean, not blocked, smoke recorded for this exact commit (`logs/merges/smoke.json`), nothing staged in main |
| Dry run | `tools/merge_into_main.py` with no flags (its dry run: no lock, nothing written), in a background thread; it takes minutes on a big plan and reruns only when `kindling/work`, `main-snapshot` or main's HEAD move |
| Health flags | big-bang (more than 50 commits, or a merge of more than 500 files), settings drift (uncommitted `ProjectSettings/` or `Assets/Settings/` in `copies/work`, info for the other copies), non-Kindling authors on work-repo branches, stale branches (3 days), backup age (24 h, `config/branch_check.toml [backups]`), a merge in progress, a dirty main checkout, the game's main behind origin |

Every git call runs with `--no-optional-locks`, `GIT_OPTIONAL_LOCKS=0` and `safe.directory=*` through the environment
(the D: drive does not record ownership; no git config is changed).

## Settings

`server/config.toml`, `[branches]`: the train name pattern, stale days, the big-bang limit, backup hours, the author
the work repo should have, the settings paths, the lane window, and `dry_run = false` to switch the background dry run off.

## Reading the lane diagram

One row per branch on a shared time axis; dots are the branch's own commits. A curve is where it forked: from the
trunk, or from the branch it is stacked on. `▤` is a train; the rows under it with `└` are the branches it took in, and
the dashed elbow is the merge. `‹` forked before the window, `⏸` stale. Merged branches are grey at the bottom. The
right column is `+ahead −behind` against the trunk, or `+n own` for a stacked branch. Hover a row for its details;
"Table" under each diagram has the same data as rows.

## Tests

```
python -m unittest discover -s tests -v
```

Throwaway git repos only; one test checks that the reads leave a repo's `.git` untouched.
