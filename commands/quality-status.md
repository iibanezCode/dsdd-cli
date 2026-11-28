---
description: Dónde está una propose o una entrega del proceso de calidad, qué feature toca en cada repo y qué toca después
argument-hint: "[<propose-reference> | --next <repo> [<propose-reference>] | --release <release-id>]"
---

Show where the quality process stands and what comes next.

1. Find the product's quality repo: it is a sibling of the current code repo (`../<product>-quality`), named in the quality block of this repo's `CLAUDE.md`; or the current folder if it is the quality repo itself. If it is not cloned, say so and stop.
2. Run the status script of the `batura-quality` plugin (`${CLAUDE_PLUGIN_ROOT}`):

   ```
   uv run ${CLAUDE_PLUGIN_ROOT}/scripts/status.py <quality repo> $ARGUMENTS
   ```

   If `uv` is not available, use `python3` (it needs PyYAML installed). The script fetches each code repo and derives the state of each feature from the plans on the remote branches, never written by hand (the rule is data model §5).
3. Report its output as it is, in the user's language, without re-interpreting it: for a propose, its sprints with each feature's state per repo (`Pending` · `Planning` · `Planned` · `Implemented`, with date and author), which sprint each repo has closed, the findings not reviewed (blocking ones first), and the next step with the skill that does it. If the script reports a problem with the files, suggest running `validate.py`.

For a release (`--release <id>`), it also says which features are not `Implemented` at the commit `release.yaml` records for each repo (they block), warns of a propose taken out of the release (`removed`) whose code is in a recorded commit, and prints the moment of `deliver` the release is in and the next one (prepare · automated · manual · closing): report that line as it is, since each moment is done in its own session.

With no argument, the script lists every open propose and planned release of the product, the deferred findings, the pending work and the smoke budget. `--next <repo>` says which feature to plan next in that repo, and why, skipping the features someone already took on a working branch (it lists them, and warns if one has plans on two branches).
