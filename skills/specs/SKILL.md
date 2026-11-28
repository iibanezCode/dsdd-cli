---
name: specs
description: Generar y mantener las specs de un producto de Batura a partir de su código — CLAUDE.md de cada repo, análisis exhaustivo de todos los repos con el mapa del producto (endpoints, jobs, rutas, pantallas, llamadas entre repos), propuesta de módulos, specs as-built módulo a módulo con evidencia en el código, entrevista /grill-me de una pregunta cada vez (intención o defecto, huecos, lo que solo sabe el cliente), casos Dado/Cuando/Entonces con prioridad y modo de verificación, clasificación de los tests existentes, cuestionario para el cliente, comprobación de completitud y sincronización cuando el código cambia fuera del proceso. Aplicar al documentar un producto que no tiene specs, al completar o revisar un módulo, al retomar un inventario a medias o al comprobar si las specs siguen al día con el código en un proyecto de Batura.
---

# specs — the specs of a product, from its code

**Data model** ([data-model.md](../../reference/data-model.md)): read only this skill's sections, `uv run <plugin>/scripts/show.py --model 1 2 4.1 4.2 4.11 4.15 4.17 4.18`, and another only when a step cites it. Skills never rely on each other's text.

**Replies** ([output.md](../../reference/output.md)): the answer first; cite IDs and `file:line`, never echo a file; one line per change; never paste script output; one question at a time; summaries of six lines or a table, ending with the next step.

| | |
|---|---|
| **Precondition** | The quality repo exists with a `product.yaml` (its `modules` may still be empty) and every repo of the product is cloned next to it |
| **Reads** | Every repo of the product (read only, plus harmless local commands), `product.yaml`, `specs/`, `release/*/release.yaml` |
| **Writes** | `CLAUDE.md` of each code repo (on `feature/quality-setup`); in the quality repo: `specs/_map.yaml`, `product.yaml` → `modules`, `specs/<PREFIX>.md`, `contracts/` (the shared payloads that already exist), `specs/_tests.yaml`, `specs/_client-questions.md` (through its script) |
| **Leaves each module** | `pending` → `draft` → `grilling` → `closed` in the map |

**Scripts:** `<plugin>` is the plugin's root folder, two levels above this skill's directory.

**Agents:** the code is read by agents, so this session keeps its context for the interview. `repo-analyst` (`batura-quality:repo-analyst`, read only) analyses one repo for phase 1 (§3); `spec-drafter` (`batura-quality:spec-drafter`) writes a module's draft and its contracts (§5.1); `spec-verifier` (`batura-quality:spec-verifier`, read only) checks a spec against the code before a module closes (§5.5) and after a sync (§7); `spec-migration-reviewer` (read only) reviews a module in a migration (migrate.md). Give each one the quality repo and `<plugin>`. If an agent is not available, launch a general subagent whose brief is the content of `<plugin>/agents/<agent>.md`, with the `model` of its header (never the session's).

**Reading modules:** every module, the one being written too, is read through its index and by ID with `uv run <plugin>/scripts/show.py <quality repo> <PREFIX> | <ID> …` and edited line by line, never loaded whole (R82).

**References:** [claude-md-template.md](../../reference/claude-md-template.md); the stack annexes [reference/stacks/](../../reference/stacks/) §10 (entry points) and §5 (case IDs in test names); [language.md](../../reference/language.md).

---

## 0. Principles

