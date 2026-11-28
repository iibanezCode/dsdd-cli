# plan · checklist before marking a phase `Detailed` (§11)

Part of the `plan` skill, kept apart because it is used at one moment: right before a phase is marked `Detailed`. The principles of the skill (SKILL.md §1) apply here too.

## 11. Checklist before marking a phase `Detailed`

- [ ] Is every "current state" a `<path>:<lines> · <symbol>` read in this session, and do those lines hold that symbol and the behaviour described?
- [ ] Is every change one line on those lines, precise enough to apply without guessing (no "adapt", "handle", "etc.")?
- [ ] Is only what must be literal literal (migrations and contracts, in full), and is every new file a skeleton with its signatures?
- [ ] Did every new piece first check by grep that nothing equivalent exists?
- [ ] Are the call sites and tests broken by each signature change listed, with the exact number found?
- [ ] Are cross-dependencies with other phases recorded in both places?
- [ ] Was the real security or permission mechanism verified if the phase adds something that must be protected (the stack annex §2)?
- [ ] Does the phase list its cases (implements, only of this feature, and regression) by ID, with the mode the propose closed for this repo's platforms?
- [ ] Does every new test carry exactly one case ID at the start of its name, at every level the stack annex §4 requires?
- [ ] Are the existing affected tests named (file and test)?
- [ ] Is the manual checklist a list of case IDs?
- [ ] Do tests that use a shared payload read it from `contracts/`?
- [ ] If it changes persisted data: were §8 and the stack annex §3 applied?
- [ ] If it touches a surface used outside the propose: was §9 applied and the coordination recorded?
- [ ] If it needs a behaviour, contract or verification point of the spec to change, or cannot automate an `Automated` case: is it a finding in `_findings.md` (§7)?
- [ ] Does a decision that binds other features of this repo live in `_decisions.md`?
- [ ] Is every finding that contradicts the previous plan marked (`CONFLICT FOUND` / `CONFLICT FOUND AND CLOSED`)?
