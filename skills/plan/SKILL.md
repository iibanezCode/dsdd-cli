---
name: plan
description: Paso 2 del proceso de calidad de Batura — diseñar con Claude el plan de implementación de UNA feature (T01, T02…) de una propose cerrada en UN repo, antes de escribir código, en la rama de la propose (feature/<ref>). Elige la feature con status.py --next, lee solo sus casos, las decisiones técnicas comunes del repo (_decisions.md) y sus findings (_findings.md), y trabaja en dos etapas (auditoría y decisiones → detalle fase a fase verificado contra el repo, en formato ligero con fichero:líneas y símbolo), con casos y regresión por ID, tests con el ID del caso, checklist manual, copia de contratos y reglas para datos persistidos y contratos. Los findings y los cambios de spec se registran en _findings.md, nunca en el delta; la Evidence va en el propio plan. Incluye la puerta de implementación: nada se implementa hasta que el plan está Closed, y antes se comprueba si el código cambió desde su commit. Aplicar al planificar una feature en un repo, al retomar un plan, y SIEMPRE antes de implementar cualquier fase de una feature de un proyecto de Batura.
---

# plan — the implementation plan of one feature in one repo

> ## Implementation gate
>
> **Never write or change production code, tests, migrations or configuration for a feature whose plan in this repo is not `Closed`.** If asked to implement, open `docs/plans/<reference>/T<NN>-<name>.md` and check its status table: if any phase is not `Detailed`, say which (`Plan not closed: phases 2 and 4 missing`) and continue Stage B. **A request to implement is not an approval to skip Stage B.** When it is `Closed`: **read [implementation.md](implementation.md) before the first line of code**; the implementation session reads only that file and the plan, never the data model or the rest of this skill's annexes.

**Data model** ([data-model.md](../../reference/data-model.md)), only to plan: read only this skill's sections, `uv run <plugin>/scripts/show.py --model 4.7 4.12 4.18`, and another only when a step cites it (§4.1 for the language, §4.4 for a delta's shape, §2 for an ID format, §5 for the state of a feature: `status.py` applies it). Skills never rely on each other's text.

**Replies** (this line is the summary of [output.md](../../reference/output.md), which is not read): the answer first; cite IDs and `file:line`, never echo a file; one line per change; never paste script output; one question at a time; summaries of six lines or a table, ending with the next step.

**Catalog and delta:** never read a module or a delta whole. `uv run <plugin>/scripts/show.py <quality repo> --propose <ref> T<NN>` prints only this feature's cases, with file:line; `… <PREFIX>` a module's index, `… <ID> <ID>` only the items you need (regression, a requirement).

| | |
|---|---|
| **Precondition** | The propose is `closed` (`propose/<reference>/propose.yaml` in the quality repo), the feature is the one `status.py --next` gives this repo, with no blocking finding of its own not reviewed, and this repo is on `feature/<reference>` |
| **Reads** | this feature's cases, the propose's `decisions.md`, this repo's `docs/plans/<reference>/_decisions.md` and `_findings.md`, the repo's real code; never another feature's plan |
| **Writes** | in this repo only, on `feature/<reference>`: `docs/plans/<reference>/T<NN>-<name>.md` (with its `### Evidence` and `### Entry points` blocks when implemented), `_decisions.md`, `_findings.md`, `contracts/` and `contracts.lock` (through `sync_contracts.py`). Nothing in the quality repo |
| **Leaves the feature in this repo** | `Pending` → `Planning` → `Planned` (`Closed`) → `Implemented` |

Each feature has its own plan, never copied between repos or features. Everything the repos share (platforms and modes, verification points, contracts, the split into features) was closed and frozen in the propose: if something shared has to change, it is a finding (§7), never an agreement between plans.

**Branch and push (R80):** every commit of this skill goes on `feature/<reference>` of this repo (§2), never another branch. Never push: tell the person to push `feature/<reference>` when Stage A starts, after a blocking finding, when the plan is `Closed` and after `Implemented on`; and, when `status` shows the sprint closed in this repo (`<repo> ✓`), to merge it into `develop` (`--no-ff`, no pull request) and push, so QA tests the sprint there.

**New session:** one for each plan, and another between closing the plan and implementing it. Say so at those two points (the person starts it, or runs `/clear`).

**Language:** `team_language` of `product.yaml` (data model §4.1); it goes in the header (`Language: es | en`). If it is missing, stop: the person runs `/batura-quality:setup`, which writes it. Case text from the spec stays verbatim ([language.md](../../reference/language.md)).

**Scripts:** `<plugin>` is the plugin's root folder, two levels above this skill's directory.

**Stack annexes:** [reference/stacks/](../../reference/stacks/), cited as "the stack annex §N". A technology without annex follows the repo's own convention, noted as verified.

**Agents:** none to audit or detail: the session reads the code itself, Grep first, then Read by line ranges. Only `plan-verifier` (`batura-quality:plan-verifier`, read only) checks the phases against the code before closing (§4.3) and before implementing if the code moved. If it is not available, launch a general subagent whose brief is `<plugin>/agents/plan-verifier.md`, with its `model` (sonnet).

