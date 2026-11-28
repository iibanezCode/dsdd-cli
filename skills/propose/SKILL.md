---
name: propose
description: Paso 1 del proceso de calidad de Batura — abrir una propose a partir de la petición del cliente y cerrarla con el equipo. Crea la carpeta de la propose en el repo de calidad, pregunta antes lo que falta (versiones objetivo, idioma), redacta un delta de spec por módulo (requisitos y casos Dado/Cuando/Entonces nuevos, modificados y eliminados), pregunta las dudas una a una con recomendación y las registra en decisions.md, trocea la propose en features y sprints, cierra plataformas con su modo, puntos de verificación y contratos, pasa la revisión interna, la congela al cerrarla y genera la propuesta HTML para el cliente. También cubre la versión inicial de un producto nuevo (con la propuesta de sus módulos) y los arreglos de bugs de producción. Aplicar cuando llega una petición nueva de un cliente, cuando arranca un producto nuevo, cuando hay que preparar o reenviar una propuesta o cuando hay que arreglar un bug de producción en un producto de Batura.
---

# propose — from the client's request to a closed, frozen propose and a proposal

**Data model** ([data-model.md](../../reference/data-model.md)): read only this skill's sections, `uv run <plugin>/scripts/show.py --model 1 2 4.1 4.3 4.4 4.5 4.18`, and another only when a step cites it (§4.11 at the closing, §4.2 for an as-built part). Skills never rely on each other's text.

**Replies** ([output.md](../../reference/output.md)): the answer first; cite IDs and `file:line`, never echo a file; one line per change; never paste script output; one question at a time; summaries of six lines or a table, ending with the next step.

