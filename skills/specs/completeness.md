# specs · phase 4: completeness, and the client's answers (§6)

Part of the `specs` skill, kept apart because it is used only when every module of the inventory is closed, and when the client's answers come back. The principles of the skill (SKILL.md §0) apply here too.

## 6. Phase 4 · completeness, and the client's answers

- `uv run <plugin>/scripts/map.py <quality repo> --check`: every entry has a module or is ignored; every entry of a closed module cites requirements that exist; every Evidence exists at its sha, and its symbol is still on the current branch; no entry cites a requirement of another module. Ask about whatever is left over.
- `specs/_client-questions.md` is for the owner to send; **Claude never sends it**.
- **When the answers come back:** apply each one (an intended behaviour turns a known defect into a case under its requirement, or a case into a known defect; a new rule becomes a requirement or a design decision with `Source: client <date>`; a production value goes to its parameter's `Production`), remove the question from section 9 and add its History row (`| <today> | owner | answered <ID> → <where> | <ID> |`, which keeps the ID), regenerate the questionnaire, commit.

Summarise as one table, a row per module (cases · Automated / Manual · High · known defects · client questions · tests to link or classify), plus one line with the parameters whose production value is still asked to the client, and the next step.
