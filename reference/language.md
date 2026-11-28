# Language rule of the quality plugin

The quality plugin states its own language rule for the documents it produces. It does not depend on any other plugin.

| What | Language |
|---|---|
| What the client sees in `specs/` and the deltas (`spec-deltas/`): Purpose, Scope, domain concepts, requirement statements, case titles, Given/When/Then, design decisions, known defects (`Today`, `Expected`), questions for the client | **Client's language** (`product.yaml` → `language`), non-technical |
| The proposal (`proposal.html`), the quality report (`quality-report.html`) and the client questionnaire | **Client's language** |
| What only the team reads: plans (`docs/plans/<reference>/T<NN>-<name>.md`, header `Language: es \| en`), verification points, a parameter's `Where`, the `Change` column of a spec's History | **The team's language** (`product.yaml` → `team_language`, R86) |
| The manual test script given to whoever tests | Each part in its language: Given/When/Then in the client's, the verification points in the team's |
| Labels: field labels, section headings, IDs, YAML keys and values, file and folder names, test names, `decisions.md` and `findings.md` columns | **English**: the scripts read them |

Rules:

- Case IDs and requirement IDs never change with the language.
- Text quoted from a spec into a plan (a case title, a Given/When/Then line) is copied verbatim, in the client's language, whatever the language of the plan.
- Whoever continues a plan keeps the language recorded in it.
- When the client's language is Spanish, Given/When/Then are written **Dado / Cuando / Entonces**; in English, **Given / When / Then**.
