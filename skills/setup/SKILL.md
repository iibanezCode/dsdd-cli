---
name: setup
description: Puesta en marcha del proceso de calidad de Batura en un producto — auditoría de solo lectura de los repos (doctor), montaje desde cero del repo de calidad (product.yaml, contratos, e2e), las specs con la skill specs, infraestructura por stack (JUnit XML con el ID del caso, contratos como recursos de test, suite completa ejecutable en local desde el CLAUDE.md), bloque de calidad en el CLAUDE.md de cada repo y renombrado de los tests existentes con el ID de su caso; en un producto nuevo sin código, solo el repo de calidad y product.yaml. Aplicar al adoptar el proceso de calidad en un producto existente o nuevo, al añadir un repo nuevo a un producto o al comprobar que un producto sigue bien montado en un proyecto de Batura.
disable-model-invocation: true
---

# setup — adopting the quality process in a product

**Data model** ([data-model.md](../../reference/data-model.md)): read only this skill's sections, `uv run <plugin>/scripts/show.py --model 1 2 3 4.1 4.11 4.12 4.17`, and another only when a step cites it. Skills never rely on each other's text.

**Replies** ([output.md](../../reference/output.md)): the answer first; cite IDs and `file:line`, never echo a file; one line per change; never paste script output; one question at a time; summaries of six lines or a table, ending with the next step.

| | |
|---|---|
| **Precondition** | Existing product: its code repos are cloned together in one folder. New product: the folder where its repos will live (they may not exist yet) |
| **Reads** | Every repo of the product, each stack annex §9 |
| **Writes** | The quality repo (`product.yaml`, `propose/`, `release/`, `contracts/`, `e2e/`; the specs through the `specs` skill); in each code repo, on a `feature/quality-setup` branch: `CLAUDE.md` (through `specs`), `docs/plans/`, `contracts/` + `contracts.lock`, test infrastructure, renamed tests |
| **Leaves the product** | Audited clean by `doctor.py` and `validate.py` |

**Scripts:** `<plugin>` is the plugin's root folder, two levels above this skill's directory.

**Stack annexes:** what each stack needs, in [reference/stacks/](../../reference/stacks/) §9 (e2e: `e2e.md` §9); how its tests are named, §5.

---

## 0. Principles

1. **Audit first, always read-only.** What the audit finds decides whether this is an existing product to set up, a new product with no code yet (§3.2), or only completing what is missing. Running the skill again on a product already set up only checks (and asks `team_language` if `product.yaml` lacks it, §3); it is also how a new repo joins a product.
2. **Show before moving.** Every move, link or rename is shown first as one table (what · where · action); nothing changes until the person confirms, and an approved table is not shown again.
3. **GitFlow, never push.** In each code repo, changes go on a `feature/quality-setup` branch created from `develop`; in the quality repo, on `develop` itself after a `git pull` (no branches there, the only exception to GitFlow, R80). One commit per concern (Conventional Commits, never AI attribution). Never push, never merge, never touch a repo outside the product.
4. **Infrastructure is code.** Gradle, Karma, Jest and Xcode changes are made with judgement following the stack annex, not by a script. **Pipelines are out of the process (R35):** automated results come from local runs, so `setup` configures no pipeline.
5. **Tests are linked or renamed, never rewritten to pass.** Linking changes no code; renaming changes names only; the full suite must give the same tests and the same results before and after.
6. **The goal of `setup`:** at the end, Claude can run every repo's full suite locally from its `CLAUDE.md`, get its JUnit XML with case IDs, and the product has its specs (or the agreed modules).

---

## 1. Locate

