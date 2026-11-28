# propose · features and sprints (§5)

Part of the `propose` skill, kept apart because it is used once, when the cases are drafted and no question is open. The principles of the skill (SKILL.md §0) apply here too. When the order of work is in doubt, data model §5 (state, sprints per repo, choice of the next feature: `show.py --model 5`).

## Splitting

What features and sprints are, their size and their invariants: data model §4.3; the `Feature:` of each case: §4.4.

1. **By cohesion, not by count:** a coherent piece of the behaviour asked for; a big one needs no warning.
2. **By behaviour, never by repo or layer.** A feature lists every repo it touches (`repos`); each repo plans its part. A feature "backend of X" and another "app of X" is wrong.
3. **Dependencies** (`depends_on`) only when a feature needs another's code **in the same repo**; what is shared between repos is already closed in the spec (contracts, verification points).
4. **Sprints that every repo can cover**: each sprint is a version QA can test, so it groups features whose repos can all finish them together.
5. **Names:** `name` in kebab-case, English (it names the plans: `T02-out-of-zone-alert.md`); `description` one or two sentences, internal.

## With the team

Show the split as one table (feature · name · sprint · repos · depends on · cases) and the sprints in one line each. Ask only the doubtful borders, one at a time, with a recommendation and its reason. When it is agreed, write `sprints` and `features` in `propose.yaml` and the `Feature:` lines in the deltas, and run `validate.py <quality repo>`: every case assigned, no cycle, no dependency on a later sprint.

Report it in one line: `Split: 3 features · 2 sprints · S1 T01 T02 · S2 T03 (needs T01)`.

