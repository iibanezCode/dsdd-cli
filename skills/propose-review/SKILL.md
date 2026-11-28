---
name: propose-review
description: Revisión en equipo de una propose cerrada del proceso de calidad de Batura — la única puerta para cambiarla. Junta los findings de todos los repos desde todas sus ramas remotas (findings.py), los agrupa por tipo, los decide uno a uno con el equipo (también sin acción o aplazados a una propose posterior, y recoge los aplazados de proposes ya entregadas), aplica los cambios (deltas, casos internos, features nuevas en propose.yaml, decisiones, contratos), escribe findings.md con findings.py y registra la revisión en reviews en un solo commit, y recuerda resincronizar los contratos en cada repo. Se lanza a mano en una reunión, al terminar un sprint o cuando un finding bloquea, o cuando llega un comentario del cliente sobre una propose cerrada.
disable-model-invocation: true
---

# propose-review — the team decides the findings and changes a closed propose

**Data model** ([data-model.md](../../reference/data-model.md)): read only this skill's sections, `uv run <plugin>/scripts/show.py --model 1 2 4.3 4.4 4.5 4.18`, and another only when a step cites it. Skills never rely on each other's text.

**Replies** ([output.md](../../reference/output.md)): the answer first; cite IDs and `file:line`, never echo a file; one line per change; never paste script output; one question at a time; summaries of six lines or a table, ending with the next step.

**Catalog and deltas:** never read a module or a delta whole: `uv run <plugin>/scripts/show.py <quality repo> --propose <ref> <ID> …` prints only the items a finding touches, with their file:line; `--propose <ref> T03` the cases of one feature.

| | |
|---|---|
| **Precondition** | The propose is `closed` and its freeze is intact (`validate.py` with no freeze error). Launched by hand by the team (`/batura-quality:propose-review <ref>`): at the end of a sprint, when a finding blocks, or when the client comments on a closed propose |
| **Reads** | the `_findings.md` of every code repo on every remote branch (through `findings.py`), `propose.yaml`, `spec-deltas/`, `decisions.md`, `specs/`, `contracts/` |
| **Writes** | in the quality repo only: `findings.md` (through `findings.py --record`, never by hand), `spec-deltas/`, `decisions.md`, `propose.yaml` (`features`, `sprints`, `reviews`, `client_comments`), `contracts/`, `proposal.html` |
| **Leaves** | the findings reviewed; one content commit and one commit with its SHA in `reviews` |

**Scripts:** `<plugin>` is the plugin's root folder, two levels above this skill's directory; run scripts with `uv run <plugin>/scripts/<name>.py` (or `python3` if PyYAML is installed).

**Language:** [language.md](../../reference/language.md).

---

## 0. Principles

1. **The only door to a closed propose.** Requirements, cases, contracts, features and sprints change here and nowhere else; the plans record findings and never touch the quality repo (their `Evidence` stays in the plan). **A feature with a plan is never changed** (below).
2. **The team decides, together.** Backend and app decide in the same meeting, so no repo overrides another's decision. Claude proposes with its reason; it never decides.
3. **Nothing is lost.** Every finding read gets a row in `findings.md`, decided or explicitly not addressed; rows are never changed or removed.
4. **One commit for the review.** Everything decided goes in one content commit, and its SHA in `reviews`.

---

## 1. Gather

1. **Find the quality repo** (sibling of the code repos, `<product>-quality`) and bring it up to date (`git pull`): it lives on `develop`, with no branches, and every commit of this skill goes there (R80). If `propose.yaml` is not `closed`, stop: a draft is changed with `propose`.
2. Run `validate.py <quality repo>`: a freeze error means someone changed the propose outside a review; show it and let the owner decide whether to keep that change (it enters this review) or revert it.
3. Run `findings.py <quality repo> <ref> --pending`: it fetches every repo the features touch and reads `docs/plans/<ref>/_findings.md` on every remote branch. Report the totals in one line (`12 findings · 9 not reviewed · 2 blocking`) and the repos it could not read.
4. **Findings deferred by earlier proposes:** `findings.py` lists them under *Deferred by earlier proposes* (delivered proposes; `status.py` with no arguments too). Ask the owner which ones this review takes: each is decided like a finding (§2) and recorded with `--from <ref>` (§3).
5. Ask the owner for **client comments** received since the last review; each is decided here like a finding (§2).
6. Show the pending findings as one table per type, blocking ones first: ID (`<repo>:T03-F1`) · blocks · finding · where.

---

## 2. Decide, one at a time

Go through the findings by type (`spec-change`, `internal-case`, `not-automatable`, `defect`), blocking ones first. For each: two lines of context (the case it touches, through `show.py`, and the `file:line`), the options with your **recommendation and its reason** first, then wait. Use the structured-question mechanism if available.

