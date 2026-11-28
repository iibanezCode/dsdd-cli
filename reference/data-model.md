# Quality process — data model

> **Status:** version 1 of the model (schema 1), accepted 2026-10-31; spec format and the `specs` files (R31–R34) added 2026-11-01; propose, features and sprints (R69–R73) since batura-quality 0.6.0, 2026-11-18; branches and the plan's `### Evidence` (R80, R81), 2026-11-23; format 2 of the specs, the delta as a patch, the map after the merge, regression by impact and the team's language (R82–R88), 2026-11-24. A propose started with 0.5.x keeps the 0.5.x model until it is delivered.
> **Rationale:** decision codes in brackets (R18, Q15…) point to the design notes of the quality process (`docs/quality-plugin-design-notes.md` in the `claude-mds` repo), where each decision is explained. They are background only: this document is complete on its own.
> **Purpose:** the single contract between the skills of the quality plugin. Every skill says which files and fields it reads and which it writes, **by referring to this document**, never to another skill's sections. The scripts validate files against it.
> **Reading it:** nobody reads this file whole. Each skill names the sections it uses and prints only those with `uv run <plugin>/scripts/show.py --model <section> …` (`--list` shows them with their size).

---

## 1. Rules of the model

1. **Files are the interface.** A skill knows nothing about another skill. It knows that a file exists, its fields and its status values. If two skills need the same fact, it lives in one file and both read it.
2. **One fact, one place.** A value is written in a single file; anything else that needs it reads it or derives it. Examples: planned versions only in `propose.yaml`; delivered versions only in `release.yaml`; the state of a feature is derived from its plans, never written (§5).
3. **Structured where something is computed or checked, Markdown where people read.** YAML for status, versions, numbers and results. Markdown for specs, decisions, findings and plans, with a fixed shape (headings, field labels, ID formats) so scripts can parse them.
4. **Generated files are never edited by hand.** `proposal.html`, `coverage.yaml`, `manual-script.md`, `quality-report.html` and `specs/_client-questions.md` are generated from the model. A generated file that has been sent to the client is frozen: the proposal is kept as a dated copy (§4.3), the report is generated once per release.
5. **Every YAML file starts with `schema: 1`.** Keys never use YAML 1.1 boolean words (`on`, `off`, `yes`, `no`, `y`, `n`): PyYAML reads them as `true`/`false`. Dates go in `date`.
   A change of shape bumps the number, and the scripts say which version they support.
6. **Labels in English, each text in the language of who reads it (R86):** the client's (`language`) for what the client sees, the team's (`team_language`) for what only the team reads. What goes in which: [language.md](language.md).

---

## 2. Identifiers

