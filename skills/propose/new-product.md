# propose · a new product: the modules and the initial version (§2.4)

Part of the `propose` skill, kept apart because it applies only to the first propose of a product with no code yet (`product.yaml` has `modules: []`). The principles of the skill (SKILL.md §0) apply here too.

## 2.4 A new product

There is nothing to document as it is today: no map, no catalog, no as-built. §2.0–§2.3 do not apply. The first propose is the **initial version** of the product.

1. **Inputs:** the client's requirement documents (usually left in the project's `assets/`) and what the person says. Read them whole; what they do not say is a question (§4), never an assumption.
2. **The modules.** Propose them from the client's functional areas (menu options, business processes, roles) following [modules.md](../../reference/modules.md): one table, then the doubtful borders one by one. The repos and platforms come from `product.yaml`. When approved, write `product.yaml` → `modules` in its own commit.
3. **One propose, one delta per module.** Open it as in §1 (for example `<yyyymmdd>-version-inicial`), with one `spec-deltas/delta_<PREFIX>.md` per module (data model §4.4). Planned versions: the first version of each repo (normally `1.0.0`), asked.
4. **Each delta starts with its `### Purpose` and `### Scope`** (client's language): the merge writes them as sections 1 and 2 of the module's new spec on delivery.
5. **Everything is new:** new requirements with their cases; no modified or removed items and no regression. `Evidence` is written when each requirement is implemented, as in any propose.
6. **The skeleton feature.** The split (§5) starts with `T01` in `S1`, named for example `skeleton`, listing every repo: the project's structure, build, test infrastructure (JUnit XML with case IDs, contracts as test resources, the suite runnable locally from `CLAUDE.md`, stack annex) and the quality block of each repo's `CLAUDE.md`. It has no cases (`validate` only warns), and every other feature `depends_on: [T01]`, so in each repo nothing starts before its skeleton is `Implemented`.
7. Everything else of the skill applies as is: writing rules, questions one at a time, platforms and modes, verification points and contracts, features and sprints, internal review, closing and the proposal.

The catalog is born when this release is delivered. After that, the `specs` skill builds the product map from the code (map only), and every later propose follows the normal path.
