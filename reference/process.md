# The quality process in one page

The process follows the life of a **propose**: one request of the client, split into **features** (`T01`, `T02`…, units of work planned and implemented one at a time in each repo) grouped in internal **sprints** (`S1`, `S2`…), and delivered whole. Each step is one skill of the `batura-quality` plugin; they share the files described in [data-model.md](data-model.md) and never call each other. `/quality-status` says where a propose is and what comes next.

```
setup ─▶ specs ─▶ propose ─▶ ┌ plan ─▶ (implementation) ┐ ─▶ deliver
                              └──── per feature, per repo ─┘
                                  propose-review (by hand: end of a sprint, or a blocking finding)
```

`specs` runs again, in sync mode, whenever the code changed outside the process; `propose` checks the drift of the modules it touches before writing a delta.

**Two ways in.** A product **with code** gets its specs from `specs` (as-built, from the code) before its first propose. A **new product** has no code to document: `setup` creates only the quality repo, the first `propose` proposes the modules and opens the initial version as one propose with one delta per module and, in each repo, a skeleton feature the others depend on, the catalog is born when that release is delivered, and then `specs` builds only the product map. From there both follow the same path.

| Step | Skill | Starts when | Leaves |
|---|---|---|---|
| 0 | `setup` | A product adopts the process or adds a repo (launched by hand: `/batura-quality:setup`) | Quality repo, `product.yaml`; with code: tests named after cases, test infrastructure, invokes `specs`; new product: only the quality repo |
| 0 | `specs` | A product with code has no spec, an inventory is half done, the code changed outside the process, a new product was first delivered (map only), or a product's specs are still in format 1 (migration, once it has no open 0.5.x propose) | `CLAUDE.md` of each repo, the product map, modules, as-built specs closed module by module with the grill, test classification, client questionnaire |
| 1 | `propose` | A client asks for something, or a new product starts (modules and initial version) | Propose folder: one spec delta per module, features and sprints, decisions, contracts, proposal; closed with the team and then frozen |
| 2 | `plan` | The propose is closed; `status.py --next <repo>` picks the feature | On the propose's branch `feature/<ref>` of the repo: one plan per feature, until `Closed`; findings go to the repo's `_findings.md` |
| 3 | *(implementation)* | The feature's plan is `Closed` (its phases verified again if the code moved) | Code and tests with case IDs on `feature/<ref>`; `Implemented on` and the plan's `### Evidence` block at the end; when a sprint is closed in the repo, the person merges the branch into `develop` (`--no-ff`) |
| — | `propose-review` | Launched by hand by the team, at the end of a sprint or when a finding blocks | The findings of every repo decided; deltas, features and contracts changed in one commit |
| 4 | `deliver` | The proposes to deliver are closed and every feature is `Implemented` in every repo, on `develop` (and at the commit delivered) | In four moments, each in its own session (prepare · automated · manual · closing): release folder with the commit of `develop` in each repo, test results, manual script and results, coverage; when the delivery rules hold and every finding is reviewed, the `Evidence` of the plans copied into the deltas, specs merged into the catalog, quality report, release delivered, and one pull request per code repo from `develop` to `main` |

## Principles that hold everywhere

1. **The spec catalog is the central asset.** One spec per module (`specs/<PREFIX>.md`, format 2), shared by every repo; requirements with a one-sentence client-language statement and the evidence of where the code decides them and, under them, verifiable cases in Given/When/Then; known defects listed apart; one History table per module.
2. **The client does not block.** The team decides; the owner closes the cases; the proposal recommends a review; changes are communicated without waiting; delivering with a known issue is the owner's decision.
3. **Everything shared is closed in the propose, and then frozen.** Platforms, modes, verification points, contracts, features and sprints; from the plan onwards each person works on their own repo, and only `propose-review` changes a closed propose.
4. **Nothing is implemented until the feature's plan is `Closed`.** One feature at a time per repo, on the propose's branch `feature/<ref>`; its state is derived from the plans on that branch (else `develop`) and the other remote branches, never written by hand.
5. **Every test that counts carries the ID of its case**, in its name or, for an existing test that keeps its name, through a link (`specs/_tests.yaml`). Results count by the exact commit of `develop` recorded in the release, never by tag.
6. **The report never promises more than what was tested.** It is generated from recorded results, never from written cases.
7. **Never AI attribution.** No commit, pull request, file or document of the process credits an AI: no `Co-Authored-By: Claude …` trailer, no "Generated with Claude Code", no "with Claude" or "via Claude" notes, in code repos and in the quality repo alike. Authorship is the person's. Commits follow Conventional Commits.

## Branches

- **Code repos:** one person per repo and propose; one branch `feature/<ref>` per propose with all its features (plans, findings, code). The person pushes it at its milestones and merges it into `develop` (`--no-ff`, no pull request) at the end of each sprint; QA tests on `develop`. `develop` is what is delivered, and the closing of `deliver` opens one pull request per repo from `develop` to `main`. No `release/` branches or tags.
- **Quality repo:** everyone works on `develop`, with no branches (the only exception to GitFlow); each skill runs `git pull` before reading or writing it, and the person pushes.
- **The skills never push.**

## Where things live

- **Quality repo** (`<product>-quality`, cloned as a sibling of the code repos): `product.yaml`, `specs/` (with the map `_map.yaml`), `contracts/`, `e2e/`, `propose/`, `release/`.
- **Each code repo:** `docs/plans/<propose>/` (one plan per feature, `_decisions.md`, `_findings.md`), and a read-only `contracts/` copy with its `contracts.lock`.
- **The plugin:** this reference folder (data model, language rule, stack annexes), the skills, the `/quality-status` command, the scripts, the HTML templates; six agents: `repo-analyst` and `spec-drafter` (they read the code for `specs`, so the session that interviews does not), the read-only verifiers `spec-verifier` (a spec against the code, used by `specs`) and `plan-verifier` (a plan against the code, once before closing it, used by `plan`), `suite-runner` (runs one repo's full suite for `deliver` and returns one line, so the build output never enters the session), and `spec-migration-reviewer` (read only: a module's hidden rules when its specs move to format 2); `repo-analyst` runs on Haiku and the other five on Sonnet, never on the session's model (R68); and the hooks (`hooks/`): Claude Code blocks editing by hand the files only scripts write (a propose's `findings.md` included, written by `findings.py --record`) and the code repos' `contracts/` copy, blocks commits, tags and pull requests with AI attribution, validates a spec or delta right after each edit (only the errors the edit introduced), and, at the start of a session, warns if the quality repo is behind its remote or has unpushed commits.

## Scripts

The mechanical work is done by the scripts in the plugin's `scripts/` folder, run with `uv run <plugin>/scripts/<name>.py` (or `python3` with PyYAML installed). They never push, never commit and never touch a repo outside the product.

What each one does and checks: [data model §7](data-model.md#7-checks-scripts).
