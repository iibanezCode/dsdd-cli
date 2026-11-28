# plan · Stage A: discovery and closing decisions (§3)

Part of the `plan` skill, kept apart because it runs once, at the beginning of a plan; a plan already in Stage B does not need it. The principles of the skill (SKILL.md §1) apply here too.

## Stage A — Discovery and closing decisions (once, at the beginning)

**The skeleton feature of a new product** (the repo exists but has no code yet; usually `T01`, with no cases): there is nothing to audit, so step 1 becomes the phases that build the project following the Batura standards of its stack (`batura-standards`), the `CLAUDE.md` from [claude-md-template.md](../../reference/claude-md-template.md) with the quality block, `docs/plans/` (this plan included), the test infrastructure of the stack annex §9 (JUnit XML, the case ID in test names, annex §5) and the full-suite commands in `CLAUDE.md` → *Testing*, verified by running them. Their Stage B follows the light format like any other phase (new files as skeletons with their signatures). Once it is implemented, the person runs `/batura-quality:setup` to audit the repo.

0. **Read the shared context of this repo:** `docs/plans/<reference>/_decisions.md` (technical decisions earlier features took for every feature) and `_findings.md` (what is already recorded, so it is not recorded twice). Both are short; never read another feature's plan.
1. **Code audit, by the session itself** (no agent). Start from this feature's cases (`show.py <quality repo> --propose <reference> T<NN>`) whose `Verification` includes this repo's platforms, and from their verification points and contracts. Grep the repo to locate where each case is implemented and every point the feature touches, then Read only those line ranges: identify what would fail at runtime (not only what blocks at compile time) and confirm what already works. Always `file:line` and the symbol, never from memory, never whole files.
2. **First version of the plan** with:
   - a summary of the audit (what blocks, what would break, what already works);
   - an **"Open decisions"** section, numbered, each with its question and, if applicable, a recommendation and its reason;
   - the **skeleton of phases** (name and one-sentence "why", no code yet). **Every case of this repo is assigned to a phase**;
   - every finding met in the audit recorded in `_findings.md` (SKILL.md §7), never decided here.
3. **Close the decisions with the person, one at a time**, as every skill does: your recommendation and its reason first, then the question; record the answer and go on to the next. Each answer goes immediately into **"Decisions closed during design"**: the statement, what was decided, whether it deviates from the recommendation, and the date. A decision that also binds other features of this repo (a storage format, a shared component) goes to `_decisions.md` instead, as `T<NN>-D<n>` (data model §4.7), and the plan points to it.
4. Repeat until no open decision blocks the phase-by-phase detail. Questions that depend on third parties are recorded as explicit pending items, not forced.
5. Mark Stage A `Done` for every phase in the status table.