1. **The folder that holds the product's repos.** Usually the folder where the skill is invoked; ask for it if it is not clear (people organise their disks differently). **Ask first, alone: does the product already have code?** For a new product, ask which repos it will have as a table to fill (name · stack · platforms): they go to `product.yaml` even if they do not exist yet. Otherwise, list the git repos in it and confirm with the person which belong to the product, with each one's stack (`springboot` · `android` · `ios` · `angular` · `react-native` · `none`) and the platforms it serves (`Backend` · `Web` · `iOS` · `Android` · `Infra`). Repos with no product code (compose, nginx, scripts) are `stack: none`, `platforms: [Infra]` (data model §4.1).
2. **The quality repo** `<product>-quality`, a sibling of the code repos:
   - cloned already → use it;
   - not cloned → ask for its URL and clone it;
   - not created in Bitbucket yet → creating it is the person's job. Meanwhile it may start locally: `git init -b main`, an empty first commit, then `git switch -c develop`, and the setup work on `develop` (the quality repo has no other branches, R80). The remote is added when it exists; the `CLAUDE.md` block's URL is filled in then.
   - **An existing e2e repo stays as it is** (e.g. Pappstor's `pappstor-e2e-test`): it is not moved into the quality repo and `setup` does not change it. The quality repo is created new, and `product.yaml` names the e2e repo in `e2e_repo` (data model §4.1).

---

## 2. Audit

Run `uv run <plugin>/scripts/doctor.py <quality repo>`. Before `product.yaml` exists it audits every git repo next to the quality repo, guesses each one's stack and prints a `repos:` block to start `product.yaml` from. Per repo it reports `OK` · `MISSING` · `-` for:

- the quality repo's folders and one spec per module;
- the `CLAUDE.md` block, `docs/plans/`, the contracts copy and its lock;
- the stack's test infrastructure (annex §9);
- tests with a case ID, counted from the source.

Show the audit as **one table**: a row per repo (the quality repo first), columns quality block · Testing · `docs/plans` · contracts · test infrastructure · tests with ID or linked, each cell ✓ or ✗. Below it, the order of the work in three points at most, and one question to agree it.

---

## 3. Set up from scratch

1. **Quality repo structure:** `product.yaml` (product, name, client, language of the client, `team_language`, `spec_format: 2`, repos with stack and platforms, `modules: []`, `e2e`), `specs/`, `propose/`, `release/`; `contracts/` if the repos share contracts; `e2e/` if the product has an e2e environment and no e2e repo of its own (annex `e2e.md` §9). **`team_language`** (`es` · `en`, data model §4.1) is asked as a question on its own, with the client's language as the recommendation: the plans and what only the team reads of the specs are written in it, and `plan` stops while it is missing (R86).

### 3.1 An existing product

2. **Specs: load the `specs` skill and follow it** (skills never call each other; Claude loads it explicitly). It writes the `CLAUDE.md` of each repo, the product map, proposes the modules (and fills `product.yaml` → `modules`), and writes the as-built spec of each module with the grill. Come back to this skill (§4) once at least one module is closed: the sample test needs a real case ID.
3. **Whole product or by modules:** the person decides. For a small product (a handful of modules, like Ausolan) recommend the **full inventory before the first propose**; for a big one, the modules the next propose touches first, the rest in batches.

### 3.2 A new product (no code yet)

There is no current behaviour to document, so there is no inventory and no `specs` skill now. `setup` ends after step 1, with `modules: []`, and says what comes next:

- **The first propose is the initial version**: the `propose` skill proposes the modules from the client's requirements and writes one delta per module, every behaviour new, with a skeleton feature `T01` that every other feature depends on. The catalog is born when that release is delivered (the merge writes each module's spec).
- **Each repo is created empty** (by the person, in Bitbucket) before its plan. Its skeleton (the project following the Batura standards of its stack, `CLAUDE.md`, `docs/plans/`, the test infrastructure of §4) is **the plan of the skeleton feature** in that repo, not work of `setup`.
- **Run `setup` again** once a repo's skeleton feature is implemented: it only audits (§6) and reports what is missing.
- **After the first delivery**, the `specs` skill builds the product map from the code (map only), so the drift checks work as in any other product.

## 4. Infrastructure, repo by repo

On the repo's `feature/quality-setup` branch, one commit per item, each reported in one line: `<repo>: <what>, commit <sha7>`. In a new product these items are built by the skeleton feature of each repo (§3.2); `setup` only checks them (§6).

1. **`CLAUDE.md`:** written or completed by the `specs` skill (phase 0) from [claude-md-template.md](../../reference/claude-md-template.md), with its *Quality process* block.

2. **`docs/plans/`** (with a `.gitkeep` if empty).
3. **Contracts** (only if the quality repo has `contracts/`): `uv run <plugin>/scripts/sync_contracts.py <quality repo> <code repo>`, plus the stack annex §9 step that puts `contracts/` on the test path.
4. **Test infrastructure** of the stack annex §9: JUnit XML reports and the reporter or converter (e.g. `ng generate config karma` before `karma-junit-reporter` in recent Angular). A repo with no tests at all (some web front ends) gets the test runner and a first test.
5. **Sample test** (after the first closed module): one test carrying a real case ID of that module, named per the annex §5. Run it and check that the ID appears literally in the JUnit XML. Record the confirmed convention in the annex if it was not there.
6. **`CLAUDE.md` → Testing:** the full-suite command of every level, its prerequisites and where the XML lands, all verified by running them (R36). It is the only place the process reads them from.

