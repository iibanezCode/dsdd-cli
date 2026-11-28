# `CLAUDE.md` of a code repo — template

> Used by the `specs` skill (phase 0) for every repo of the product that has no `CLAUDE.md`, and to propose what is missing in one that has. Design notes §15.6.

## Rules

1. **`CLAUDE.md` says how to work on the code; specs say what the product does.** No functional behaviour here: it lives in `specs/` of the quality repo. About 150 lines at most: it loads in every session. Written in English.
2. **The *Testing* section is what the quality process runs** (R36): full-suite commands of every level, prerequisites and where the JUnit XML lands, all verified. It is the only place where this lives.
3. **Written without asking:** what the repo's files show (build files, `package.json`, pipelines, Dockerfile, folder layout, test setup, code patterns).
4. **Commands are verified or marked.** Claude runs only harmless ones (install, local build, local tests, lint), never deployments or anything against a remote environment, and marks each command `(verified)` or `(not verified)`.
5. **Asked, one question at a time:** business purpose, environments and how a change reaches each one, unwritten knowledge (gotchas), consumers the code does not reveal.
6. **Never written:** secrets, credentials, contents of production configuration files, client data. At most the names of environment variables.
7. **An existing `CLAUDE.md` is never rewritten.** Claude compares it with this template, proposes the missing parts as a diff and waits for approval. The fixed blocks are added if missing; everything the team wrote stays.
8. **Repos with no product code** (compose, nginx, scripts) use the template without `Architecture` and `Testing`.
9. **Git:** on the repo's `feature/quality-setup` branch, one commit (`docs: add CLAUDE.md` or `docs: complete CLAUDE.md`), never AI attribution.

## Template

````markdown
# <repo>

## Batura Standards

Before doing anything in this project (reading code, planning, editing or committing), load the guidelines from the `batura-standards` plugin:

1. Invoke the `batura-standards:batura-general` skill.
2. Invoke the skill for this project's stack: `batura-standards:batura-<stack>`.

If the plugin is not available, say so and ask for it to be installed (see the claude-mds README) before continuing.

## Quality process (batura-quality)

- Quality repo: `<product>-quality` (<url>), cloned next to this repo.
- No implementation of a feature without its plan in `Closed` status; see the `plan` skill of `batura-quality`.
- Plans in `docs/plans/<propose>/` (one per feature, `T01-<name>.md`, with `_decisions.md` and `_findings.md`); `contracts/` is a read-only copy of the quality repo's.

## Overview

<What this repo is, for which product and client, in two or three sentences.>
<Its role among the product's repos: which sibling repos exist and what each one does; which platforms this repo serves.>

## Commands

```bash
<install>          # (verified)
<run locally>      # (verified)
<build>            # (verified)
<all tests>        # (verified) — needs Docker / an emulator if so
<one test class>   # (not verified)
<lint>             # (verified)
```

## Architecture

- **Stack:** <language, framework and versions>
- **Layout:** <the source folders that matter and what goes in each>
- **Patterns:** <how a feature is structured, naming, where business rules live>
- **Cross-cutting:** <authentication and roles, multi-tenancy, i18n, error handling>

## Integrations

- **Product repos:** <which it calls or serves, API base path, `contracts/`>
- **External services:** <ERP, mail, push, storage… names only>

## Configuration and environments

- **Profiles / env files:** <names>
- **Environment variables:** <names only, never values>
- **Environments:** <dev / pre / prod and how a change reaches each one: pipeline, Jenkins, manual>

## Testing

<The quality process runs the tests from this section (deliver, setup), so it must be exact:>
- **Full suite:** <every command, one per level (unit, integration, instrumented…)>  # (verified)
- **Prerequisites:** <Docker running, Chrome headless, an emulator image…>
- **JUnit XML:** <where each level leaves it, as a path or glob: build/test-results/**/*.xml>
- **Case IDs:** <how a test carries its case ID here (stack annex §5)>
- **State:** <e.g. "2 tests; almost no coverage">

## Gotchas

- <Non-obvious things that cost time.>
````
