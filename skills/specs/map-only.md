# specs · map only: a new product after its first delivery (§1)

Part of the `specs` skill, kept apart because it applies once per product: when the catalog was born from the first release of a new product (its modules have specs, written by the merge) and there is no `specs/_map.yaml` yet. The principles of the skill (SKILL.md §0) apply here too.

There is nothing to draft or grill: the specs were written by the initial version and their `Evidence` when each requirement was implemented. This pass only builds the map, so that `propose` can detect drift and the sync mode works as in any other product. No `repo-analyst`, `spec-drafter` or `spec-verifier`.

1. **Each repo on the branch that was delivered** (`release.yaml` of the first release, data model §4.8: `show.py --model 4.8`), with a clean working tree.
2. Run `uv run <plugin>/scripts/map.py <quality repo>`: it extracts the entry points, records the baseline and lists every module of `product.yaml` as `pending`.
3. **Assign every entry** (data model §4.15): to the module and requirements whose `Evidence` points to its symbol or file; entities to the module that owns them; technical entries as `ignored: <reason>`. An entry with behaviour visible to the client that no requirement covers is asked, one at a time: a missing case (it goes to a small propose, never straight into the catalog) or something technical.
4. Set every module `closed` in the map with today's date, then run `uv run <plugin>/scripts/map.py <quality repo> --check` and `validate.py`. An `Evidence` that points to nothing is fixed in the spec with the person.
5. Commit the map in the quality repo and report it in one line: `Map: <n> entries · <n> ignored · <n> asked · modules closed · commit <sha7>`.