1. **What is not asked gets invented.** Nothing is assumed. But what the code answers without ambiguity is not asked either: it is written, with its evidence. Asked are intent, doubts, gaps and what the code cannot show (R33).
2. **One question at a time**, with context (what the code does, with `file:line`) and a recommendation, through the structured question tool when there are clear options. Never answer a question yourself to keep going.
3. **An as-built spec is true today.** It describes what the code does at a baseline, not what it should do. What should be different is a known defect, section 8 (or an open question), never a requirement that the code does not meet.
4. **Every statement has evidence.** A requirement without `Evidence` is not as-built; something not confirmed is an open question.
5. **Each text in the language of who reads it:** [language.md](../../reference/language.md).
6. **Resumable.** The map and the spec files are the state: any session can stop, and the next one continues from them.
7. **Git:** `git pull` the quality repo before reading or writing it; its commits (one per module) go on its `develop`, with no branches (R80); each code repo's `CLAUDE.md` goes on its `feature/quality-setup` branch. Conventional Commits, **never AI attribution**; never push: the person does.

---

## 1. Start

1. **Find the quality repo** and read `product.yaml`. If it does not exist, ask the person to run `/batura-quality:setup` first (setup is only launched by hand). A new product with no code yet has nothing to inventory: its specs come from its first propose (`propose`).
2. **Ask which branch of each repo** the specs describe (normally `develop`; never infer it from tags). Each repo must be on that branch with a clean working tree; if one is not, say so and ask before checking anything out. `map.py` prints each repo's branch and last commit date: very different dates are a warning sign.
3. **The client's documents.** Ask whether there are requirement documents (specifications, manuals, old proposals), even if outdated. They are a source of intent and of questions, never of truth: an as-built spec says what the code does. List them in `product.yaml` → `documents` (name, where: a path, normally the project's `docs/` or `assets/`, or a link; date); never copy them into the quality repo.
Ask 2 and 3 together, in one short block: the only exception to one question at a time.
4. **Decide the mode** from the files:

   | Situation | Mode |
   |---|---|
   | Specs in format 1 (no `spec_format: 2`: the scripts say "migrate first") | Migration: read [migrate.md](migrate.md) and follow it |
   | A migration half done (`spec_migration: in_progress` in `product.yaml`) | Resume the migration ([migrate.md](migrate.md), *Resuming*): it goes before any other mode, inventory included |
   | No `specs/_map.yaml`, and the specs come from a delivered release, not from the code (a new product after its first delivery) | Map only: read [map-only.md](map-only.md) and follow it |
   | No `specs/_map.yaml`, or modules `pending` | Inventory: phases 0 → 4 |
   | A module in `draft` or `grilling` | Resume that module (phase 3) |
   | Every module `closed` | Sync (§7, [sync.md](sync.md)): look for drift |
   | Client answers received | Apply them (§6, [completeness.md](completeness.md)) |

---

## 2. Phase 0 · the `CLAUDE.md` of each repo

At the start of an inventory, before phase 1, every repo gets its `CLAUDE.md` by the rules of [claude-md-template.md](../../reference/claude-md-template.md) (an existing one is never rewritten: what is missing is proposed as a diff), committed on its `feature/quality-setup` branch, created from `develop` if missing, after asking. The client folder's own `CLAUDE.md` (the folder that holds the repos), if it exists, is brought up to date with the list of repos.

---

## 3. Phase 1 · exhaustive analysis

1. Run `uv run <plugin>/scripts/map.py <quality repo>`. It extracts the entry points of every repo with an extractor (Spring Boot, Angular, Android, React Native) into `specs/_map.yaml`, records each repo's commit as the baseline, links front-end calls to backend endpoints, and prints `QUESTION` lines for what does not match.
2. **One `repo-analyst` agent per repo, all in parallel.** Give each the quality repo, `<plugin>`, the repo and its stack, and what the person already said about the product. Each reads its repo at the map's baseline and returns the report `agents/repo-analyst.md` describes, each item with `file:line`.
3. **Do not read the code yourself in this phase:** work on the reports, and do not report the phase to the person: go straight to the modules. Open a file only to settle a contradiction between two reports.
4. Write the reports' map additions into `specs/_map.yaml` with `source: claude`, and the technical entries as `ignored: <reason>` (health checks, docs endpoints, the wildcard route).
5. Keep from the reports, for phases 2 and 3: the functional areas, the shared payloads and parameters (each one goes with the module that owns it, §5.1), the rules and the suspicions. They live only in this session: if it ends before every module has its draft, the `spec-drafter` finds them again in the code.

