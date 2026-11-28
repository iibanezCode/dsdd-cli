# deliver · the automated moment

Read when the moment *automated* starts (SKILL.md §1). The session never runs a suite itself: one `suite-runner` agent per repo does, so the build and test output never enters the session (R75).

## 3.1 What makes a run count

A run counts **only if five conditions hold** (exact commit, clean working tree, full suite, tests untouched, old reports removed first); `suite-runner` checks them and stops at the first that fails (`agents/suite-runner.md`). The session only asks the person before a `git checkout <commit>`, and a level that cannot run on a device leaves its checks Not run.

How to run each repo's tests lives only in its `CLAUDE.md` (R36). If it does not say, or its commands fail for reasons of the environment, completing it is `setup`'s job (the person launches `/batura-quality:setup`), never a reason to improvise.

## 3.2 One repo at a time, the e2e last

For every repo of `release.yaml` with Automated checks on its platforms, **in sequence** (two builds at once compete for the machine and the emulator), launch the `suite-runner` agent with:

- the code repo and quality repo paths, the release ID, the plugin's root folder;
- the repo's recorded commit and branch, and its platforms (`product.yaml`);
- whether the person allowed a `git checkout <commit>` (ask once, before the first repo, if any `HEAD` differs).

It returns one line. Relay it as it is: `backend: 412 · 410 OK · 2 KO (INC-011, LOGIN-002) · run 20261215-local`.

**`STOPPED: <why>`** is never solved by the agent, nor worked around: decide with the person in one question.

| Why | What follows |
|---|---|
| `HEAD` is not the recorded commit | ask to check it out, or whether the branch moved (then SKILL.md §3: update the commit, `status.py --release`) |
| modified tracked files | the person commits, stashes or discards them; never Claude without asking |
| no commands in `CLAUDE.md`, or the environment fails | `setup` completes it; the repo's checks stay Not run meanwhile |
| a level could not run (no emulator) | its checks stay Not run; the person may retry later |

**End-to-end** (`product.yaml` → `e2e: true`), after every code repo: launch `suite-runner` once more on the quality repo's `e2e/` (or the `e2e_repo`), with the recorded commit of every repo it exercises and the platforms of the project run (e2e annex §4). If any commit differs from `release.yaml`, the run counts as Not run.

**If the agent is not available**, launch a general subagent with the text of `agents/suite-runner.md` as its brief and `model: sonnet`, never the session's model (R68), and the same input. Never fall back to running the suite in this session.

After the last repo, run `coverage.py <quality repo> <id>` and report one line of totals of the Automated checks and the KOs by case. A KO is fixed in its repo (the branch moves: SKILL.md §3) or is the owner's decision at the closing; never re-run a single test to see it pass.