| Identifier | Format | Example | Rules |
|---|---|---|---|
| Product | kebab-case | `incidencias` | Prefix of the quality repo |
| Repo | the repo's own name | `incidencias-backend` | Listed in `product.yaml` |
| Module prefix | `[A-Z][A-Z0-9]*` | `SENS`, `LOGIN` | ASCII only (it ends up in test method names); listed in `product.yaml` |
| Requirement ID | `<PREFIX>-R<NN>` | `SENS-R03` | Two digits, sequential per module, **never reused**; cited by plans, decisions, findings and PRs, never by tests |
| Case ID | `<PREFIX>-<NNN>` | `SENS-012` | Three digits, sequential per module, **never reused**; the unit tests, results and the report cite |
| Design decision ID | `<PREFIX>-D<NN>` | `SENS-D02` | Two digits, sequential per module, never reused; the why of a module's behaviour (§4.2) |
| Open question ID | `<PREFIX>-Q<NN>` | `SENS-Q04` | Two digits, sequential per module, never reused; numbers the client questionnaire (§4.16) |
| Parameter ID | `<PREFIX>-P<NN>` | `SENS-P02` | Two digits, sequential per module, never reused; a value that changes without a release (§4.2) |
| Known defect ID | `<PREFIX>-<NNN>` | `SENS-030` | Numbered with the cases: fixed, it becomes a case with the same ID (§4.18) |
| Case ID in a test name | `<PREFIX>_<NNN>` or `<PREFIX>-<NNN>` at the start of the name; **one ID per test** (R23). An existing test may keep its name and be linked instead (§4.17) | `test_SENS_012_emitsPush` | Readers normalise `_` → `-`; regex `(?<![A-Za-z0-9])([A-Z][A-Z0-9]*)[-_](\d{3})(?![0-9])` (not `\b`: `_` is a word character, so `\b` misses `test_NOTIF_001_…`) |
| Propose reference | `<yyyymmdd>-<kebab-name>` | `20261103-alertas-sensores` | Date = date the propose (the client's request) was opened; never renamed |
| Feature ID | `T<NN>` | `T03` | A unit of work of a propose (§4.3). Two digits, sequential **within a propose**, never reused; outside its propose, `<reference>/T03` |
| Sprint ID | `S<n>` | `S2` | Sequential within a propose; internal, never shown to the client |
| Release ID | `<yyyymmdd>` | `20261215` | Planned delivery date; renamed if the date moves before delivery |
| Propose decision | `D<n>` | `D3` | Sequential **within a propose** (`decisions.md`, §4.5); not a module's design decision (`<PREFIX>-D<NN>`, in its spec) nor a repo's technical one (`T<NN>-D<n>`) |
| Finding | `T<NN>-F<n>` | `T03-F1` | In a code repo's `_findings.md` (§4.7): the feature where it appeared plus a number of its own, so two branches never number alike; outside the repo, `<repo>:T03-F1` |
| Technical decision | `T<NN>-D<n>` | `T01-D2` | In a code repo's `_decisions.md` (§4.7), numbered like findings |
| Phase | `<n>` | `2` | Sequential **within a plan** (one plan per feature and repo) |
| Platform | `Backend` · `Web` · `iOS` · `Android` · `Infra` | | Closed list. A hybrid counts as the platform it runs on; `Infra` is the platform of infrastructure repos (compose, nginx, pipelines) |
| Verification mode | `Manual` · `Automated` | | No third mode: what is not automated is Manual (R30, SP6) |
| Map entry ID | `<repo>:<key>` | `ausolan-backend:GET /api/v1/wastes` | Stable key by kind (§4.15); never a line number |

**Reserving IDs.** A new item gets its ID when it is drafted in its module's delta (`spec-deltas/delta_<PREFIX>.md`), taking the highest ID of its kind in the module + 1: the spec's body, its sections 10 (obsolete) and 11 (History) **and every propose**, whatever its status (R82), and the `spec-delta.md` of every 0.5.x `feature/<ref>/` still in the repo. The module's index, `show.py <quality repo> <PREFIX>`, prints the next free one of each kind. The validation script reports duplicates between open proposes. After closing, only `propose-review` adds IDs (internal cases come as findings, never written by a plan), so two people never reserve the same one.

---

## 3. Where each file lives

```
<product>-quality/                          # one per product; source of truth
├── product.yaml                            # §4.1
├── specs/
│   ├── <PREFIX>.md                         # §4.2 — catalog: what the product does today
│   ├── _map.yaml                           # §4.15 — every entry point of every repo, its module and requirements
│   ├── _client-questions.md                # §4.16 — generated: open questions for the client, to be sent by the owner
│   └── _tests.yaml                         # §4.17 — existing tests against cases: links, and renames to do
├── contracts/                              # §4.11 — shared contracts, written by propose
├── e2e/                                    # environment + e2e tests (stack annex "e2e"); reads ../contracts/ — absent if product.yaml names an e2e_repo
├── propose/
│   └── <reference>/
│       ├── propose.yaml                    # §4.3 — metadata, sprints and features
│       ├── spec-deltas/
│       │   └── delta_<PREFIX>.md           # §4.4 — the delta of one module (one file per module touched)
│       ├── decisions.md                    # §4.5
│       ├── findings.md                     # §4.13 — the findings of every repo, as decided by propose-review
│       ├── proposal.html                   # generated; current version, regenerated until sent
│       └── proposal-<yyyymmdd>.html        # frozen copy of each version sent
└── release/
    └── <release-id>/
        ├── release.yaml                    # §4.8
        ├── results.yaml                    # §4.9
        ├── test-results/<repo>/            # §4.10 — JUnit XML + run.yaml of every run that counts (R27)
        ├── coverage.yaml                   # §4.14 — generated: every case × platform, its status and its source (R28)
        ├── manual-script.md                # §4.14 — generated: the Manual checks, readable, for whoever tests
        └── quality-report.html             # generated

<code repo>/
├── contracts/                              # §4.12 — read-only copy of the quality repo's contracts/
├── contracts.lock                          # §4.12 — quality repo commit the copy comes from
└── docs/
    └── plans/<reference>/                  # §4.7 — one folder per propose
        ├── T01-<kebab-name>.md             # one plan per feature that touches this repo
        ├── _decisions.md                   # technical decisions shared by several features of this repo
        └── _findings.md                    # findings that appeared in this repo
```

The quality repo is cloned as a sibling of the code repos. The quality plugin's `CLAUDE.md` block in each code repo gives its name and URL.

---

## 4. Files

Each file lists **who writes it** (the stage that creates or changes it), **who reads it**, its shape and its invariants. Stage names are those of §5.

### 4.1 `product.yaml`

Written by: `setup` (creates it; asks `team_language` when it creates it, or when it runs again and the field is missing), `specs` (`modules`, `documents`), `propose` (a new module or repo; `language` if missing), `migrate_specs.py` (`spec_format`, `spec_migration`, and `team_language` if missing, R88) · Read by: every stage.

```yaml
schema: 1
product: incidencias
name: Gestión de Incidencias      # product name the client knows, used in the proposal and the report
client: <client name>
language: es                       # language of client-facing text
team_language: es                  # language of what only the team reads: plans, verification points, a parameter's Where, the History's Change (es | en, R86)
spec_format: 2                     # format of specs/ (R88); without it the scripts say "migrate first"
spec_migration:                    # in_progress only while migrate_specs.py migrates the product (§4.2)
smoke_limit: 20                    # Manual High checks per platform before status warns (R85); 20 if absent
repos:
  - name: incidencias-backend
    url: git@bitbucket.org:baturamobile/incidencias-backend.git
    stack: springboot              # stack annex: springboot | android | ios | angular | react-native | none
    platforms: [Backend]
  - name: incidencias-android
    url: ...
    stack: android
    platforms: [Android]
modules:
  - prefix: INC
    name: Incidencias
  - prefix: LOGIN
    name: Inicio de sesión
e2e: false                         # true if the product has an e2e environment (makes e2e mandatory for High cases)
e2e_repo:                          # only if the e2e lives in its own existing repo (e.g. pappstor-e2e-test); empty = e2e/ of the quality repo
documents:                         # optional: the client's requirement documents, a source of intent and questions (R65)
  - name: Especificación funcional v3
    where: docs/requisitos/especificacion-v3.pdf   # a path (never inside the quality repo) or a link
    date: 2019-05-10
```

Invariants: prefixes unique; every repo has a `stack` with an annex or `none`; `platforms` from the closed list; `team_language` is `es` or `en` (`plan` stops and asks for `setup` if it is missing; each plan still writes it in its header, §4.7); `spec_format` is `2`; `spec_migration` is empty or `in_progress`; `smoke_limit` is a positive integer.

**Repos with no product code** (compose, nginx, scripts: e.g. `ausolan-devops`) are listed with `stack: none` and `platforms: [Infra]`. They add no checks by themselves (checks come from each case's `Verification`), but a feature that lists them gets a plan there, and the release records their branch and commit. They usually do not version: their planned version may be empty (§4.3).

**Where the e2e lives.** In a new product, in the quality repo's `e2e/`. A product that already has its own e2e repo keeps it as is (it is not moved into the quality repo): `e2e_repo` names it, it is cloned as a sibling, and it is not listed in `repos` (those are the delivered code repos of `release.yaml`). Its runs go to `test-results/<e2e repo>/` like any other.

### 4.2 `specs/<PREFIX>.md` — the spec catalog (R22, R31, R82)

Written by: `deliver` (merge of the deltas, §6), `specs` (specs of **current** behaviour: the inventory, its re-runs and the migration to format 2, below) and `propose` (as-built, below). · Read by: every stage.

One spec per module, shared by every repo of the product. The catalog says **what the product does today**. Requirements and cases of a propose that is not yet delivered are in its `spec-deltas/`, never here.

**Two levels** (requirements and cases) and every item's fields: §4.18. Known defects are listed apart, in section 8.

```markdown
# DOC — Documentos y firma

> **Platforms:** Backend · Web · Android

## 1. Purpose
<what the module does for the client, in prose, client's language>

## 2. Scope
**Includes:** …
**Excludes:** … (points to other specs: `ZONE`, `NOTIF`)

## 3. Domain
- **Documento firmable** — albarán o CMR que firman en el teléfono el transportista y después el cliente
- **Estado de firma** — pendiente del transportista → pendiente del cliente → firmado

### Parameters

#### DOC-P01 · Máximo de caracteres de las observaciones
- **Where:** app constant `OBSERVATIONS_MAX_LENGTH`
- **Default:** 800
- **Production:** 800
- **Affects:** DOC-R03

## 4. Functional requirements

### DOC-R03 · Firma del cliente en dos pasos
- **Statement:** La app DEBE pedir primero las observaciones del cliente y después su firma.
- **Evidence** (internal): ausolan-frontend@2637e30 src/app/features/doc/sign.flow.ts:42 · signatureFlow.start

#### DOC-012 · Volver del paso 2 conserva las observaciones
- **Type:** Success
- **Dado** un cliente que ha escrito observaciones y está en el paso de firma
- **Cuando** pulsa "Volver"
- **Entonces** vuelve a las observaciones con el texto que había escrito
- **Verification:** Web: Manual
- **Verification points** (internal):
  - Web: the observations textarea keeps its value after going back

## 5. Non-functional requirements
<same format; cases only where the requirement is verifiable>

## 6. Design decisions

### DOC-D01 · Las observaciones solo las escribe el cliente
- **Decision:** El transportista firma sin observaciones; solo el cliente puede añadirlas.
- **Reason:** Las observaciones recogen incidencias de la entrega vistas por quien recibe.
- **Source:** client 2026-09-30
- **Affects:** DOC-R03

## 8. Known defects

### DOC-030 · La descarga falla en Android 9
- **Today:** En un teléfono con Android 9, al descargar un documento firmado la descarga falla sin ningún aviso.
- **Expected:** La app pide el permiso de almacenamiento y guarda el documento.
- **Evidence** (internal): ausolan-frontend@2637e30 src/app/features/doc/download.ts:18 · downloadPdf
- **Affects:** DOC-R05

## 9. Open questions
- **DOC-Q01** · Ask: client · ¿Un documento firmado debe poder volver a descargarse en otro dispositivo? · Affects: DOC-R05

## 10. Obsolete
- DOC-007 · Aviso por correo del documento firmado · obsolete 20261215 (20261103-alertas-sensores)

## 11. History

| Date | Source | Change | IDs |
|---|---|---|---|
| 2026-11-01 | current behaviour | inventory | * |
| 2026-12-15 | 20261215 (20261103-alertas-sensores) | 1 new · 2 modified · 1 removed | DOC-R03, DOC-012, DOC-013, DOC-007 |
| 2026-12-20 | owner | answered DOC-Q02 → DOC-D02 | DOC-Q02, DOC-D02 |
```

Grammar (what the parser relies on):

- **Header:** `# <PREFIX> — <name>`, then `> **Platforms:** …`, **mandatory** (the only place a module with no cases says what it covers); `validate` warns when it differs from its cases' `Verification`.
- **Sections** `## <n>. <name>`, numbers fixed: 1 Purpose · 2 Scope · 3 Domain · 4 Functional requirements · 5 Non-functional requirements · 6 Design decisions · 7 Contracts · 8 Known defects · 9 Open questions · 10 Obsolete · 11 History. An empty section is left out; numbers never change. **Section 7 is never written**: `show.py <quality repo> <PREFIX>:7` generates it from the module's map entries (§4.15) and its cases' `Contract` lines.
- **Section 3 · Domain:** concepts and states in the client's language, one line each, `- **<Name>** — <meaning>`; no tables, fields or routes (that is in the code). Below them, `### Parameters` for values that change without a release (R42).
- **Parameter:** `#### <PREFIX>-P<NN> · <name>` under `### Parameters`; fields `Where` (internal: where it is read), `Default`, `Production` (asked, never read from production; `Ask: client` is a question for the client, §4.16, unless it cites an open one: `Ask: client (DOC-Q04)`) and `Affects` (requirement, case or decision IDs of any module). A parameter read by several modules lives in one (or `GEN`).
- **Requirements, cases and known defects** (sections 4, 5 and 8): §4.18.
- **Design decision:** one `### <PREFIX>-D<NN> · <title>` heading in section 6; fields `Decision` and `Reason` (client's language), `Source` (`Figma` · `code` · `owner <date>` · `client <date>` · `meeting <date>` · `doc <name § section>` · `assumed <date>`: current behaviour kept although nobody knows whether it was intended, R66) and `Affects` (requirement and case IDs). Created only when the why is not obvious or comes from outside (SP4).
- **Open question:** one line `- **<PREFIX>-Q<NN>** · Ask: owner|client · <question> · Affects: <IDs>` in section 9. Answered, it is removed, the answer goes into the spec (often a design decision, `Source: owner|client <date>`) and a History row `answered <PREFIX>-Q<NN> → <where>` keeps its ID. A spec of current behaviour may keep `Ask: client` questions open; never `Ask: owner` ones once its module is closed (SP5).
- **Obsolete:** a removed item becomes one line in section 10, `- <ID> · <title> · obsolete <release-id> (<reference>)`, and keeps its ID.
- **History:** one table, `Date · Source · Change · IDs`, one row per merge, sync, migration or owner's change; `Source` `<release-id> (<reference>)` · `current behaviour` · `sync` · `owner`; `Change` says what and why; `IDs`, what it touches (`*` for an inventory or a migration). Items have no `History` of their own.
- **IDs:** §2; a case keeps its ID when it moves to another requirement.

**Format 2 (R82, R88)**, declared by `spec_format: 2` in `product.yaml`; the scripts refuse a catalog without it ("migrate first": `specs` migrates it with `migrate_specs.py`). While `spec_migration: in_progress`, `Detail` and a written section 7 are accepted until `migrate_specs.py --finish <PREFIX>` removes them.

**Current behaviour (as-built).** A spec of behaviour that already exists is true today: it goes straight into the catalog with a History row `current behaviour`, one commit per module, each `Evidence` with the sha of its baseline. What cannot be confirmed is an open question; what is wrong today, a known defect. This is what the `specs` skill writes (inventory and re-runs) and what `propose` writes for the part of a module a propose touches when it has no spec yet.

### 4.3 `propose/<reference>/propose.yaml`

Written by: `propose` (creates it, splits it into features and sprints, closes it, records proposals sent), `propose-review` (features added, `reviews`), `deliver` (marks it delivered). · Read by: every stage, `status`.

A **propose** is one request of the client, delivered whole (one release, one proposal, one merge). Inside it, **features** (`T01`, `T02`…) are the units of work, each planned and implemented on its own in every repo it touches, and **sprints** (`S1`, `S2`…) group them into versions QA can test by hand along the way. Sprints are internal: nothing QA tests in a sprint is recorded, and the proposal shows neither features nor sprints (R69).

```yaml
schema: 1
reference: 20261103-alertas-sensores
title: Alertas de sensores fuera de zona   # client's language
summary: >                                  # two to four sentences for the client: what changes (proposal, report)
  El usuario recibirá un aviso en la app cuando un sensor salga de la zona que tiene asignada.
requested_on: 2026-10-30                    # date of the client's request
status: closed                              # draft | closed | delivered | cancelled
closed:
  date: 2026-11-05
  by: <owner>
  commit: 3f9c2a1…                          # quality repo commit holding the closed content (R72)
reviews:                                    # one entry per propose-review, written by it
  - date: 2026-11-20
    by: <owner>
    commit: 8be41d0…                        # quality repo commit holding the reviewed content
    findings: [incidencias-backend:T01-F1, incidencias-android:T02-F1]
proposals_sent:                             # one entry per version sent; each file is a frozen copy
  - date: 2026-11-05
    file: proposal-20261105.html
planned_versions:                           # planned; delivered versions live in release.yaml
  incidencias-backend: 2.5.0
  incidencias-android: tbd                  # "tbd" allowed only while status is draft
  incidencias-devops:                       # empty allowed for repos with stack: none (they usually do not version)
sprints:
  - id: S1
    name: Aviso básico
  - id: S2
    name: Zonas por cliente
features:
  - id: T01
    name: sensor-zone                       # kebab-case; names the plans (§4.7)
    description: Asignar una zona al dar de alta un sensor y guardarla   # one or two sentences, internal
    sprint: S1
    repos: [incidencias-backend, incidencias-android]
  - id: T02
    name: out-of-zone-alert
    description: Detectar la salida de zona y enviar el aviso push
    sprint: S1
    repos: [incidencias-backend, incidencias-android]
    depends_on: [T01]                       # needs that feature's code in the same repo (R70)
  - id: T03
    name: zones-per-client
    description: Zonas distintas por cliente
    sprint: S2
    repos: [incidencias-backend]
    depends_on: [T01]
delivered:                                  # written by deliver when the release is delivered
  date:
  release:
client_comments:
  - date: 2026-11-08
    summary: Pide que el aviso incluya el nombre de la zona
    handled_as: D4                          # decision in decisions.md, or the finding a propose-review decided
```

Invariants:

- `status: closed` requires `closed.date`, `closed.by`, `closed.commit`, no `tbd` in `planned_versions`, **no open decision** in `decisions.md` (§4.5), at least one sprint and one feature, every case of the deltas assigned to a feature that exists (§4.4), every feature with at least one case (except the skeleton feature of a new product, which has none: a warning), and the mode of every platform in every case's `Verification` (§4.2).
- **Features:** IDs `T<NN>`, sequential, never reused or removed once the propose is closed; `sprint` is one of `sprints`; `repos` from `product.yaml`; `depends_on` names features of the same propose, with no cycles and never one of a later sprint. A dependency only blocks inside a repo: if the feature it names does not touch a repo, nothing waits for it there (R70).
- **Size:** a feature is a coherent part of the implementation, about one card of a kanban board; about 5 phases per repo is a guide, and a bigger one is not a problem. A propose that fits one feature (a bug, a small request) is `T01` in `S1`, with nothing else to split.
- **Freeze (R72):** once `closed`, requirements, cases, contracts, features and sprints change only through `propose-review`. `validate` checks that since the last of `closed.commit` and `reviews[].commit`, only `Evidence` lines changed in `spec-deltas/`, and `features` and `sprints` did not change. Since a commit cannot name itself, `propose` and `propose-review` commit the content first and then record its SHA in a second commit that touches only this field.
- `delivered` is set only by `deliver`.
- The propose's release is not stored here: it is the release whose `release.yaml` lists the propose.
- Every file in `proposals_sent` exists in the propose folder and is never modified.
- The state of each feature in each repo is **not** stored here: it is derived from the plans (§5).

### 4.4 `propose/<reference>/spec-deltas/delta_<PREFIX>.md` — the deltas

Written by: `propose` (draft and closing, including platforms, modes, verification points and contracts, R19, R72); `propose-review` (the changes decided on findings: internal cases, spec changes, client comments); `deliver` (only the `Evidence` of new and modified requirements, copied by `merge.py` from the plans' `### Evidence` blocks at the closing, R81). · Read by: `plan` (only the cases of its feature, through `show.py --propose <ref> T<NN>`), `deliver`, the proposal generator. The grammar of requirements, cases and known defects is §4.18.

One file per module the propose touches, named after its prefix; the scripts read them together as the propose's delta.

```markdown
# Spec delta · 20261103-alertas-sensores · SENS

## SENS

### SENS-R03 · Aviso cuando un sensor sale de su zona
- **Delta:** new
<the full requirement, and under it its new cases, each with Delta: new and Feature>

### SENS-R01 · Alta de sensores
- **Delta:** modified
- **Change:** ahora el alta permite asignar una zona
- **Statement:** El alta de un sensor DEBE permitir asignarle una zona.

#### SENS-004 · Alta de sensor
- **Delta:** modified
- **Feature:** T01
- **Change:** ahora se puede asignar una zona al dar de alta el sensor
- **Entonces** el sensor queda dado de alta con la zona elegida

#### SENS-007 · Aviso por correo de sensor desconectado
- **Delta:** removed
- **Feature:** T02
- **Reason:** sustituido por el aviso en la app (SENS-012)

### SENS-031 · Las lecturas repetidas avisan dos veces
- **Delta:** new
<a known defect: Today, Expected, Evidence, Affects>

### SENS-P02 · Minutos entre avisos repetidos
- **Delta:** new
<a parameter: Where, Default, Production, Affects>

### Domain concepts
- **Zona** — área del mapa asignada a un sensor
```

Rules:

- One file per module, `delta_<PREFIX>.md`, with exactly one `## <PREFIX>` section, the module of its name.
- **Every item carries `Delta: new · modified · removed`** (R83). The kind comes from the ID (`R`, `D`, `P`, case); a case-shaped ID is a case under `####` and a known defect under `###`. Headings with no ID other than `### Purpose`, `### Scope` and `### Domain concepts` only group for the reader.
- **A module new to the product** starts with `### Purpose` and `### Scope` (client's language); the merge writes them as sections 1 and 2 of its new spec.
- **New** items are written whole (a requirement with `Kind: Non-functional` if it goes to section 5, and its new cases under it). **Modified** ones carry `Change` (client's language) and **only the fields that change**: a field not written does not change, a list (`Evidence`, `Verification points`, `Contract`) is replaced whole and each Given/When/Then line is a field of its own, `(removed)` deletes one, `Priority: Normal` takes a case back to the default. **Removed** ones carry `Reason`. `show.py --propose`, the proposal and the matrix read the version that results; the merge writes it (§6).
- **Cases:** a case under the `###` of a requirement belongs to it; elsewhere it carries `Requirement:`.
- **A known defect that the propose fixes** is written as the full case with the same ID, `Delta: modified`, under its requirement: it replaces the defect whole (§4.18).
- **Domain concepts** are merged by name; `- **<Name>** — (removed)` deletes one.
- **Features (R69):** every new, modified or removed case, and every removed requirement, carries `Feature: T<NN>`, one feature of `propose.yaml`. A case belongs to exactly one feature, and a feature has as many cases as it needs (a read endpoint with its success and its error cases is one feature, one plan); a requirement may be split across several (its cases in different features). Design decisions, parameters and known defects are not assigned.
- `Origin: internal` marks a case the client did not ask for (added by `propose-review` from an `internal-case` finding), which is not shown in a proposal already sent.
- "Today" in the proposal is read from the catalog, and from a known defect's `Today`; the delta does not copy it.
- **Evidence (R81):** a plan never writes in the quality repo. When a feature is implemented, its plan ends with a `### Evidence` block (§4.7), one line per new or modified requirement it implements in that repo. At the closing of `deliver`, `merge.py` reads those blocks from the plans at the recorded commit of each repo (`git show`) and writes them into the delta before merging: the lines of every plan of a requirement, without repeating a symbol. A requirement that already has `Evidence` in the delta keeps it as written (the owner's choice, or a line proposed by hand at the closing for one no plan gave). More than three lines for one requirement, or none, and `merge.py` refuses and says which: the owner picks at most three, or the closing proposes the missing one, and it is written in the delta. In the delta the lines carry no sha; the merge adds it (§4.18). While testing, `validate` and `status` warn of a requirement no plan gives `Evidence` to.
- **Frozen after closing:** §4.3 (R72).
- **Open questions** are rows without a decision in `decisions.md` (§4.5), with the requirements or cases they affect.
- Regression cases (existing cases that must keep working) are **not** in the delta: they are listed per phase in each plan.

### 4.5 `propose/<reference>/decisions.md`

Written by: `propose`, `propose-review`. · Read by: everyone.

```markdown
# Decisions · 20261103-alertas-sensores

| # | Question | Decision | Type | Affects | Who | Date |
|---|----------|----------|------|---------|-----|------|
| D1 | How long out of zone before alerting? | 2 consecutive readings | Client | SENS-012 | <owner> | 2026-11-03 |
| D2 | Store the readings that triggered the alert? | Yes, last 10 per sensor | Internal | T02 | <owner> | 2026-11-03 |
| D3 | Alert the supervisor too? | — | Client | SENS-012 | | |
| D4 | Sensors with no zone are never checked (defect seen in the code) | Fixed by SENS-014 in T02 | Internal | SENS-014 | <owner> | 2026-11-04 |
```

- Type `Client` · `Internal`. `Affects`: requirement IDs, case IDs or features.
- A row with an empty decision is an **open question**. A propose cannot be closed while any remains.
- **Defects seen in the code while writing the deltas** are decided in the propose meeting and recorded here (`Internal`): fixed by a case of a feature, or not addressed and why (R71). Technical decisions of a single repo are not here: they go to the repo's `_decisions.md` or to the feature's plan (§4.7).

### 4.6 Estimates (removed)

No estimates since 0.5.0; the number stays so §4.7 onwards keep theirs.

### 4.7 `docs/plans/<reference>/` (code repo)

Written by: `plan`. · Read by: `status` (§5), `findings` (from every remote branch), `merge.py` (the `### Evidence` blocks, at the recorded commit of the release), `plan` of the other features (only `_decisions.md` and `_findings.md`), the person implementing.

One folder per propose in each code repo it touches, with **one plan per feature** that lists the repo, and two files shared by the features of this repo. A plan never reads another feature's plan (R70, R71).

**The propose's branch (R80).** In each code repo, one branch per propose, `feature/<reference>` (`feature/20261103-alertas-sensores`), created from `develop` by the first step of `plan`, holds all its features: the contracts copy, the plans, `_decisions.md`, `_findings.md`, the code and every `Implemented on`. In practice one person per repo and propose. No commit of `plan` goes to another branch. The skill never pushes: the person pushes the branch at its milestones (a plan started, a blocking finding, a plan `Closed`, `Implemented on`), and merges it into `develop` (`--no-ff`, no pull request) when a sprint is closed in the repo (§5); QA tests the sprint on `develop`.

**`T<NN>-<name>.md` — the plan of one feature.** The name is the feature's ID and its `name` in `propose.yaml` (`T02-out-of-zone-alert.md`). Free Markdown for the content, with these **fixed parts** so `status` can read it:

```markdown
# Plan · 20261103-alertas-sensores/T02 · incidencias-backend

**Propose:** 20261103-alertas-sensores · **Feature:** T02 · **Language:** es

## Plan status

**Plan:** Stage A in progress | Closed on <yyyy-mm-dd> at <commit>
**Implemented on** 2026-11-14

| Phase | Stage A (skeleton + decisions) | Stage B (detail) | Verified against code on |
|-------|--------------------------------|------------------|--------------------------|
| 1 — Persisted data | Done | Detailed | 2026-11-06 |

## Phase 1 — Persisted data
- Current state: `src/main/kotlin/…/Sensor.kt:12-30` · `Sensor` (entity, no zone)
- `src/main/kotlin/…/Sensor.kt:24` · add `zoneId: UUID?` mapped to `zone_id`
- New `src/main/resources/db/migration/V14__sensor_zone.sql` (literal, migrations and contracts only):
  ALTER TABLE sensor ADD COLUMN zone_id uuid NULL REFERENCES zone(id);
### Cases
- **Implements:** SENS-012, SENS-013
- **Regression:** SENS-001, SENS-004
### Tests
- `test_SENS_012_emitsOutOfZonePush` — asserts ...
### Manual checklist
- SENS-012 (Android)

### Evidence
- SENS-R03: incidencias-backend src/main/kotlin/…/ZoneCheckJob.kt:41 · ZoneCheckJob.check

### Entry points
- job ZoneCheckJob.check → SENS-R03
```

- Plan status values as above; phase Stage A `Pending` · `Done`; Stage B `Pending` · `In progress` · `Detailed`.
- `Closed` only when every phase is `Detailed` (definition in the `plan` skill); the line records the repo commit the plan was verified against (R70: before implementing, only the phases touched by what `develop` brought since that commit are verified again; the procedure is in the `plan` skill, `implementation.md`).
- **Light format of a phase (R81):** the current state is `<path>:<lines>` and the symbol (read in the code, never copied); each change is one line, `<path>:<lines> · what changes`; only migrations and contracts go literal; a new file is a skeleton with its signatures.
- `Implements` lists only cases of this feature (`Feature:` in the delta).
- **`Implemented on <yyyy-mm-dd>`** is written when the implementation of the feature ends, in the same commit as the `### Evidence` block, on `feature/<reference>`. It is the only mark of a finished feature; until then the line is absent.
- **`### Evidence`** (R81), the last section of the plan, written with `Implemented on`: one line per new or modified requirement the feature implements in this repo, `- <PREFIX>-R<NN>: <repo> <path>:<line> · <symbol>` (§4.18), the line relative to the commit of `Implemented on`. A requirement split across features has one line in each plan. Nothing is written in the quality repo: the closing of `deliver` copies these blocks into the delta (§4.4).
- **`### Entry points`** (R84), right after `### Evidence` and written with it: one line per entry point of this repo that the feature creates or changes, `- <map key> → <PREFIX>-R<NN>[, …]` (keys of §4.15). At the closing of `deliver`, `merge.py` applies them to `_map.yaml` (§6). The `plan-verifier` does not check them: the plan is already `Closed` when they are written.

**`_decisions.md` — technical decisions shared by several features of this repo** (R70). Stage A of every feature reads it before auditing; what affects more than one feature is written here, what affects only one stays in its plan. Date and author come from `git log`.

```markdown
# Technical decisions · 20261103-alertas-sensores · incidencias-backend

| # | Decision | Reason | Affects |
|---|----------|--------|---------|
| T01-D1 | Zones stored as PostGIS polygons | T02 and T03 query by point-in-zone | T01, T02, T03 |
```

**`_findings.md` — findings that appeared in this repo** (R71). Each plan adds the findings it meets; nobody decides them here: `propose-review` does (§4.13). Date and author come from `git log`.

```markdown
# Findings · 20261103-alertas-sensores · incidencias-backend

| # | Type | Blocks | Finding | Where |
|---|------|--------|---------|-------|
| T01-F1 | defect | no | Sensors with no zone are never checked | src/main/kotlin/…/SensorJob.kt:48 |
| T02-F1 | spec-change | yes | SENS-012 cannot tell "out of zone" from "no signal": the reading has no GPS fix | src/main/kotlin/…/Reading.kt:22 |
| T02-F2 | internal-case | no | Two readings at the same second: alert once | src/main/kotlin/…/AlertService.kt:61 |
```

- Types: `defect` (seen in the code, outside the propose) · `internal-case` (a case the client did not ask for, found while planning) · `spec-change` (the spec cannot be implemented as written, or a case is wrong: what the `plan` skill calls a spec change) · `not-automatable` (a check closed as `Automated` that cannot be). Client comments that arrive after closing are recorded the same way, as `spec-change`.
- `Blocks`: `yes` when the feature cannot go on without a decision; a blocking finding is the usual reason for a `propose-review` halfway through a sprint.
- Rows are never removed or renumbered; the decision lives in the quality repo's `findings.md`.

### 4.8 `release/<release-id>/release.yaml`

Written by: `deliver` (creates it when the delivery is planned: proposes, versions, branches and commits; updates commits if a branch moves; `regression_skip` and `removed` on the owner's word; `forced` through `merge.py --force`; marks it delivered). · Read by: `coverage`, `report`, `status`, `merge`.

```yaml
schema: 1
release: 20261215
status: planned                            # planned | delivered
delivered_on:
environment: staging                       # where the manual results were taken
proposes: [20261103-alertas-sensores, 20261110-fotos-incidencia]
repos:
  incidencias-backend:
    version: 2.5.0
    branch: develop                        # the branch delivered: develop in every repo (R80); never inferred from tags (R25)
    commit: 5fd48b7…                       # exact commit tested and delivered
    automated_results: local               # local (the norm, R35) | pipeline (only if one already kept the XML of this exact commit)
    pipeline_run:                          # URL, only for automated_results: pipeline
  incidencias-android:
    version: 3.2.0
    branch: develop
    commit: 2637e30…
    automated_results: local
regression_skip:                           # optional (R79): modules whose regression the owner leaves out
  - module: LOGIN
    reason: untouched since 20261101, tested then
    decided_by: <owner>
removed:                                   # optional (R79): proposes taken out of this release
  - propose: 20261120-exportar-csv
    reason: the client moved it to January
    decided_by: <owner>
    date: 2026-12-08
forced:                                    # written by merge.py --force (R78): the owner's decision to close anyway
  decided_by: <owner>
  reason: iOS device lab down; INC-025 tested on Android and Web
  date: 2026-12-15
  checks: ["INC-025 on iOS: Not run (new work is delivered verified)"]
```

- **Branch and commit (R25, R80).** The branch delivered is `develop` in every code repo (each propose reached it sprint by sprint, §5), at the commit recorded; only runs on those commits count. No `release/` branches; at the closing, one pull request per code repo from `develop` to `main`.
- **If a branch moves** (a fix after the runs), its commit is updated and the runs of that repo no longer count: they are run again, never carried over (`validate` warns of the old ones once a new one counts). `status.py --release` checks again that every feature is `Implemented` at the new commit (R77).
- **`regression_skip`** (R79): for the exceptional case, since the regression is already by impact (R85): when the manual regression goes over about 30 checks, the owner may leave modules out, each with a reason. Their manual regression checks (never a propose's, never an automated one: the suite runs anyway) leave the matrix as `Skipped (owner)`: they are not Not run, do not block, and the report lists them apart as the owner's decision.
- **`removed`** (R79): a propose taken out of `proposes` before delivery, with why, who and when. The matrix is computed without it; `status.py --release` warns if a recorded commit has `Implemented on` for one of its features (its code ships without being tested as new).
- **`forced`** (R78): only `merge.py --force --decided-by <owner> --reason "…"` writes it, for the coverage rules that are the owner's decision (new work Blocked or Not run). It never covers findings not reviewed or a missing `Evidence`. The report shows it as the owner's decision.

### 4.9 `release/<release-id>/results.yaml`

Written by: `deliver` (prepares the lines from the Manual part of the matrix, R29, and records every manual result through `record_result.py`, R39; nobody edits it by hand). · Read by: `coverage`, `deliver`.

```yaml
schema: 1
release: 20261215
executions:
  - id: SENS-012
    platform: Android
    result: OK                             # OK | KO | Blocked
    date: 2026-12-10
    by: <name>
    note: ""
    issue: ""                              # mandatory if KO
  - id: INC-021
    platform: Android
    result: KO
    date: 2026-12-11
    by: <name>
    issue: INC-345
    delivered_with_issue:                  # the owner's decision (R9)
      decided_by: <owner>
      reason: <why it is delivered anyway>
      fix_in: 3.2.1
    automated: true                        # only when the failing result is an automated test
```

Delivering with a known issue is recorded in `delivered_with_issue` (the owner's decision, R9), through `record_result.py --deliver-with-issue`. `deliver` prepares one line per Manual check with an empty `result`; a line whose `result` is empty is not an execution. "Not run" is never written: it is the absence of a line. The last execution of each case and platform wins.

### 4.10 `release/<release-id>/test-results/<repo>/` (quality repo, R27)

Written by: `deliver`, through `collect_run.py` (R37): the suite is run locally following the repo's `CLAUDE.md` (R36), and the script checks the commit and the working tree, copies the JUnit XML and writes `run.yaml`. · Read by: `coverage`.

- **All the automated results of a release live in one place**, in the quality repo, one folder per repo (the e2e is one more: the quality repo, or the `e2e_repo` of `product.yaml`). Code repos no longer keep test results (replaces Q22).
- Each folder holds the JUnit XML files and one `run.yaml` per run.
- **What counts (R25):** a run counts if `run.yaml` records the exact commit of every repo under test and each one is the `commit` of that repo in `release.yaml`. An e2e run lists every repo it exercised. Evidence without JUnit XML and `run.yaml` (e.g. a device run written in a document) does not count.

```yaml
schema: 1
repo: incidencias-quality           # the repo whose tests ran (e2e/ of the quality repo, the e2e_repo, or a code repo)
commit: 19da8a2…                     # commit of the tests themselves
system_under_test:                   # only for e2e: every repo the run exercised, with its exact commit
  incidencias-backend: 5fd48b7…
  incidencias-android: 2637e30…
platforms: [Backend, Web, Android]   # platforms the run counts for (Q19, R26); default: the repo's platforms in product.yaml (required for e2e runs)
date: 2026-10-29
run_by: <name>                      # the person who ran it; never an AI (process.md principle 7)
toolchain: "…"
commands: [ … ]
result: 359 tests, 357 passed, 2 failed, 0 skipped
```

`validate` checks every commit against `release.yaml`; a run whose commits do not match counts as Not run, never as passed.

### 4.11 `contracts/` (quality repo)

Written by: `specs` (the shared payloads that already exist, with their module, R40); `propose` (when the cases are closed, R19); `propose-review` (changes after closing, R72). · Read by: the e2e environment directly; code repos through their synced copy (§4.12).

```
contracts/
├── push/<name>.json              # payloads shared by emitter and receiver tests
├── events/<name>.json            # queues, messages between systems
├── files/<name>.<ext>            # files exchanged with third parties
├── analytics/events.json         # the product's one analytics event catalogue (names and parameters)
└── thirdparty/<system>/          # WireMock mappings and responses captured from the real staging;
                                  # README.md with `recording: pending` and its calls while there is none (R82)
```

**Names.** A file or folder is named by its system, never by the module or the API that uses it: one folder per system the product holds an account or a key for, lowercase with hyphens (`thirdparty/google-maps/` for every Google Maps API, `thirdparty/firebase/`, `thirdparty/aws-s3/`). Before naming one, look in `contracts/` and reuse the name that is there; `validate` warns of two folders that look like one system.

The case's `Contract` and `Verification points` refer to contracts by path relative to `contracts/`. With no spec section written by hand for contracts (§4.2), everything shared that is not an endpoint of the map lives here: a payload that is not REST (an analytics event catalogue too) in its file, and a third party with no real response yet in `thirdparty/<system>/README.md` with `recording: pending`.

**REST contracts kept in a code repo** (Spring Cloud Contract, R63) are not copied here: they are code that generates tests and stubs. A case's `Contract` line cites them as `` `<repo>:<path>` ``, and `validate` checks that the file exists in that repo. One that does not match the code becomes a known defect or an open question of its module (R82).

### 4.12 `contracts/` and `contracts.lock` (code repo)

Written by: `sync_contracts.py` only. · Read by: the repo's tests.

- `contracts/` is a read-only copy of the quality repo's `contracts/` at one commit. It is committed in the code repo and never edited by hand.
- `contracts.lock`:

```yaml
schema: 1
source: <product>-quality
commit: 3f9c2a1                  # full SHA in practice
synced_on: 2026-11-06
```

- Invariant (checked by `validate`): the copy matches the quality repo's `contracts/` at `commit`. A lock older than the contracts of the propose being planned is reported.

### 4.13 `propose/<reference>/findings.md`

Written by: `propose-review` only, through `findings.py --record`, never by hand (R71; a hook blocks it). · Read by: `status` (a finding of any repo not listed here is not reviewed yet), `propose-review`. Never shown to the client.

The findings of every repo (their `_findings.md`, §4.7, read from every remote branch by `findings.py`) as decided by the team in each `propose-review`, one row per finding:

```markdown
# Findings · 20261103-alertas-sensores

| # | Repo | Type | Decision | Changed | Review |
|---|------|------|----------|---------|--------|
| incidencias-backend:T01-F1 | incidencias-backend | defect | Not addressed: out of scope, noted for the owner | — | 2026-11-20 |
| incidencias-backend:T02-F1 | incidencias-backend | spec-change | SENS-012 alerts only with a GPS fix | delta_SENS.md (SENS-012), D5 | 2026-11-20 |
| incidencias-backend:T02-F2 | incidencias-backend | internal-case | New case SENS-015 in T02 | delta_SENS.md (SENS-015) | 2026-11-20 |
```

- One row per reviewed finding; `Review` is the date of the `reviews` entry of `propose.yaml` that decided it.
- **Deferred (R78):** a finding the team leaves for later (`findings.py --record … --deferred`) starts its `Decision` with `Deferred: `. It counts as reviewed for this propose; once the propose is `delivered`, `status.py` with no arguments lists it until a `propose-review` of a later propose takes it with `--record <repo>:T03-F1 --from <ref>`, which writes the row in the later propose's `findings.md` (its `#` is `<ref>/<repo>:T03-F1`). The row of the original propose is never changed.
- What a review may change: cases (internal ones with `Origin: internal`), requirements, contracts, decisions, and the features and sprints of `propose.yaml` (a new feature for a finding, a case moved to another feature). **A feature that has a plan in any repo** (`Planning`, `Planned` or `Implemented`) is never changed: new, changed or removed cases that would touch it go to a **new feature** (R81). Everything goes in one commit, then its SHA is recorded in `reviews` (§4.3).
- After a review that changes a contract, each code repo syncs its copy again (§4.12).

### 4.14 `release/<release-id>/coverage.yaml` (generated, R28)

Written by: `coverage` only, never by hand. · Read by: `report`, `status`, people checking how a release is going.

```yaml
schema: 1
release: 20261215
generated_on: 2026-12-10T10:42:00+01:00
untraced:                                   # per repo: changed files that no Evidence or map entry cites (R85)
  incidencias-backend: 3
  incidencias-android: 7
checks:
  - case: SENS-012
    platform: Android
    scope: propose                          # propose | regression
    propose: 20261103-alertas-sensores      # only for scope: propose
    expected: Automated                     # from the case's Verification
    status: OK                              # OK | KO | Blocked | Not run | Skipped (owner)
    source: test-results/incidencias-android/run-20261210.yaml · test_SENS_012_showsOutOfZoneMessage
  - case: SENS-004
    platform: iOS
    scope: regression
    reason: diff                            # regression only: always · diff · plan · module
    expected: Manual
    status: Not run
    source: results.yaml (no line yet)
```

The matrix of expected checks (R29): one entry per case × platform of the release, with `expected` taken from the case's `Verification` (in the version that results from the deltas, §4.4). Which cases enter it:

- **Propose cases:** every new and modified case of the release's proposes (all their `spec-deltas/`), on every platform of their `Verification`.
- **Never in the matrix:** known defects (section 8; the report lists them apart) and obsolete items.
- **Regression suite (R85),** from the catalog (`specs/`), leaving out the cases removed by a propose of the release:
  - every case with an Automated platform (on its Automated platforms) and every Manual check of `High` priority: `reason: always`;
  - the Manual checks of `Normal` priority **by impact**, the union of two sources. **By diff** (`reason: diff`): per repo, the files changed (`--find-renames`) between the last delivered release that contains it (without one, each `Evidence`'s sha and the map's `baseline`) and the recorded commit; a requirement whose `Evidence` paths (followed through renames from their sha) or whose map entries' `where` are among them brings its cases. **By plan** (`reason: plan`): the `Regression` lists of the release's plans (§4.7) at the recorded commit;
  - **by module** (`reason: module`) only in a product with no inventory, whose catalog has no sha to start from: the Manual checks of `Normal` priority of every module the delivery touches.
- Each entry says whether it belongs to a propose (`scope: propose`, with the propose reference) or to the regression suite (`scope: regression`, with its `reason`). `untraced` counts, per repo, the changed files no trace cites (no regression unless a plan lists it); the report says so.

**Smoke budget (R85).** `coverage.py --prepare` and `status` show the Manual checks of `High` priority of the whole catalog per platform, and warn above `smoke_limit` of `product.yaml` (20 by default).

A manual regression check of a module in `release.yaml` → `regression_skip` is `Skipped (owner)`, with the owner's reason in `source`; it never becomes Not run and never blocks (R79).

Statuses: a check is `OK`, `KO` or `Blocked` from its last result (a test that counts, or the last non-empty line of `results.yaml`); with no result it is `Not run`. For Automated checks with several tests (levels, repos), the check is `KO` if any test failed, `OK` if all passed. Moreover, the Manual entries are exactly the lines `deliver` prepares in `results.yaml`, and no case × platform is partly automated (R30); it can be generated at any moment to see how the release is going. When the report shows something odd, `coverage.yaml` says why.

`manual-script.md` is generated with the matrix (`coverage.py --prepare`): the Manual checks that still have no result, grouped by platform and module, each with its case's title and Given/When/Then in the client's language and the verification points of that platform in the team's language (R86). It is for whoever tests; results are recorded with `record_result.py` (usually dictated to Claude), never in the script.

### 4.15 `specs/_map.yaml` — the product map (R34)

Written by: `map.py` (extracts the entry points of every repo and merges them in; `propose` runs it before drafting), `specs` (adds what the script cannot see, assigns modules and requirements, module states) and `merge.py` (at the closing of `deliver`: the extraction at the recorded commits, on a temporary `git worktree` without touching the working copy, and the plans' `### Entry points`, §6). · Read by: `specs`, `propose` (drift of the modules it touches), `map.py --check`, `status`, the regression by impact (§4.14), `show.py <PREFIX>:7`.

```yaml
schema: 1
baseline:                                   # commit of each repo the map was last extracted at
  ausolan-backend: 5fd48b7c…
  ausolan-frontend: 2637e30a…
modules:
  - prefix: WASTE
    state: closed                           # pending · draft · grilling · closed
    closed_on: 2026-11-03
    client_questions: 2                     # open Ask: client questions and parameters left when closed (informative)
    documents: ["Especificación funcional v3 § 4.2"]  # sections of product.yaml's documents that concern the module
entries:
  - id: ausolan-backend:GET /api/v1/wastes  # §2: stable key, never a line number
    repo: ausolan-backend
    kind: endpoint                          # endpoint · job · listener · loader · route · screen · push · api-call · entity
    where: src/main/kotlin/…/WastesController.kt:31   # at the baseline
    symbol: WastesController.list
    source: script                          # script · claude · plan
    module: WASTE
    requirements: [WASTE-R01, WASTE-R03]
  - id: ausolan-frontend:route wastes/:id
    repo: ausolan-frontend
    kind: route
    where: src/app/features/main/main.routes.ts:22
    symbol: WasteDetailComponent
    source: script
    guards: [AuthGuard]
    calls: [ausolan-backend:GET /api/v1/wastes/{id}]
    module: WASTE
    requirements: [WASTE-R02]
  - id: ausolan-backend:GET /actuator/health
    repo: ausolan-backend
    kind: endpoint
    source: script
    ignored: technical endpoint, no behaviour visible to the client
  - id: ausolan-backend:route donations
    repo: ausolan-frontend
    kind: route
    source: script
    gone: 2026-12-01                        # set by a re-extraction when the entry no longer exists
```

- **Keys by kind:** endpoint `<METHOD> <path>` (class prefix included, path variables as `{name}`); job, listener and loader `<kind> <Class>.<method>`; route `route <path>`; screen `screen <name>`; push `push <type>`; api-call `call <METHOD> <path or base>`; entity `entity <Name>`.
- A re-extraction **merges**: new entries are added without module, existing ones keep their assignments (`where` and `symbol` refreshed), vanished ones get `gone: <date>` and are never deleted while a requirement cites them.
- `entity` entries have a module (the one that owns the entity) and need no requirement.
- Invariants (`map.py --check`): every entry that is not `ignored` or `gone` has a module from `product.yaml`; in a `closed` module, every such entry (except entities) cites at least one requirement that exists in its spec; **an entry never cites a requirement of another module** (an error); every module of `product.yaml` appears in `modules`.
- **Two traces (R84):** `Evidence` checks a behaviour and its drift; an entry's `requirements`, completeness and impact (§4.14). Neither derives from the other.
- Entries a propose created arrive with `source: plan` (§6); one still without a module is a warning of the closing, and the next propose's drift says "arrived in <release>".

### 4.16 `specs/_client-questions.md` (generated)

Written by: `client_questions.py`, never by hand. · Read by: the owner, who sends it to the client (Claude never sends it).

Every open `Ask: client` question of every spec (§4.2 section 9), and every parameter whose `Production` is `Ask: client` without citing one of those questions (with its `P<NN>`), in the client's language, grouped by module with the module's name, each with its ID (`DOC-Q01`) so answers can be traced back, and without internal detail (no `Affects`, no code). Parameters of several modules with the same property names are one question with every ID; a credential (a key, a password, a token) is asked as who provides it, never its value. When the answers come back, `specs` applies them and removes the questions from the specs; the file is generated again.

### 4.17 `specs/_tests.yaml` — existing tests against cases

Written by: `specs` (when it closes a module, from the tests it read while writing the cases, SP6); `setup` (links and renames); `deliver` at its closing (removes the links `merge.py` reports stale). · Read by: `setup`, `collect_run`, `coverage` and `status` (links), `doctor`, `validate`.

```yaml
schema: 1
tests:
  - repo: ausolan-backend
    file: src/test/kotlin/com/ausolan/waste/WasteServiceTest.kt
    classname: com.ausolan.waste.WasteServiceTest   # exactly as the JUnit XML gives it
    name: "listsOnlyActiveWastes()"
    class: one-case                          # one-case · several-cases · no-case · technical · obsolete · journey
    cases: [WASTE-004]
    action: link                             # link · rename · split · create-case · keep · remove
    approved: 2026-11-16                     # date the owner approved the row; nothing is linked or renamed before
```

- **A permanent file:** `link` rows stay for as long as their test exists; only the other actions are temporary.
- **`link` (R62):** the test keeps its name and its history, and counts for its cases as if it carried their IDs. `classname` and `name` are exactly those of the JUnit XML (a trailing `()` is ignored); it counts only once `approved`. A link may list several cases (a `several-cases` test not split): if it fails, all of them are KO. Link rows stay while the test exists; when a plan rewrites the test, the test gets the case ID in its name and the row matches nothing: `merge.py` reports it (a link whose test did not run in the release's run of its repo) and the closing of `deliver` removes it.
- `rename`, `split`, `create-case`, `keep` and `remove` rows are temporary: removed once done. `several-cases` → `split` or `link`; `no-case` means a behaviour without a case (the case is written first); `technical` and `journey` keep no ID.
- When a test is linked or renamed with its case ID, the case's mode on that platform becomes `Automated`.

### 4.18 Requirements and cases — the grammar (catalog and deltas)

Shared by the catalog (§4.2, with an example of each item) and the deltas (§4.4); what `plan` reads of the spec. Written by: `specs`, `propose`, `propose-review`; `deliver` (merge, §6). · Read by: every stage, `validate`, `show.py`.

A **requirement** (`DOC-R03`) is a rule of a module: a normative statement in the client's language plus the evidence of where the code decides it; plans, decisions, findings and PRs cite it. A **case** (`DOC-012`) is one verifiable behaviour in Given/When/Then under its requirement; tests, results and the report cite cases, never requirements. A **known defect** (`DOC-030`) is what the code does wrong today, listed apart in section 8.

Fields are lines `- **<Label>:** <value>`. **Defaults are implicit** (R82): a field that only repeats its default is not written.

- **Requirement:** one `### <PREFIX>-R<NN> · <title>` heading in section 4 (functional) or 5 (non-functional): the section says which, so the catalog has no `Kind`, and there is no `UX/UI`. Fields `Statement` and `Evidence`. In a delta, also `Delta`, `Kind: Non-functional` (for section 5), `Change`, `Reason`, `Feature`.
- **Statement:** one sentence in the client's language, normative, observable, no technical terms (the proposal and the report show it); exact texts and times go to cases or parameters. `validate` warns above 300 characters in deltas and new modules.
- **Evidence:** one to three locations where the behaviour is decided, inline or as sub-items, each `<repo>@<sha7> <path>:<line> · <symbol>` (symbol = class and method, component, route…). The sha is where the line is valid: the baseline (`specs`), or the commit that wrote the plan's `Implemented on` (`merge.py`; if a squash or rebase left it unreachable, the recorded commit with the line found by its symbol, and a warning). The migration to format 2 does the same for a `Baseline` commit that is gone, with the commit the owner picks (`migrate_specs.py --rebase`) and a History row. In a plan's `### Evidence` block (§4.7) and in a delta there is no sha. Line numbers are never updated; the symbol finds the place at any other commit. Mandatory on requirements and known defects; more than three is an error.
- **Case:** one `#### <PREFIX>-<NNN> · <title>` heading under its requirement; fields `Type` (always written), `Priority` (only when `High`), `Verification`, `Verification points`, `Contract`, plus the Given/When/Then lines. In a delta a case also carries `Delta`, `Requirement`, `Feature`, `Origin`, `Change` or `Reason`; `Priority: Normal` is written only there, to take a case back to the default.
- Given/When/Then lines use the labels of `product.yaml` `language`: `es` → `Dado`/`Cuando`/`Entonces`; `en` → `Given`/`When`/`Then`.
- Values: Type `Success` · `Expected error` · `Edge case`; Priority `High` (absent = `Normal`). `High` only for: the main flow without which the product is useless; possible loss or corruption of data, money, privacy or permissions; something that already failed in production; or the owner asked for it. The Manual `High` checks of the whole product stay within `smoke_limit` per platform (smoke budget, §4.14); with an e2e environment, `High` cases need an e2e test. Everything in the body is active: obsolete items are one line in section 10 (§4.2).
- **Known defect:** one `### <PREFIX>-<NNN> · <title>` heading in section 8, numbered with the cases (a case-shaped ID under `###` is a known defect, under `####` a case); fields `Today` (one sentence, client's language: what happens today), `Expected` (what should happen, client's language), `Evidence` and `Affects` (its requirement). Nothing else: it is never a check of the matrix (§4.14) and the report lists it apart. The propose that fixes it writes the full case with the same ID, which replaces it whole (§4.4).
- `Verification`: written by `propose` with the mode of every platform (`Backend: Automated · Android: Manual`), closed with the team (R72); a plan that cannot automate a check records a `not-automatable` finding instead of changing it. Items `<Platform>: <Mode>` separated by ` · `. In current-behaviour specs, `specs` writes the mode: `Automated` only if an existing test covers the case one to one, `Manual` otherwise.
- `Verification points`: one sub-item per platform; internal, in the team's language (`team_language`, R86), never in the proposal or the report. Written by `propose` (R19) and by `specs` for current behaviour (R41). Required for a case that is Manual somewhere and `High`, Manual on more than one platform, or device-dependent; `validate` gives an error when a `High` or multi-platform Manual case lacks a point for one of its Manual platforms (R87).
- `Contract`: optional; written `- **Contract** (internal):`, one line per contract the case needs (several as sub-items): `` `<path>` · produced by: <Platform> · consumed by: <Platform>[, …] · fields: <list> ``; internal. Written by `specs` for current behaviour (R40) and by `propose`, closed with the cases (R19). The path must exist in `contracts/`, or, written `<repo>:<path>`, in that code repo (checked by `validate` in the catalog and in closed deltas). These lines, with the map, are what `show.py <PREFIX>:7` shows as the module's contracts.

---

## 5. Stages and status

Each stage is one skill of the plugin; its precondition, what it reads and writes, and the status it leaves are in the table at the top of its `SKILL.md`. A stage checks its precondition on the files before starting; if it does not hold, it says what is missing and which stage produces it, instead of working around it.

Status is **derived from the files**, never kept in a separate tracker. `status` (a command, not a stage) reads them and answers where a propose is and what comes next.

```
propose.yaml  draft ──(owner closes, no open decision)──▶ closed ──(release delivered)──▶ delivered
                 └──────────────────────────(cancelled)──────────────────────────▶ cancelled
feature       Pending ──(plan on any remote branch)──▶ Planning ──(plan Closed)──▶ Planned ──(Implemented on)──▶ Implemented
(per repo)
plan          Stage A in progress ──(every phase Detailed, plan-verifier clean)──▶ Closed on <date> at <commit>
release.yaml  (created by deliver) planned ──(deliver: delivery)──▶ delivered
```

**Where the work lives (R80).** A propose lives on `feature/<ref>` in each code repo (§4.7) and is merged into `develop` sprint by sprint. The **quality repo** has no branches: everyone works on `develop` (the only exception to GitFlow), every skill runs `git pull` before reading or writing it, and the person pushes. Each code repo's `feature/quality-setup` is merged into `develop` before the first propose.

**State of a feature (R70, R80).** Per repo, from its plan on `origin/feature/<ref>` if that branch exists, else on `origin/develop`, after a `fetch`: `Pending` (no plan) · `Planning` (a plan not `Closed`) · `Planned` (`Closed`) · `Implemented` (the line `Implemented on <date>`); date and author come from `git log` of the plan. A plan on any other remote branch counts too, as `Planning` or `Planned` by its status line (taken, below): `Implemented` counts only on the propose's branch or `origin/develop`, and a branch whose plan is the same as there (already merged) is not read again. The feature's state is that of its slowest repo, and so is the propose's. The precondition of `deliver` still reads `origin/develop` (and then the recorded commit). QA's tests of a sprint are not recorded: there is no `Validated` state.

**Sprints per repo.** A sprint is closed in a repo when every feature of it that touches the repo is `Implemented` there (`S1: backend ✓ · android 2/3`); the person then merges `feature/<ref>` into `develop`. In a repo, no feature of a later sprint starts while one of the current sprint is not `Implemented`, even if someone else has it.

**Choosing the next feature** (`status.py --next <repo>`), among the features that touch the repo and are not `Implemented` there:

1. a feature already in progress in the repo (`Planning` or `Planned`);
2. only features whose `depends_on` are `Implemented` in this repo (read on the propose's branch, so a dependency does not wait for the merge; a dependency that does not touch the repo does not block);
3. only features of the open sprint of the repo;
4. the one that unblocks most other features;
5. the order of `features` in `propose.yaml`.

With the feature, `--next` lists the **blocking findings not reviewed of that feature**, from any repo (`<repo>:T<NN>-F<n>`): only those stop its plan until a `propose-review`; a blocking finding of another feature does not (R81).

In practice one person works on a repo and propose (R80). A feature with a plan on another working branch belongs to whoever has that branch: `--next` never hands it to anyone else and lists it as taken; the branch is pushed as soon as Stage A starts. A feature with plans on two branches of one repo is reported by `status` as a warning.

**The moments of `deliver` (R74).** `deliver` works in four moments, each in its own session (what each does: the skill). `status.py --release <id>` derives the moment from the files: no `results.yaml` yet → `prepare`; a suite with no run that counts (a repo of `release.yaml` with Automated checks on its platforms, and the e2e if `product.yaml → e2e`) → `automated`; a Manual check with no result → `manual`; both pending → `automated · manual`, in any order; else `closing`. A `delivered` release has none.

---

## 6. Merge of the deltas on delivery

Run by `deliver` when the release is delivered, for each propose of `release.yaml` in order. First, the `Evidence` of the plans is written into the deltas (§4.4); then, within a propose, for every delta file of `spec-deltas/` in name order (R83):

1. **New requirements:** append them to section 4 (or 5, if `Kind: Non-functional`) of `specs/<PREFIX>.md` in ID order, with their cases, dropping `Delta`, `Kind`, `Feature` and `Origin`. **New cases** in an existing requirement go under it (`Requirement:` field) in ID order, dropping `Requirement` too.
2. **Modified** requirements, cases, design decisions and parameters: the delta is a patch. Each field it writes replaces the catalog's; a field of several lines is replaced whole; `(removed)` deletes the field; `Priority: Normal` deletes `Priority`. `Change` and `Feature` are dropped. A case whose `Requirement:` changes moves under the new requirement, keeping its ID.
3. **Known defects:** a new one is appended to section 8 in ID order. A modified one that is still a defect is patched like the rest. One modified into a case (`####` under a requirement) is not a patch: the case replaces it whole, and it leaves section 8 for its requirement.
4. **Removed:** the item leaves the body and becomes one line in section 10, `- <ID> · <title> · obsolete <release-id> (<reference>)`. Removing a requirement removes its cases too, unless the delta moves them to another requirement.
5. **Parameters** and **design decisions** new are appended in ID order (`### Parameters` of section 3, and section 6); **domain concepts** are merged by name into section 3.
6. **Evidence:** every line gets its sha (§4.18).
7. **History:** one row per propose and module, `<delivery date> · <release-id> (<reference>) · <n> new · <n> modified · <n> removed · <the IDs it touched>`.
8. If the module has no spec yet, the merge creates `specs/<PREFIX>.md` with its `Platforms` header (the platforms of its cases' `Verification`), and `propose` must have written Purpose and Scope in the delta.
9. **The map (R84):** once every propose is merged, `merge.py` extracts the entry points again at the recorded commit of each repo, and the `### Entry points` blocks of the plans (§4.7), read at those commits, give the new and changed entries their requirements and module (`source: plan`). An entry still without a module is a warning of the closing, with the release it arrived in.
10. Set the propose to `delivered`.

`<reference>` is the propose reference; features and sprints never reach the catalog. If two proposes of the same release modify the same requirement or case, the merge stops and reports it; the owner resolves it by hand. `merge.py --dry-run` reports those conflicts alone, without the coverage rules, when the release is prepared (R79).

Before merging, `merge.py` refuses while a finding of the release's proposes is not reviewed (§4.13) or a requirement's `Evidence` is missing or above three lines (§4.4) (R78, R81). `--force` skips neither: it covers only the coverage rules that are the owner's decision, needs `--decided-by` and `--reason`, and is recorded in `release.yaml` → `forced`. A case modified by an **open** propose after another propose delivered a change to it is reported by the validation script.

---

## 7. Checks (scripts)

Mechanical checks are scripts shipped with the plugin, in its `scripts/` folder, run with `uv run scripts/<file>.py` (they declare PyYAML as their only dependency) or `python3` with PyYAML installed. File names use underscores (`sync_contracts.py`, `record_result.py`). Skills run them and report the output; they do not re-implement them in text.

| Script | When | What it checks or does |
|---|---|---|
| `validate` | Any time; before closing a propose, a plan or a release | Every Automated check of the release has a test with its ID, or linked to it (§4.17), in a run that counts (R29); the links of `specs/_tests.yaml` are well formed; run commits match `release.yaml` (R25); every YAML file against its schema; spec grammar of format 2 (header, sections, requirements, cases, known defects, parameters, design decisions, open questions, Evidence with its sha, the History table); only well-formed and coherent files, work pending is for `status` (R87); warnings grouped by rule, `--verbose` for the detail, `--module <PREFIX>` for one module; new and modified requirements of a release's proposes have Evidence (in the delta, or in a plan's `### Evidence` block at the recorded commit); the `### Evidence` blocks of the plans it reads are well formed; IDs unique across `specs/` and open proposes; no open decision in a closed propose; `propose.yaml` features and sprints (§4.3) and every case of the deltas with an existing `Feature`; a closed propose frozen since its last commit (R72); in a code repo, the contracts copy matches its lock (§4.12) |
| `sync_contracts` | `plan` (at the start of each repo's plan), after any contract change | Copies the quality repo's `contracts/` at a commit into the code repo and updates `contracts.lock` (§4.12) |
| `show` | Every skill and agent | Prints a module's index, or only the requirements, cases, decisions or sections asked by ID (nobody reads a module whole); `--propose <ref> T<NN>`, only the cases of one feature; `<PREFIX>:7`, the module's contracts; `--model`, only the sections of this data model a step needs; `-n`, with line numbers |
| `doctor` | `setup`, `status` | Read-only audit of a product: repos, folders, `CLAUDE.md` block, contracts copy, test infrastructure; lists what is missing |
| `status` | `/quality-status`, `plan` (`--next <repo>`), `deliver` (`--release <id>`) | Where a propose is, sprint × feature × repo with the state derived as §5 says, findings not reviewed, and what comes next, from the files (reuses `doctor` and `coverage`); `--next <repo>` picks the next feature and lists its blocking findings not reviewed (§5); `--release <id>` checks `Implemented on` at every recorded commit, warns of removed proposes with code in them and of a `develop` that moved since its recorded commit, and prints the moment of `deliver` (§5); with no arguments it also lists the deferred findings of delivered proposes (§4.13), the work pending that `validate` no longer reports and the smoke budget per platform (R85, R87) |
| `findings` | `propose-review` | Fetches every repo and prints the findings of `docs/plans/<ref>/_findings.md` on every remote branch, without duplicates, with author and date (§4.7); `--record` writes a decision (`--deferred` for one left for later, `--from <ref>` to take a deferred one of an earlier propose, §4.13) |
| `merge` | `deliver` | §6: field by field, with the sha of every `Evidence`, the History row and the map at the recorded commits with the plans' `### Entry points`; writes the `Evidence` of the plans' blocks into the deltas first and refuses as §6 says; `--dry-run` reports the conflicts between proposes when preparing |
| `coverage` | `deliver`, `status`, any time | Crosses specs, `release.yaml`, `results.yaml` and `test-results/` into `coverage.yaml` (R28) |
| `report` | `deliver` | Turns `coverage.yaml` into `quality-report.html` (R28) |
| `map` | `specs`, `propose`, `status`, any time | Extracts the entry points of every repo into `specs/_map.yaml` (merge, §4.15); `--check`: completeness of the map against the specs, entries that cite another module's requirement, and drift of every `Evidence` (resolved at its sha: must exist; its symbol on the repo's current branch: a warning if not found, SP7, SP8) |
| `record_result` | `deliver` | Records one manual result in `results.yaml` (date, person from git), checked against the Manual checks of the matrix; fills the empty line of `--prepare` or appends one, never changes a recorded result; `--pending` lists what is left with Given/When/Then and verification points (R39) |
| `collect_run` | `deliver`, `setup` (`--dry-run`) | Copies the JUnit XML of a local run into `release/<id>/test-results/<repo>/<yyyymmdd>-local/` and writes its `run.yaml` with the totals; refuses off the commit of `release.yaml` or with modified tracked files (R37). It runs nothing: commands come from the repo's `CLAUDE.md`. `--dry-run … --propose <ref> --feature T<NN>` lists the Automated cases of a feature on the repo's platforms that no test in the XML carries (R77), for `plan` before `Implemented on` |
| `client_questions` | `specs`, any time | Generates `specs/_client-questions.md` from the open `Ask: client` questions and parameters (§4.16) |
| `migrate_specs` | `specs` (migration mode, R88) | Takes a product's specs from format 1 to format 2: a mechanical pass for the whole product that sets `spec_format: 2` and `spec_migration: in_progress`, and `--finish <PREFIX>` per module after the review; `--dry-run` |
| `proposal` | `propose` | Generates `proposal.html` from `spec-deltas/` and the catalog, with no budget, features or sprints. With `--sent`, keeps the frozen copy `proposal-<yyyymmdd>.html` and records it in `proposals_sent` |
