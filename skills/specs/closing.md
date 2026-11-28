# specs · closing a module (§5.5)

Part of the `specs` skill, kept apart because it is used only when a module's grill is done. The principles of the skill (SKILL.md §0) apply here too.

## 5.5 Closing the module

**Verification first.** Before closing, run the `spec-verifier` agent on the module: give it the quality repo, `<plugin>` and `specs/<PREFIX>.md`. A big module (over ~15 requirements) is verified in groups of IDs (a requirement with its cases, its known defects and the parameters it uses), one agent per group, **in parallel**: they only read. It tries to refute every requirement, every `Expected error` and `Edge case`, every known defect, the parameters and the contracts against the code at the sha of each `Evidence`, and returns a verdict per item. Then:

- **`refuted`:** read the code it quotes. If the spec is wrong, correct it (statement, cases, Evidence) and say so in one line. If the code is what looks wrong, it is a question for the person (intended, or a known defect?), asked as in §5.2.
- **`unclear`:** read the code yourself; if it stays unclear, it becomes an open question (`Ask: owner`, or `Ask: client` if only the client can know).
- After corrections, run it again **only on the IDs that changed, once**; whatever is still in doubt is resolved by reading the code yourself.

Never close a module with a `refuted` item still open, and never overrule the agent without reading the code it quotes.

The module is closed when:

- every map entry of the module cites at least one requirement (`requirements:` in the map);
- every requirement has Statement, Evidence and at least one case;
- the cases that need them have Verification points (draft-rules.md §5.1.1); every parameter the module uses is an item of `### Parameters` with its production value or `Ask: client` (§5.1.2); the non-functional checklist has been gone through (§5.1.3);
- every known defect has `Today`, `Expected`, `Evidence` and its requirement in `Affects`;
- every shared payload has its file in `contracts/` (for a third party with no real response, `thirdparty/<system>/README.md` with `recording: pending`), and every case that depends on one, or on a Spring Cloud Contract, carries its `Contract` line: that is what `show.py <PREFIX>:7` shows (data model §4.11); there is no written section 7;
- no `Ask: owner` question is open (`Ask: client` ones may stay: they are flagged in the map with `client_questions`; so may the `Ask: owner · <MODULE>:` ones the migration left for a module with no spec yet, migrate.md §9.4);
- `validate.py` reports no error for the spec;
- the `spec-verifier` agent's last run on the module left no `refuted` item, and every `unclear` one is resolved or is an open question.

Then check the History has the inventory row the draft wrote (`| <date> | current behaviour | inventory | * |`), set the module `closed` with `closed_on` (and `client_questions`: its open `Ask: client` questions and parameters), run `uv run <plugin>/scripts/client_questions.py <quality repo>`, and commit the module in the quality repo with its contracts (`docs(specs): add the <PREFIX> spec`). The code repos get the contracts through `sync_contracts.py`, which `setup` runs when it prepares the test infrastructure.
