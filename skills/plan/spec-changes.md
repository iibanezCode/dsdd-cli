# plan · Findings and spec changes (§7)

Part of the `plan` skill, kept apart because it applies only when planning or implementing meets something the plan cannot decide alone. The principles of the skill (SKILL.md §1) and the definition of `Detailed` (§4.2) apply here too. Data model §4.7.

## 7. Findings and spec changes

The propose is frozen once closed: a plan never edits its deltas, its contracts or its features, and never writes in the quality repo. What the plan cannot decide alone is a **finding** of this repo, decided later by the team in a `propose-review`.

1. **Which type:**
   - `spec-change`: a behaviour of the spec is not achievable as written (technical limit, conflict with another rule, a cost far above what was expected), a case is wrong or must be split, or a contract or verification point has to change.
   - `internal-case`: a part the feature touches has no case, even with no change the client sees (also an existing test that maps to no case).
   - `not-automatable`: a case closed as `Automated` on this repo's platform that tests cannot cover entirely.
   - `defect`: a defect or weakness seen in the code, outside the feature.
2. **Record it** as a new row of `docs/plans/<reference>/_findings.md` in this repo (create it with its header if missing): `| T<NN>-F<n> | <type> | yes/no | <one line> | <path:line> |`. `T<NN>` is this feature, `<n>` the next number of this feature's findings, so two branches never number alike. Rows are never changed or removed. Commit it with the plan, on `feature/<reference>`.
3. **Blocks?** `yes` when the feature cannot go on without a decision. Mark it in the plan as `CONFLICT FOUND` with the finding's ID, stop the affected phase and tell the person to push `feature/<reference>` (`findings.py` reads the remote branches): the team runs a `propose-review` (`/batura-quality:propose-review`) before this feature continues. A blocking finding stops only this feature (`status.py --next` lists it with it). `no`: the plan goes on as the spec says (the mode stays as closed, the defect is not addressed) and the review decides later.
4. Confirm it in one line: `T02-F1 (spec-change, blocks): INC-026 cannot count uploads in progress · src/…/PhotoService.kt:41`.

A behaviour different from the spec is never implemented silently, and a finding is never decided between plans.