The plan template is in [template.md](template.md).

---

## 1. Principles

1. **The plan is a living document.** Written, decided, corrected, rewritten: a final plan unlike the first draft means the process worked.
2. **Never trust a previous analysis without re-verifying it against the current code**, phase by phase.
3. **Every "this won't work the way we thought" is written down** (`CONFLICT FOUND`, `CONFLICT FOUND AND CLOSED`), never corrected silently.
4. **Business and product decisions are not Claude's.** Options with a recommendation and its reason; the person decides; a recommendation not followed is still recorded, with the date.
5. **Zero code until the plan is `Closed`.**
6. **Prefer reuse over invention.** Grep before proposing a new piece.
7. **Red, then green.** The tests of a phase are written first and seen failing, then seen passing.

---

## 2. Before starting

1. **Find the quality repo** (sibling of this repo; its name is in the quality block of this repo's `CLAUDE.md`) and `git pull` it (it lives on `develop`, R80). If the quality block of `CLAUDE.md` is not on this repo's `develop` (`git show origin/develop:CLAUDE.md`), stop: `feature/quality-setup` is merged into `develop` first.
2. **Pick the feature:** `uv run <plugin>/scripts/status.py <quality repo> --next <this repo> [<reference>]`. It applies the rules of data model §5 (a feature in progress first, dependencies implemented here, the open sprint) and gives the plan's path. Report it in one line (`Next: <ref>/T02 out-of-zone-alert · S1 · plan docs/plans/<ref>/T02-out-of-zone-alert.md`). If it lists a **blocking finding of this feature** (from any repo), stop: a `propose-review` comes first; one of another feature does not stop this one. A feature listed as taken on another working branch is someone else's: if it is yours, go on with it.
3. **Stand on `feature/<reference>`:** with a clean tree (otherwise stop and say what is modified), ask before the checkout, then switch to it, or create it from an up-to-date `develop` if it does not exist (`git fetch`, `git switch -c feature/<reference> origin/develop`). Report `Branch: feature/<reference>`.
4. **Read only what this feature needs:** its entry in `propose.yaml` (description, repos, `depends_on`), its cases (`show.py … --propose <ref> T<NN>`), the propose's `decisions.md`, and this repo's `_decisions.md` and `_findings.md` if they exist. Never the other features' plans.
5. **Sync the contracts:** `uv run <plugin>/scripts/sync_contracts.py <quality repo> <this repo>`; commit the copy (Conventional Commits, never AI attribution) and confirm it (`contracts: synced at <sha7>`). Never edit `contracts/` by hand.
6. **Create** `docs/plans/<reference>/T<NN>-<name>.md` from the template, with the status table (§4).

---

## 3. Two stages

### Stage A — Discovery and closing decisions (once, at the beginning)

When the plan does not exist yet or is `Stage A in progress`: **read [stage-a.md](stage-a.md) and follow it.** It audits the repo from this feature's cases, writes the first version (audit, open decisions, phase skeleton with every case assigned), closes the decisions with the person one at a time and marks Stage A `Done`. Decisions that affect more than one feature of this repo go to `_decisions.md`. Report it in one line (`Stage A: 5 phases · 12 cases assigned · 4 open decisions · 1 finding`).

### Stage B — Low-level detail, phase by phase

For each phase, in the agreed order:

1. **Investigate the real code of that phase** yourself, only the files and line ranges it touches (Grep first, then Read with a range); no agent.
2. **Compare the draft of the phase with what was investigated** and correct it explicitly (other names, another signature, a field of another phase).
3. **Detect conflicts actively** (the concrete version per technology is in the stack annex §2):
   - Is what this phase adds covered by the real access or protection mechanism, or does an exception leave it exposed (or blocked)?
   - Does it change an interface, signature or public surface used elsewhere, and break an existing usage?
   - Does the order relative to other phases matter (persisted data, a shared helper)?
   - Which existing tests cover the code it touches, and how many would stop compiling or passing? With the active cases of the modules it touches, they are its regression.
   - Does it depend on data of another phase? State the cross-dependency.
   - Does it need a spec, contract or verification point to change, or a case it cannot automate? Then §7.
   - Does it change persisted data, or a service consumed by another team? Then §8 or §9.
4. **Write the phase in the light format** (data model §4.7; the template has the form): why (one sentence, pointing to the audit); what was verified before writing it; the current state and each change; **Cases** (§5); **Tests** (§6); **Manual checklist** (case IDs whose mode is Manual on this repo's platforms).
5. **Cross-touches.** A phase that touches code another phase detailed adds a "cross-touch pending from Phase X" warning in the first one, pointing to the combined version. Never two versions of a method.
6. **Mark the phase `Detailed`** only when it meets §4.2, update "Verified against code on", and report one line (`Phase 2 Detailed: 6 files · 4 tests · cases INC-025, INC-026`) and up to three bullets with what was new or surprising.

---

## 4. Plan status

### 4.1 The status table

At the top of every plan, updated after every step: the **Plan:** line and one row per phase (template, data model §4.7). Stage A: `Pending` · `Done`. Stage B: `Pending` · `In progress` · `Detailed`.

### 4.2 Definition of `Detailed` — no partial credit

A phase is `Detailed` only when **every** item of the checklist of §11 ([checklist.md](checklist.md)) is ticked, read against the code in this session, with the migration's number checked against the repo and every Stage B.3 question answered.

### 4.3 Closing the plan

When every phase is `Detailed`, run the `plan-verifier` **once on the whole plan**: give it this repo, `<plugin>`, the plan's path and the quality repo. Fix every `wrong` item; read the code for every `unclear` one and resolve it (or ask, §10). Run it again only on the phases the fixes changed, once. Report `plan-verifier: 42 ok · 2 wrong (fixed) · 1 unclear (resolved)`.

The plan is `Closed` when every phase is `Detailed` and the last run left nothing `wrong` or unresolved. Write `Closed on <date> at <commit>`, where `<commit>` is the repo commit the plan was verified against (`git rev-parse HEAD`, with a clean tree), commit the plan on `feature/<reference>` (never AI attribution), remind the push and report `Plan Closed: 5 phases · verified at <sha7>`. Next: implementation, **in a new session**, starting with [implementation.md](implementation.md).

---

## 5. Cases of each phase

1. **Implements:** only cases of this feature (`Feature: T<NN>` in the delta) that the phase makes true on this repo's platforms.
2. **Regression:** active cases of the modules the phase touches whose behaviour must stay the same, crossed with the existing tests it affects. Read each with `show.py <quality repo> --propose <ref> <ID>`: the delta's version only if the feature that modifies it (its `Feature`) is `Implemented` in this repo, else the catalog's (`show.py <quality repo> <ID>`). An existing test that maps to no case is undocumented behaviour: an `internal-case` finding (§7).
3. **Mode:** each case's `Verification` already says, per platform, `Automated` or `Manual`; it was closed in the propose. An `Automated` case on this repo's platform is covered **entirely** by tests that run locally and produce JUnit XML, as the repo's `CLAUDE.md` says (R36). If that is not possible, it is a `not-automatable` finding (§7); never change the mode.
4. For hybrid apps, follow the verification points: web tests count for iOS and Android for logic and screens; native behaviour stays Manual.

---

## 6. Tests of each phase

- **One test, one case.** The case ID goes at the start of the visible test name (stack annex §5). A case may have several tests and fails if any fails.
- **Tests covering several cases are split.** A journey test across behaviours carries no ID.
- **Linked tests** (`action: link` in `specs/_tests.yaml`): one a phase rewrites gets the ID in its name (its link row then matches nothing; the closing of `deliver` removes it); one it does not touch stays linked.
- **Parameterised tests:** the ID in each invocation's name, or split if its data sets belong to different cases (stack annex §5).
- **Contracts:** tests read shared payloads from the repo's `contracts/` copy (stack annex §9), never a hand-written JSON.
- **Levels:** stack annex §4. Name the **existing affected tests** by file and name; "no regressions" is never enough.

---

## 7. Findings and spec changes

A spec that cannot be implemented as written, a case that is wrong or must be split, a contract or verification point that must change, a case that cannot be automated, an internal case for an uncovered part, or a defect seen in the code outside the feature: **read [spec-changes.md](spec-changes.md) and follow it.** The plan records it in `_findings.md`; it never edits the delta, the contracts or `propose.yaml`.

---

## 8. Persisted data changes

When a phase changes persisted data (tables, columns, migrations, stored formats): **read [persisted-data.md](persisted-data.md)** and the stack annex §3 before detailing it.

---

## 9. Contract changes with other teams or services

When a phase touches a surface used outside the propose (an endpoint, payload or service another team or system consumes): **read [contract-changes.md](contract-changes.md)** before detailing it.

---

## 10. When to stop and ask

Ask one question at a time, with your recommendation and its reason first, for a genuine business or product decision not derivable from the code, an architectural fork with real trade-offs, or when the person corrects a recommendation (then redesign its consequences). Do not ask what the repo's convention answers; follow it and record it as verified. If time has passed, two lines first: where we are and what is left.

---

## 11. Checklist before marking a phase `Detailed`

Right before marking a phase `Detailed`: **go through [checklist.md](checklist.md)** and fix whatever fails.

---

## 12. Anti-patterns

- Implementing before the plan is `Closed`, or without the check of [implementation.md](implementation.md).
- Planning a feature other than the one `--next` gives, or two features at once in one repo.
- A commit on a branch other than `feature/<reference>`; pushing or merging for the person.
- Reading the whole delta or another feature's plan.
- Closing without the `plan-verifier`, or with a `wrong` item left.
- A current state not read in this session, or code copied into the plan outside migrations and contracts; reimplementing something that exists under another name.
- Ignoring the order of persisted data changes or shared helpers; assuming a security mechanism covers something new.
- A phase without cases, tests or manual checklist; "no regressions" instead of named cases and tests.
- A test with two case IDs, or an `Automated` case that tests cover only in part.
- Writing in the quality repo (the delta, `Evidence` included, `propose.yaml`, the contracts) from a plan; agreeing anything shared with another repo's plan.
- Editing the `contracts/` copy by hand.