---

## 4. Phase 2 · modules

**Propose the modules** from the functional areas of the phase 1 reports, joined across repos, following [modules.md](../../reference/modules.md) (what a module is, its size and prefix, the proposal table), then grill the doubtful borders one by one. Order: first the modules the next feature will touch.

If there are documents, index them (titles and sections, not their text) and use them to check the areas; once the modules are approved, write in each module of the map the sections that concern it (`documents:`).

Also ask here the `QUESTION` lines of the map (calls without endpoint, endpoints nobody calls, routes without guard): their answers often move borders. Show the table, then `Map questions: <n>`, then the first question.

A new product splits a module above 15 requirements or 60 cases by subprocess (`validate` warns); an existing one keeps its file and splits the work (§5.1). When approved: write `product.yaml` → `modules`, assign every map entry to a module (entities to the module that owns them), and set every module `pending` in the map.

---

## 5. Phase 3 · one module at a time

Set the module `draft` in the map.

### 5.1 The as-built draft

**The `spec-drafter` agent writes it.** Give it the quality repo, `<plugin>`, the module (prefix, name, its map entries and entities, repos and platforms), the client's language, the parts of the phase 1 reports that concern the module (payloads, parameters, rules, suspicions), the document sections of the module (`documents:` in the map) and what the person already said. A big module (over ~15 requirements) goes in groups of requirements: one `spec-drafter` after another on the same file, each taking the next free IDs from the index; never in parallel (they would take the same IDs). It writes `specs/<PREFIX>.md` (or **completes it** if it exists: a part `propose` documented, or items delivered by features; existing items are kept as they are, and the ones the code no longer matches come back as `conflicts`, each a question of the grill: changed outside the process, or a defect?) and the module's files in `contracts/`, runs `validate.py`, and returns the questions for the interview (with their `file:line` context and a recommendation) and the existing tests that cover each case.

Tell the person the draft in one line (`DOC: 12 requirements · 41 cases · 9 questions · 3 document differences · 0 conflicts`) and start the grill. **Read the draft by its index and one requirement at a time, not the code:** check it against [draft-rules.md](draft-rules.md) (a requirement without Evidence, cases per field, a parameter stated as a constant, a missing verification point…) and send it back to the agent with what to fix, or fix small things yourself. Open the code only to settle something specific.

The rules of the draft (§5.1 to §5.1.3: content of each section, cases, verification points, parameters, the non-functional checklist, contracts) are in [draft-rules.md](draft-rules.md). **Read it before reviewing a draft**, and before writing one yourself if no agent is available.

Run `uv run <plugin>/scripts/validate.py <quality repo>` and fix what it reports.

### 5.2 The grill-me

Set the module `grilling`. Prepare the list of questions from the `spec-drafter`'s questions, its `doc_differences` ("the document says X, the code does Y": changed since, a defect, or the document is wrong?), the open questions, the map's mismatches, code that looks like a defect, and the four axes applied to each requirement: **functionality, edge cases, behaviour, flows and UX**. Keep only questions whose answer would change the spec.

- **Order, from structure to detail:** scope and borders → actors and roles → main flows → business rules → errors and edge cases → screen states and UX → non-functional → the why of decisions. First the questions whose answer removes others.
- **One at a time**, with progress ("AUTH · 4 of ~18"), context with `file:line`, a recommendation and always an "I don't know" option. Example:

  > **AUTH · 4 of ~18** — The password link expires after 24 h (`PasswordUpdateRequestCleanerScheduler.kt:18`) and a used link keeps working until then (`UpdatePasswordService.kt:41`). Is reusing a used link intended?
  > • **No, it is a defect** (recommended: single-use links are the norm) → known defect
  > • Yes, it is intended → `Success` case
  > • I don't know → asked to the client
  > • Nobody knows → kept as it is, assumed

