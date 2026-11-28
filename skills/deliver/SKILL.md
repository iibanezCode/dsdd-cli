---
name: deliver
description: Paso 4 del proceso de calidad de Batura — preparar, probar y cerrar una entrega al cliente en cuatro momentos, cada uno en su sesión (preparar · automáticas · manuales · cierre), empezando siempre por status.py --release. Preparar: comprueba que cada feature está Implemented (también en el commit fijado), crea la release en el repo de calidad, fija el commit de develop de cada repo (nunca por tags), detecta conflictos entre proposes, calcula la matriz (caso × plataforma) y el guion manual, y deja excluir módulos de la regresión manual. Automáticas: un agente suite-runner por repo ejecuta la suite completa según su CLAUDE.md y la recoge (collect_run). Manuales: registra lo que QA dicta por bloques (record_result). Cierre: reglas de entrega, findings revisados, Evidence completa, merge de los deltas al catálogo, informe de calidad HTML y una PR por repo de código hacia main. Aplicar cuando se planifica una entrega, hay que probar una versión, ejecutar los tests de los repos o el e2e, registrar resultados manuales, ver cómo va una entrega, decidir si se entrega con un fallo conocido o cerrarla en un proyecto de Batura.
---

# deliver — testing a delivery and delivering it

**Data model** ([data-model.md](../../reference/data-model.md)): nothing up front: each moment reads only the sections of what it writes by hand. **Prepare:** `uv run <plugin>/scripts/show.py --model 4.8` (`release.yaml`). **Closing:** `--model 4.4` when a missing `Evidence` is written in a delta ([closing.md](closing.md) §5.3). Automated and manual: none (the scripts and `suite-runner` write their files). Skills never rely on each other's text.

**Replies** ([output.md](../../reference/output.md)): the answer first; cite IDs and `file:line`, never echo a file; one line per change; never paste script output; one question at a time; summaries of six lines or a table, ending with the next step.

