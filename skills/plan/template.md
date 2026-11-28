# Plan · <reference>/T<NN> · <repo>

<!--
Template of the plan step: one plan per feature. Saved as `docs/plans/<reference>/T<NN>-<name>.md` in THIS repo only
(`<name>` is the feature's name in propose.yaml).
Written in the language recorded below; case text quoted from the spec stays verbatim in the client's language.
The fixed parts (header line, "Plan status" with its **Plan:** line and, at the end, **Implemented on**, "### Cases", "### Tests",
"### Manual checklist", and the final "### Evidence" and "### Entry points") keep these exact headings: the scripts read them. Findings go to `_findings.md`, never here.
Light format (R81): the current state is `<path>:<lines> · <symbol>`, read in the code and never copied; each change is one line;
only migrations and contracts go literal; a new file is a skeleton with its signatures.
Remove this comment when filling it in.
-->

**Propose:** <reference> · **Feature:** T<NN> · **Language:** <es | en>

**Objective:** <one or two sentences: what this repo has to achieve for the feature>

**Shared decisions used:** <IDs of `_decisions.md` this plan relies on, or none>

**Repo state at the time of writing:** branch `feature/<reference>`. <Any recent commit that changes the premises of the analysis>. Contracts synced at `<commit of contracts.lock>`.

## Plan status

**Plan:** Stage A in progress
<!-- When closed: **Plan:** Closed on <yyyy-mm-dd> at <commit verified against>. When implemented, add below it: **Implemented on** <yyyy-mm-dd> -->

| Phase | Stage A (skeleton + decisions) | Stage B (detail) | Verified against code on |
|-------|--------------------------------|------------------|--------------------------|
| 1 — <name> | Pending | Pending | — |

---

## Summary of the code audit (verified line by line)

<What blocks today, what would break at runtime, what already works without changes — each point with file:line>

### Cases of this repo by phase
| ID | Phase |
|---|---|

---

## Open decisions

1. **<Statement>.** <Recommendation and rationale, if applicable>.

### Decisions closed during design

- **<Statement>.** <What was decided>. <If it deviates from the recommendation: "deviates from the original recommendation, which was …">. *(date)*

---

## Phase 1 — <name>

> **Why:** <reference to the audit finding>.

**Verified before writing this phase:** <what was confirmed against the real code, conflicts found (`CONFLICT FOUND` / `CONFLICT FOUND AND CLOSED`) and how they were closed>.

**Current state:** `<path>:<lines>` · `<symbol>` — <what it does today, in one line>

**Changes:**
- `<path>:<lines>` · <what changes, in one line: precise enough to apply without guessing>
- New `<path>`: skeleton
  ```<language>
  <class / functions with their signatures only>
  ```
- Migration `<path>` (number checked against the repo) or contract change — literal:
  ```<language>
  <full literal text>
  ```

### Cases
- **Implements:** <ID> · <title> — Verification: <Backend: Automated · Android: Manual …>
- **Regression:** <ID> · <title> — Verification: <…>

### Tests
- **New** (by level, per the stack annex §4): `<file>` → `<test name starting with one case ID>` — <what it asserts>.
- **Existing affected:** `<file>` → `<test name>` — keeps passing with no behaviour change / is adapted because <reason>.

### Manual checklist
- <ID> (<platform>)

---

## Phase 2 — <name>
…

---

## Annex — Pending items with third parties

- <coordination or question pending outside the team, not blocking the design>

---

### Evidence
<!-- Empty until **Implemented on**; then one line per requirement: `- <PREFIX>-R<NN>: <repo> <path>:<line> · <symbol>` -->

### Entry points
<!-- Empty until **Implemented on**; then one line per entry point this feature creates or changes in this repo:
`- <map key> → <PREFIX>-R<NN>[, …]` (POST /api/x · route y · screen Z · job Class.method) -->