---

## 5. Existing tests: classify, link or rename, verify

Large work, done **module by module, in batches**, once the module's spec is closed. The tests of an existing e2e repo are renamed only when the owner decides to touch that repo. It can also be run on its own later, when a module piles up tests without IDs.

### 5.1 The current behaviour first

Tests are renamed after the case they cover, so the module needs its as-built spec (the `specs` skill). Lists that describe the existing tests (like Pappstor's `lista-tests.md`) are a source for it.

### 5.2 Classify every test

The `specs` skill leaves the classification of each module in `specs/_tests.yaml` (data model §4.17), one row per test; review it with the person:

| Test | Class | Case | Action |
|---|---|---|---|
| `fun pendingLoadIsCancelled()` | One case | COLLAR-010 | Link (or rename) |
| `it('creates and edits a zone')` | Several cases | VALLADO-003, VALLADO-004 | Link to both, or split |
| `fun parsesGpsFrame()` | Technical | — | Keep, no ID |
| `test('full onboarding journey')` | e2e journey | — | Keep as smoke, no ID |
| `fun oldEndpointReturns410()` | Obsolete | — | Propose removal |

- **Link by default.** An existing test that covers a case is linked (`action: link`, with `classname` and `name` copied from a real JUnit XML): it keeps its name and history and counts for its case. Rename only if the owner prefers it; a plan that rewrites the test renames it anyway (data model §4.17).
- **One test, one case** for new and renamed tests (data model §2); a test covering several cases is split, or linked to all of them (§4.17). If the split tests are near-identical, the cases are too fine-grained: review the cases, not the tests.
- **Behaviour with no case:** write the case first (back to §5.1), then rename.
- **Parameterised tests** whose data sets map to different cases carry the ID in the name of each invocation (`@ParameterizedTest(name = …)`, `test.each`), not in the method.
- **e2e journeys** not worth splitting stay without ID; if they cover something no other test covers, the focused test is written.
- Tests' own codes (e.g. `A-CO-AU-001`) are kept while the test is linked; a renamed test replaces them with the case ID.

**Nothing is linked or renamed until the person approves the rows** (`approved: <date>` in `specs/_tests.yaml`).

### 5.3 Link or rename

- **Link:** nothing changes in the code repo. Copy each test's `classname` and `name` from the JUnit XML of a real run, set `approved`, and commit `specs/_tests.yaml` in the quality repo. The link rows stay.
- **Rename:** one commit per module, following the stack annex §5. Update every reference to the old names (test lists, exclusion lists, bug lists, CI filters), and remove the renamed rows from `specs/_tests.yaml`.

Either way, in the spec the cases now covered become `Automated` on that platform.

### 5.4 Verify

Run the full suite before and after: the same number of tests, the same ones pass and fail, and the new IDs appear in the JUnit XML. For links, `uv run <plugin>/scripts/collect_run.py <quality repo> --dry-run <repo> <where the XML landed>` must list every linked case ID; a link that matches no test counts for nothing. Any difference means the renaming touched more than names: fix it before going on.

---

## 6. Verify the setup

1. `uv run <plugin>/scripts/doctor.py <quality repo>`: nothing `MISSING` that was agreed to be done.
2. `uv run <plugin>/scripts/validate.py <quality repo> --code-repo ../<repo1> --code-repo ../<repo2>` (one per code repo): no errors, or only the ones agreed with the person.
3. `uv run <plugin>/scripts/map.py <quality repo> --check`: the map is complete for the modules already inventoried.
4. **The proof:** in every code repo, run the full suite exactly as its `CLAUDE.md` says, then `uv run <plugin>/scripts/collect_run.py <quality repo> --dry-run <repo> <where the XML landed>`: the XML is found, the totals match the run, and the sample test's case ID appears. A repo that fails here is not set up.
5. Summarise as **one table** (repo · done · commits on `feature/quality-setup` · left: modules without a closed spec, tests without ID or link), then the next step in one line. Pushing is the person's call, and so is merging: **before the first propose**, the person merges each code repo's `feature/quality-setup` into `develop` (`--no-ff`, no pull request) and pushes it, since `propose` and `plan` check that the quality block of `CLAUDE.md` is on `develop` (R80). Say it as the next step.

---

## 7. Anti-patterns

- Moving, renaming or removing anything before the dry run or the review table was approved.
- Renaming tests and changing their assertions in the same commit.
- Configuring pipelines, pushing, or merging.
- Writing how to run the tests anywhere but the repo's `CLAUDE.md`.