**Catalog:** never read a module of `specs/` whole: `uv run <plugin>/scripts/show.py <quality repo> <PREFIX>` prints its index, then `… <ID> <ID>` only the items you need, with their file:line (`<PREFIX>:<n>` a section; `--propose <ref> <ID>` the propose's delta first). Deltas are never read whole either.

| | |
|---|---|
| **Precondition** | The proposes to deliver are `closed`, and every feature of each is `Implemented` in every repo it touches (on `origin/develop`, and at the recorded commit once the release exists); findings not reviewed only warn, except blocking ones, which block (§2.0) |
| **Reads** | `propose.yaml`, `spec-deltas/` and `findings.md` of each propose (through the scripts), `specs/`, `product.yaml`, the code repos (read only; their suites run by `suite-runner`) |
| **Writes** | `release/<release-id>/release.yaml`, `results.yaml`, `test-results/<repo>/` (JUnit XML + `run.yaml`), `coverage.yaml`, `manual-script.md`, `quality-report.html`; at the closing the `Evidence` the plans give (copied by `merge.py`) and any missing line (confirmed), `specs/<PREFIX>.md` (merge), stale link rows of `specs/_tests.yaml`, every propose's `propose.yaml`, and one pull request per code repo |
| **Leaves the release** | `planned` while testing; `delivered` (with its proposes) at the end |

**Scripts:** `<plugin>` is the plugin's root folder, two levels above this skill's directory. **Stack annexes:** how each repo runs its tests and where its JUnit XML is, in [reference/stacks/](../../reference/stacks/) §6 (e2e: `e2e.md`).

---

## 0. Principles

1. **One moment per session.** A delivery has four moments (§1), each in its own session; the state lives in the release folder, so nothing is lost between them.
2. **One matrix for everything.** The expected checks (every case × platform, Automated or Manual) are computed once. The manual script is its Manual part; the delivery rules and the report read the same matrix.
3. **Results count by exact commit, never by tag.** The branch delivered is `develop` in every code repo (R80); its commit is recorded, and only runs on those commits count. The quality repo is worked on its `develop` too, after a `git pull`; the person pushes.
4. **Never report what was not executed.** A check without a result is Not run. A test that fails makes its case KO. A run broken by the environment is repeated or recorded as Blocked, never as OK.
5. **Evidence or it did not happen.** A result counts only with its JUnit XML and `run.yaml` in the release folder, or its line in `results.yaml`. Tests are never touched to pass.
6. **The report is generated, never written.** It never promises more than what was tested.
7. **The owner decides, by name.** A known issue, closing with new work not verified, leaving a module's regression out, taking a propose out: each one is recorded with who decided it and why, never Claude's call.

---

## 1. The four moments

**Every session starts** with `uv run <plugin>/scripts/status.py <quality repo> --release <id>` (before the release exists, `status.py <quality repo> <ref>` for each propose). Say in one line the moment it prints and what blocks, then do only that moment; when it prints `automated · manual`, the person picks one.

| Moment | What | Where |
|---|---|---|
| **prepare** | precondition, `release.yaml`, conflicts between proposes, the matrix and the manual script, `regression_skip` | §2 |
| **automated** | the full suite of every repo, one `suite-runner` per repo in sequence, the e2e last | read [automated.md](automated.md) when this moment starts |
| **manual** | the manual checks, dictated by blocks (one or several sessions, e.g. one per platform) | read [manual.md](manual.md) when this moment starts |
| **closing** | delivery rules, findings reviewed, `Evidence`, merge, final report, commit, pull requests | read [closing.md](closing.md) when this moment starts |

Automated and manual may happen in any order, or at once in two sessions. **When a moment ends**, commit the release folder (Conventional Commits, never AI attribution) and close with one line: `Moment <x> done · next: <y>, in a new session (it starts with status --release <id>)`. Progress (§4) may be asked in any short session.

---

## 2. Prepare

### 2.0 Precondition

A propose is delivered whole: its sprints are internal, and nothing QA tested along the way counts. Run `status.py <quality repo> <ref>` for every propose the person wants to deliver:

- **A feature not `Implemented`** in a repo it touches **blocks**: say which (`<ref>/T03 not Implemented in incidencias-app`) and stop; the next step is `plan` in that repo.
- **A blocking finding not reviewed blocks**: a `propose-review` comes first.
- **What the closing will refuse only warns** now (`status` prints it as `the closing will refuse: …`, the same check `merge.py` runs: other findings not reviewed, `Evidence` missing or above three lines): list it in one table. It blocks the closing (§5), so the owner may run a `propose-review` while testing.

### 2.1 The release

1. **Create** `release/<yyyymmdd>/` in the quality repo (date = planned delivery date; the folder is renamed if the date moves before delivery, with every reference updated in the same commit).
2. **Proposes:** the closed proposes this delivery ships, whole, in `release.yaml` → `proposes`.
3. **Repos and branches.** For every repo one of their features touches (and every repo with regression to verify): the **version** delivered (from the proposes' planned versions); the branch is **`develop`** (each propose reached it sprint by sprint; confirm it, never infer from tags, no `release/` branches); `git fetch` and record the **commit** at the head of `origin/develop` (full SHA); `automated_results: local` (a pipeline's XML only if one already kept it for exactly that commit: `pipeline`, `pipeline_run`).
4. **Environment** where the manual checks are done (`staging`, `rc`…).

Ask versions and environment as one table to fill (repo · version · `develop`), and confirm in one line: `release.yaml: 2 proposes · backend develop@a1b2c3d · app develop@d4e5f6a`. **Warn** in one line that, while the release is tested, no sprint of another propose is merged into `develop` in these repos; only fixes. Then run `status.py --release <id>`: **a feature not `Implemented` at a recorded commit blocks** (its sprint is not merged into `develop` yet): say feature and repo, and the person merges it or waits. The same check runs every time a commit moves, and it warns when `develop` moved since its recorded commit.

### 2.2 Conflicts between proposes

`uv run <plugin>/scripts/merge.py <quality repo> <release-id> --dry-run`: with two or more proposes, a requirement or case changed by two of them **blocks** until the owner resolves it by hand (a `propose-review`), before the matrix. Report `No conflicts` or one line per conflict. Its *Before closing* list is for the closing, not now.

### 2.3 The matrix and the manual script

`uv run <plugin>/scripts/coverage.py <quality repo> <release-id> --prepare` computes the **matrix** (every case × platform the release must verify: the proposes' new and modified cases and the regression suite, data model §4.14). The manual regression of `Normal` priority comes **by impact** (R85, §4.14). It writes `coverage.yaml`, an empty line in `results.yaml` for each Manual check, and `manual-script.md` (by platform and module, in the client's language).

- Report it in one line (`Matrix: 34 checks (12 propose · 22 regression) · 18 manual · 2 automated without a test`), then one line per Automated check without a test: the test is written under its feature's plan, or the mode becomes Manual through a `propose-review` (the propose is frozen).
- Report also the manual regression by reason (`always · diff · plan`), the changed files no trace cites (`untraced`: a change there brings no regression unless a plan lists it) and the smoke budget if it warns.
- **Manual regression over 30** (rare now, R85): the script prints the count per module. Show it as one table and ask the owner whether to leave modules out. For each one they name, with a reason, add to `release.yaml` → `regression_skip` `{module, reason, decided_by}` and run `--prepare` again: those checks become `Skipped (owner)`, and the report lists them as the owner's decision. What is not left out and not tested stays Not run.

### 2.4 A propose that is delayed

At any moment before the closing: move it from `proposes` to `removed` (`{propose, reason, decided_by, date}`), run `coverage.py --prepare` again and `status.py --release`. If a recorded commit has `Implemented on` for one of its features, it **warns**: its code ships without being tested as new. Tell the owner in one line; they decide by word (another branch, or deliver it so). Its results stay in `results.yaml`, unused.

---

## 3. When a branch moves

A fix after the runs: update that repo's commit in `release.yaml`, run `status.py --release` (the feature check runs again), and its runs are repeated whole (once the new run counts, `validate.py` only warns of the old ones: `git rm -r` their folders or leave them). Manual results stay; the owner decides by word whether some are repeated.

---

## 4. Progress, in any session

`status.py --release <id>` (moment, blockers, totals), `coverage.py <quality repo> <id>` (the matrix and each check's source), `validate.py <quality repo>`, `report.py <quality repo> <id>` (a partial report, saying so). Report one line of totals (OK · KO · Blocked · Not run · Skipped) and the list of what stops the delivery.

---

## 5. Close the delivery

Moment *closing*: [closing.md](closing.md) — delivery rules, findings, `Evidence` (from the plans), `merge.py`, final report, `validate.py`, commit, and one pull request per code repo from `develop` to `main` (confirmed one by one; no tags).

---

## 6. Anti-patterns

- Doing two moments in one session, or running a suite in the main session instead of `suite-runner`.
- Choosing the commit from a tag, or recording results run on a commit other than the recorded one.
- Leaving a check out of `results.yaml` "because e2e covers it" while that e2e run does not count: the matrix decides.
- Editing `results.yaml` or the report by hand, writing "Not run" lines, changing past results, or deleting a KO after a fix.
- Running only the propose's tests, or skipping a failing test.
- Delivering a propose with a feature not `Implemented` in some repo or at its recorded commit, or part of a propose (a sprint).
- Keeping evidence outside the release folder (a device run in a document, XML in a code repo).
- Delivering new work with a KO, Blocked or Not run check, a known issue, a skipped module or a forced closing nobody decided by name.
- Closing with a finding not reviewed or a requirement without `Evidence`; writing an `Evidence` line without the person's confirmation.
- Merging the specs into the catalog before the delivery, or by hand; tagging a code repo, or opening a pull request without asking.
- Saying "validated" without saying what was executed and how.