**Catalog:** never read a module of `specs/` whole: `uv run <plugin>/scripts/show.py <quality repo> <PREFIX>` prints its index, then `… <ID> <ID>` only the items you need, with their file:line (`<PREFIX>:<n>` a section; `--propose <ref> <ID>` the propose's delta first).

| | |
|---|---|
| **Precondition** | The product's quality repo is cloned (§1); the modules touched have no drift (§2.0) |
| **Reads** | `product.yaml`, `specs/<PREFIX>.md`, `specs/_map.yaml`, the product's code repos (read only) |
| **Writes** | `propose/<reference>/propose.yaml`, `spec-deltas/delta_<PREFIX>.md` (one per module), `decisions.md`, `contracts/…`, `proposal.html` and its sent copies; `product.yaml` when a module or repo is new; `specs/_map.yaml` (`map.py`, §2.0) |
| **Leaves the propose** | `draft` → `closed` (frozen: from then on only `propose-review` changes it) |

**Scripts:** `<plugin>` is the plugin's root folder, two levels above this skill's directory; run scripts with `uv run <plugin>/scripts/<name>.py` (or `python3` if PyYAML is installed).

**Language:** [language.md](../../reference/language.md). Who writes what in which language is there; follow it.

---

## 0. Principles

1. **The spec is the shared piece**: specification, agreement with the client, test plan and evidence. Reference the ID; never rewrite a case elsewhere.
2. **If what the client sees changes, it goes to the client; if it must stay the same, it is internal.** Regression and internal cases never reach the proposal.
3. **A case describes behaviour, not implementation**, one case for every technology; what varies per platform is how it is verified.
4. **A case that cannot be verified is not a case.** The "Then" is observable and concrete.
5. **What is not asked gets invented.** One question at a time, never an assumption (§4).
6. **The team decides; the client does not block.** Claude proposes and finds gaps; the team decides, including `Client` decisions; the owner closes. The proposal recommends a review; nothing waits for an answer.
7. **Everything shared between repos is closed here, and then frozen**: platforms and modes, verification points, contracts, features and sprints. From the plan onwards each person works on their own repo.
8. **Document the domain where the work goes through**: only the part of a module the propose touches is written as as-built when it is missing (§2.3).

---

## 1. Open the propose

1. **Find the quality repo**: a sibling of the code repos (`<product>-quality`); the quality block of the code repo's `CLAUDE.md` gives its name and URL. If it is not cloned, say so and ask for it. `git pull` it: it lives on `develop`, with no branches, and every commit of this skill goes there; the person pushes (R80). In every code repo the propose touches that already has code, the quality block of `CLAUDE.md` must be on `develop` (`git show origin/develop:CLAUDE.md` after a fetch); if not, stop: the person merges `feature/quality-setup` into `develop` first. **Never** write specs anywhere else. No quality repo at all: `setup` comes first.
2. **Ask first what is missing**, one question at a time, before drafting:
   - **Target versions.** Read each affected repo's current version (its latest tag if it tags releases, otherwise its version file, stack annex §8), propose the next and confirm: *"backend 2.4.0 → 2.5.0?"*. `planned_versions`; `tbd` only while `draft`.
   - **Language**: `product.yaml` → `language`; if it is missing, ask and write it.
3. **Create** `propose/<yyyymmdd>-<kebab-name>/` (date = today, never renamed) with `propose.yaml` in `draft` and `requested_on`, and the client's request verbatim at the top of the first delta, before its `## <PREFIX>`.
4. **Production bugs** also open a propose, `<yyyymmdd>-fix-<name>` (§9).

---

## 2. Locate what exists

**A new product** (`product.yaml` has `modules: []` and no code): **read [new-product.md](new-product.md) and follow it instead of §2.0–§2.3.**

### 2.0 Check that the specs are up to date

Run `map.py <quality repo>` and `map.py <quality repo> --check --ref <repo>=<branch>` for the branch the work starts from (normally `develop`). Entry points without module, or a requirement's symbol gone, mean the code changed outside the process: run `specs` in sync mode on those modules first. An entry that says it **arrived in a release** came through the process (its plan forgot its `### Entry points`): `specs` assigns it, no sync needed. Report `Specs up to date`, or one line per module with drift.

### 2.1 Read the specs of the modules the request touches

From each module's index, print the requirements and cases the request may touch and show them as one table (ID · title · classification): **Modified** (behaviour changes, to the client) · **Removed** (ceases to exist, to the client) · **Regression candidate** (must stay the same; the plan lists it). A design decision with `Source: assumed` that the propose changes or depends on is confirmed with the owner first (§4).

### 2.2 Check the open proposes

Other open proposes may change the same items: `show.py <quality repo> --propose <ref> <PREFIX>` for each. One line per shared case (`INC-011 is also changed by <ref>`); the owner decides the order.

### 2.3 Module or part without spec

When the request modifies behaviour with no spec yet, write how it is today first, as **as-built** (data model §4.2, *Current behaviour*, and §4.18, the rules of the `specs` skill): only the part the request modifies (if the whole module lacks a spec, recommend running `specs` on it), confirmed by the owner against the real behaviour (staging or the app), not only the code, and committed on its own before the deltas.

---

## 3. Draft the deltas

One file per module touched, `spec-deltas/delta_<PREFIX>.md`, data model §4.4: **every item says `Delta: new · modified · removed`**, a modified one carries only the fields that change (a patch), and a known defect is a `###` item (a case, `####`). Tell it in one line (`Deltas: INC · NOTIF · 2 new req · 7 new cases · 3 modified · 1 removed · 4 questions`) and ask the first question.

### 3.1 Requirements

- `<PREFIX>-R<NN>`, a rule of the module. **Statement**: one sentence, client's language, observable, no technical terms (the heading of its cases in the proposal and the report); exact texts and times go to cases or parameters. A non-functional one carries `Kind: Non-functional`. No Detail: the plan reads the code.
- Prefer adding cases to an existing requirement over near-duplicate requirements.

### 3.2 Cases

- **New:** at least one success case, the expected errors the request implies, the edge cases that apply.
- **Modified** and **removed**: as data model §4.4 says: only the fields that change, plus `Change`; "Today" is read from the catalog, never copied. **Fixing a known defect** is the full case with the defect's ID under its requirement (it replaces it whole); a defect seen and not fixed may be added as a new known defect.
- **Parameters, domain concepts:** a value the propose makes configurable, or changes, is a `### <PREFIX>-P<NN>` item; a new concept of the module goes in `### Domain concepts` (data model §4.4).
- **Modify or replace:** same purpose, different detail (lock 15 → 30 min): modified, same ID. The behaviour ceases or changes purpose: remove the old case and create a new ID.
- **Writing rules and edge-case categories:** **read [writing-rules.md](writing-rules.md) before drafting the first case**, and apply them to every case.

### 3.3 IDs

- Formats and reservation: data model §2. A new module gets a short, stable prefix (it ends up in test names) and is added to `product.yaml`.
- Reserve each ID when drafting it: the module's index prints the next free one of each kind.

### 3.4 Platforms, modes, verification points and contracts

Closed here with the team:

- **`Verification`:** every platform where the case applies, each with its **mode** (`Backend: Automated · Android: Manual`), from `Backend` · `Web` · `iOS` · `Android` · `Infra`; a hybrid app counts as the platform it runs on. Automated when a test of that repo can check the whole case; Manual when it needs real hardware or a person. Recommend each mode with its reason; the team decides. A plan that later cannot automate one records a finding, never changes it.
- **`Verification points`** (internal): for a case crossing repos, what each platform proves; for a hybrid, which platforms a web test covers and what stays manual (push, permissions, Bluetooth, background, camera).
- **`Contract`** (internal): when two repos must say exactly the same thing and no contract exists (REST has its OpenAPI), name the file, producer, consumers and fields; at closing write its **example JSON** in `contracts/` (§4.11), real field names and realistic values.
- **Priority:** `High` only on the criteria of data model §4.18.

---

## 4. Open questions, one at a time

- Every behaviour the request does not define and the code or specs do not settle is an **open question**: a row of `decisions.md` (`D<n>`, question, what it affects, empty decision).
- **One question at a time, with your recommendation and its reason**, then wait. Use the structured-question mechanism if available. Never answer one yourself to keep going.
- When answered, write the decision, its **type** (`Client`: something the client could want a say in; `Internal`: the rest) and who decided, rewrite the affected cases and confirm in one line: `D3 (Client): 5 photos at most → INC-026`.
- Purely technical decisions of one repo belong to that repo's plan, not here.
- **Defects seen in the code** while drafting, outside the request: never a case by themselves. Ask the team in the same way and record each as an `Internal` row (fixed by a case of a feature, or not addressed and why): `D4 (Internal): sensors without zone unchecked → not addressed`.

---

## 5. Features and sprints

When the cases are drafted and no question is open, split the propose: **read [features.md](features.md) and follow it.** A propose that fits one feature (a bug, a small request) is `T01` in `S1`, with no split and no question about sprints.

---

## 6. Internal review and closing

### 6.1 Internal review

Claude goes through the deltas before closing and reports only what fails, one line each, or `Review: nothing to fix`:

- [ ] Every case follows the writing rules, and every "Then" is observable?
- [ ] An obvious expected error or edge case missing?
- [ ] Modified cases with a "Today" confirmed against the real behaviour?
- [ ] A case describing implementation instead of behaviour?
- [ ] Every case with its platforms and their modes, and its `Feature`; cross-repo cases with verification points and, where needed, a contract?
- [ ] Every feature with its cases, coherent, and dependencies that respect the sprints?
- [ ] A decision in `decisions.md` still empty?

### 6.2 Closing

The **owner** closes when the review is clean and no decision is open:

1. Write the example JSON of every contract of the deltas in `contracts/` (data model §4.11: `show.py --model 4.11`).
2. Set `propose.yaml` to `closed` with `closed.date` and `closed.by` (the other conditions of closing: data model §4.3).
3. Run `validate.py <quality repo>` and fix what it reports, except `needs closed.commit`: step 4 writes it.
4. **Commit the content** in the quality repo (Conventional Commits), then write its full SHA in `closed.commit` and commit that field alone (data model §4.3).
5. Report: `<reference> closed: 3 features · 2 sprints · 9 cases · 3 contracts · commit <sha7>`, and the **freeze** (data model §4.3): from now on it changes only through `propose-review`, launched by hand by the team.
6. Next step: the person pushes the quality repo's `develop`; then `plan` in each repo, **in a new session** (`status.py <quality repo> --next <repo>` picks the feature; each repo works on its branch `feature/<reference>`).

The requirements and cases reach the catalog only when the release is delivered.

---

## 7. The proposal

- **Generate it** with `proposal.py <quality repo> <reference>`: `proposal.html` from the deltas and the catalog; never write or edit the HTML by hand. One line: `proposal.html: 6 new · 2 change · 1 disappears`.
- It shows behaviour only: new, changing ("Today / After the change"), disappearing, and a note recommending the client to review it. Never approval requests, decisions taken on the client's behalf, regression or internal cases, features, sprints, hours or prices.
- **Sending:** when the person confirms it was sent, run it with `--sent`: it keeps the frozen copy `proposal-<yyyymmdd>.html` in `proposals_sent`. A sent copy is never modified.

---

## 8. After closing

Changes to a closed propose and client comments never block and never go through this skill: they are decided in a `propose-review` (`/batura-quality:propose-review`). Say so and stop.

---

## 9. Production bugs

1. Label the bug in its task: `bug-with-case` (a case should have caught it: not executed, a test that checks something else, or an ambiguous case) or `bug-without-case`, plus `regression` if it used to work.
2. Open `<yyyymmdd>-fix-<name>`: one feature `T01` in `S1`, whose delta adds the case that would have caught it or corrects the ambiguous one. Same steps; the case joins the regression suite on delivery.

---

## 10. Anti-patterns

- Cases written from an implementation already done, with technical detail, a non-observable "Then", or one per technology.
- Answering an open question yourself; "to be defined" in a case.
- Reusing an ID, or deleting a case instead of removing it through the delta.
- Leaving platforms, modes, verification points or contracts for the plans to agree.
- Features cut by repo or by layer instead of by a coherent piece of behaviour; a dependency on a later sprint.
- Editing a closed propose here instead of in a `propose-review`.
- Editing the proposal HTML by hand, overwriting a sent one, or waiting for the client's approval to close.