- **Apply every answer at once** to the spec file and confirm it in one line ("AUTH-R04: AUTH-014 added as known defect"). A why becomes a design decision with `Source: owner <date>`.
- **"I don't know"** turns the question into `Ask: client` in section 9; the grill goes on.
- **"Nobody knows"** (the client will not know either: old behaviour nobody remembers deciding): the spec describes it as it is, and a design decision records it with `Source: assumed <date>` ("se mantiene el comportamiento actual; nadie sabe si fue intencionado"), so whoever changes it later knows it was never confirmed. Not for money, data, privacy or permissions: those go to the client.
- **Intended vs defect:** intended → the requirement and its cases describe it; defect → a known defect in section 8.
- **Review per section:** after each section, what it now says in three lines at most, and one yes/no question.
- **Pause** at any moment: the file is saved, the module stays `grilling`, the pending questions stay in section 9.

### 5.3 Priority: the smoke budget

When the cases are settled, **set the module's `High` cases yourself, without asking**, and tell the person in one line which ones and how much the whole product's Manual High already adds up to; one changes only if the person says so. `High` only on the criteria of data model §4.18, within the product's smoke budget (`smoke_limit`).

### 5.4 Existing tests

Write the module's rows in `specs/_tests.yaml` (data model §4.17), from the `spec-drafter`'s `existing_tests`: each existing test that touches the module, its class (`one-case` · `several-cases` · `no-case` · `technical` · `obsolete` · `journey`), its cases and the action (`link` by default: the test keeps its name). Nothing is linked or renamed here: the `setup` skill does it once the owner approves the rows (`approved`).

### 5.5 Closing the module

When the grill is done: **read [closing.md](closing.md) and follow it.** It runs the `spec-verifier` once, applies its verdicts and checks every closing condition; a module never closes with a `refuted` item open. Report the verifier in one line (`Verifier: 38 confirmed · 2 corrected · 1 to the grill`), one line per correction, and the closed module in one line: `DOC closed: 12 req · 41 cases (30 Automated · 11 Manual · 6 High) · 4 Ask: client · commit a1b2c3d`, then the next module.

---

## 6. Phase 4 · completeness, and the client's answers

When every module of the inventory is closed, and again when the client's answers come back: **read [completeness.md](completeness.md) and follow it.** The client questionnaire is for the owner to send; Claude never sends it.

---

## 7. Sync mode: when the code changed outside the process

When every module is closed, or before `propose` writes a delta on a module: **read [sync.md](sync.md) and follow it.** It re-extracts the map, reports the drift per module, re-verifies each flagged requirement, updates parameters and contracts, runs the `spec-verifier` on what changed and summarises for the owner what was delivered outside the process.

---

## 8. Anti-patterns

- Writing a requirement the code does not meet, or describing what the code "should" do as if it did it.
- A configurable value stated as a constant, or a production value read from production configuration.
- Leaving out a non-functional item because the code has nothing for it, instead of asking.
- A shared payload described only in prose, with no file in `contracts/`; a third-party recording invented instead of captured.
- A statement without Evidence, or Evidence that points to a file instead of the place where the behaviour is decided.
- Asking what the code already says, or not asking whether something odd is intended.
- Several questions in one message, or answering a question yourself to keep going.
- Cases per platform, per HTTP code or per field when the visible outcome is the same.
- Every case `High`.
- Renaming tests during the inventory (that is `setup`, after approval).
- Reading the repos' code in this session to analyse the product or to write a draft: that is the `repo-analyst`'s and the `spec-drafter`'s job; this session keeps its context for the interview and opens code only to settle something specific.
- Closing a module without the `spec-verifier`, or dismissing a `refuted` verdict without reading the code it quotes.
- Sending the client questionnaire, pushing, or adding AI attribution to a commit.