| Type | Usual options |
|---|---|
| `spec-change` | Change the requirement or case (`Delta: modified`, same ID, only the fields that change and a `Change` line) · replace it (remove + new ID) · keep the spec and the repo adapts |
| `internal-case` | New case with `Origin: internal` in the feature where it appeared, or another · not added, and why |
| `not-automatable` | Mode `Manual` on that platform, with its verification point · keep `Automated` with another way to test it |
| `defect` | A new case in an existing feature or in a new one · a new known defect in the delta (`###`, `Delta: new`: recorded, not fixed) · not addressed (out of scope, noted for the owner) |
| client comment | Change the cases (a `Client` decision in `decisions.md`, `client_comments` with `handled_as`) · no change, and why |

- **Any finding** may also be left with **no action** (with why) or **deferred** to a later propose, when it is real but outside this one (a `defect` outside the feature, above all): it is recorded with `--deferred`, and `status.py` lists it after the delivery until a later review takes it. A deferred finding no longer blocks the delivery.
- The same problem seen by two repos is decided once; both rows record that decision.
- **A feature with a plan in any repo** (`Planning`, `Planned` or `Implemented` in `status.py <quality repo> <ref>`) **is never changed** (R81): every new, modified or removed case that would touch it goes to a **new feature**, which takes the cases it changes (their `Feature:` moves to it) and depends on the old one in the repos they share. Only a feature still `Pending` everywhere may get cases changed in place. Say it in the decision line (`→ T05 new: INC-026 modified`).
- Confirm each decision in one line: `incidencias-app:T01-F2 → INC-026 modified (T01)`.

---

## 3. Apply

1. **Deltas**: same grammar and writing rules as in `propose` (data model §4.4, §4.18: `Delta:` on every item, a modified one as a patch): every new, modified or removed case with its `Feature:`, its platforms with their mode, and verification points where needed. New IDs as data model §2 says (the module's index prints the next free one).
2. **`decisions.md`**: a row for every decision that changes behaviour (`D<n>`, type, who, date).
3. **`propose.yaml`**: a new feature with its `sprint`, `repos` and `depends_on` (data model §4.3: next `T<NN>`, never removed, no dependency on a later sprint); a case moved to another feature changes its `Feature:`. Client comments go to `client_comments` with `handled_as`.
4. **Contracts**: the example JSON in `contracts/` (data model §4.11: `show.py --model 4.11`) when a contract changes or is born.
5. **`findings.md`**: one call per finding, never edited by hand: `findings.py <quality repo> <ref> --record <repo>:T03-F1 --decision "<what the team decided>" --changed "<files and IDs, or —>"`. The repo and type come from the finding itself. A deferred one adds `--deferred` (its decision starts with `Deferred:`); one deferred by an earlier propose is recorded in this propose with `--record <repo>:T03-F1 --from <earlier ref>`, its row keyed `<earlier ref>/<repo>:T03-F1`.
6. **Proposal**: if a case the client sees changed and a proposal was already sent, regenerate it (`proposal.py <quality repo> <ref>`) and ask the owner whether to send it; the sent copy is never touched.

---

## 4. Close the review

1. Run `validate.py <quality repo>`. Until the content commit the freeze errors of this propose are expected; every other error is fixed now.
2. **Commit the content** in the quality repo: one commit (Conventional Commits, never AI attribution), e.g. `docs(propose): review <ref>: 5 findings`.
3. Add the entry to `reviews` in `propose.yaml`: `date`, `by` (the owner), `commit` (the full SHA of that commit) and `findings` (the keys decided). Run `validate.py` again: no error. Commit this field alone (a commit cannot name itself).
4. Report: `Review <date> of <ref>: 5 findings · 2 cases modified · 1 internal case · T04 new · commit <sha7>`.
5. **Next steps**, one line each:
   - if a contract changed: in every code repo that uses it, `sync_contracts.py` and commit `contracts/` with `contracts.lock`;
   - the repos whose features changed see it through `status.py --next <repo>` and `show.py --propose <ref> T<NN>`; a blocked plan continues **in a new session**;
   - the person pushes the quality repo's `develop` (the skill never pushes); a blocked feature's repo pushes nothing new.

---

## 5. Anti-patterns

- Deciding a finding without the team, or one repo's finding without the other repos that share it.
- Editing `findings.md` by hand, or leaving a finding read without its row.
- Changing a closed propose outside this skill, or in more than one content commit.
- Reusing an ID, removing a feature or a case instead of removing it through the delta.
- A new feature that depends on one of a later sprint.
- Forgetting to tell the repos to resync a changed contract.
