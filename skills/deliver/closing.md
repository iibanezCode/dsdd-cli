# deliver · the closing moment

Read when the moment *closing* starts (SKILL.md §1). In this order; each step that fails stops the closing with one line of what is missing and who settles it.

## 5.1 The delivery rules

Run `coverage.py <quality repo> <id>` and `validate.py <quality repo>`, apply these rules to the fresh `coverage.yaml` and answer `Can be delivered` or one table of what stops it (case · platform · status · why):

| Situation | New or modified behaviour (the proposes) | What already worked (regression) |
|---|---|---|
| KO | **Not delivered**, unless the owner decides to deliver with that known issue | **Not delivered**, same exception |
| Blocked or Not run | **Not delivered**: new work is delivered verified on every platform; only the owner may close without it (`merge.py --force`) | May be delivered; the report shows it as pending |
| Skipped (owner) | — | Delivered; the report shows the owner's decision |

A check whose platform has no mode set stops it too: only a `propose-review` sets it. On top of them, the closing needs every finding reviewed (§5.2) and every new or modified requirement with `Evidence` (§5.3); `--force` never skips those. Two decisions only the owner takes, by name:

- **A known issue** (a KO delivered anyway): `uv run <plugin>/scripts/record_result.py <quality repo> <release-id> <case> <platform> --deliver-with-issue --decided-by <owner> --reason "…" --fix-in <version> [--issue <ticket>]`. On a Manual check it marks its last KO line; for a failing automated test it adds a KO line with `automated: true`. The client's written acceptance is not needed. Confirm in one line: `INC-011 Web: delivered with issue · decided by <owner> · fix in 2.6.0`.
- **New work Blocked or Not run** closed anyway: only with `merge.py --force --decided-by <owner> --reason "…"` in §5.4, which records it in `release.yaml` → `forced`; the report shows it. Ask the owner for both values; never infer them.

## 5.2 Findings reviewed

For every propose of the release, `uv run <plugin>/scripts/findings.py <quality repo> <ref> --pending`. Any finding not reviewed **stops the closing**: list them (finding · type · repo) and the next step is a `propose-review` with the team, which may decide "no action" or defer one to a later propose (`Deferred:`; `status.py` lists it until a later review takes it). The closing never decides a finding.

## 5.3 Evidence

The `Evidence` comes from the plans (R81): each feature's plan ends with a `### Evidence` block, and `merge.py` reads those blocks at the recorded commit of each repo and writes them into the delta itself, without repeating a symbol. `merge.py <quality repo> <release-id> --dry-run` says which requirements get it from the plans and which do not. Only for those:

1. **None from any plan:** find where the behaviour is decided at the recorded commit of its repo (`git -C <repo> grep -n <symbol> <commit>`), from its cases and the plan of its feature; propose the line in one row (requirement · line), as `- **Evidence** (internal): <repo> <path>:<line> · <Symbol.method>`.
2. **More than three from the plans:** show them in one table and the owner picks at most three.
3. Write them in the delta (its shape: data model §4.4, `uv run <plugin>/scripts/show.py --model 4.4`) **only after the person confirms** (a requirement with `Evidence` in its delta keeps it, and the plans' lines are not added); one commit for all of them.

If the symbol cannot be found, say so: the person or the repo's team writes it. `merge.py` refuses while one is missing.

## 5.4 Merge, report, commit

1. `uv run <plugin>/scripts/merge.py <quality repo> <release-id>` (with `--force --decided-by <owner> --reason "…"` only for §5.1): it refuses with a finding not reviewed or a missing `Evidence`, writes the plans' `Evidence` into the deltas, merges every delta into `specs/` field by field (each `Evidence` with its sha, one History row per propose and module, removed items to section 10) and marks the proposes and the release `delivered`. Then it extracts the map again at the recorded commits and applies the plans' `### Entry points`: report every `WARNING … arrived in <release> without a module` in one line each; the `specs` skill gives them their module (no plan declared them).
2. `uv run <plugin>/scripts/report.py <quality repo> <release-id>`: the **final** report (final only once the release is `delivered`).
3. Remove from `specs/_tests.yaml` the link rows `merge.py` reported as matching no test (a plan renamed the test with its case ID). Then `validate.py` again and commit the quality repo (Conventional Commits, never AI attribution).

## 5.5 A pull request per code repo

For every repo of `release.yaml`, from `develop` to `main` (R80): the team reviews and merges it; deliver never merges, never tags.

- Ask before each one, in one line: `incidencias-backend: PR develop → main (a1b2c3d, release 20261215)? yes/no`.
- On yes: `gh pr create --repo <owner/name from its remote> --base main --head develop --title "release <id>: <repo> <version>" --body "<body>"`, the body giving the release ID, the recorded commit (full SHA) and the proposes; never AI attribution. If `develop`'s head is no longer the recorded commit, say so in the body and to the person.
- Without `gh` (or for a remote it does not serve), print the command, or the URL to open the pull request by hand, for the person to run.

Report in one line per repo (`incidencias-backend: PR #42` or `command printed`), then the closing in one line: `Release 20261215 delivered: 2 proposes into the catalog · report <path> · commit <sha7> · 2 PRs`. The person sends the report to the client.
