# specs · sync mode (§7)

Part of the `specs` skill: its §7, kept apart because it is used only when every module is closed and the code may have changed outside the process. The principles of the skill (SKILL.md §0) and its closing rules (§5.5, closing.md) apply here too.

## 7. Sync mode: when the code changed outside the process

When every module is closed, or before `propose` writes a delta on a module:

1. Ask the branch of each repo (normally `develop`; never a working branch, whose changes belong to a propose still in progress).
2. Run `map.py` (re-extract: new entries without module, vanished ones marked `gone`) and `map.py --check --ref <repo>=<branch>` (Evidence whose symbol is gone; files changed since the sha of each `Evidence`). An entry without module that says it arrived in a release came through the process: its plan forgot its `### Entry points`; assign it, no drift to ask about.
3. **Drift report:** one line per module with drift (`DOC: 3 new entries · 1 symbol gone · 2 files changed`), or `No drift.` and nothing else happens.
4. For each flagged requirement, read the code again:
   - **same behaviour, code moved:** update its `Evidence` with the current sha (`<repo>@<sha7> <path>:<line> · <symbol>`); one History row for the sync, `| <today> | sync | re-verified | <IDs> |`;
   - **different behaviour:** ask ("it did X, now it does Y — commit, author, date: intended?"); intended → update the requirement and cases (Evidence with the current sha) and add a row `| <today> | sync | modified outside the process: <what> | <IDs> |`; not intended → a known defect in section 8;
   - **new entry:** assign it to a module and write its requirements and cases as in phase 3, with the grill.
   - **a parameter added, removed or with a new default:** update its item under `### Parameters` (a removed one goes to section 10) and the requirements it affects, and ask its production value;
   - **a shared payload that changed shape** (a field added, renamed or removed in the code that builds it): update its file in `contracts/` in the same commit; the code repos re-sync when their next plan needs it.
5. Run the `spec-verifier` agent on every requirement and case updated in step 4 and handle its verdicts as in §5.5.
6. Summarise for the owner as one table (module · what changed · commit · author · what was done): it was delivered without proposal, tests or report.
