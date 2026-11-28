# deliver · the manual moment

Read when the moment *manual* starts (SKILL.md §1). One or several sessions (one per platform, or per person testing); each starts from `record_result.py --pending`, so nothing is lost between them.

## 4.1 Recording a result

Nobody edits `results.yaml` by hand (R39). Every result goes through:

```
uv run <plugin>/scripts/record_result.py <quality repo> <release-id> <case> <platform> OK|KO|Blocked [--issue <ticket>] [--note "…"]
```

Date today, the person from git, checked against the matrix. `--pending` lists what is left. A KO needs its ticket; a Blocked, why. A `Skipped (owner)` check is not pending; an Automated check is never recorded here (its result comes from the runs).

## 4.2 Dictated by blocks (the default)

QA tests with `manual-script.md` (by platform and module, with each case's Given/When/Then and verification points), on the build, devices and variations of the stack annex §7 and dictates the results by module or platform: "INC-011 web OK, INC-025 web OK, LOGIN-001 web KO, does not log in, JIRA-12".

- Record each one at once, then read back what was written as **one table** (case · platform · result · ticket) and one line of what is left: `Web: 9 recorded · 6 left`.
- Ask only for what is missing (the ticket of a KO, the reason of a Blocked), one question at a time.
- A case named ambiguously (no platform, an ID that is not a check) is asked, never guessed.

## 4.3 Guided, compact (only if the person asks)

Walk the pending checks platform by platform and module by module, **one line per case** and its options, nothing else:

`[3/18] Android · INC-025 · Adjuntar una foto desde la cámara — OK · KO · Blocked · skip`

Show the Given/When/Then and the verification points only if the person asks for them (`show.py <quality repo> --propose <ref> INC-025`, or the script's block). Record each answer at once and confirm in one line: `INC-025 Android: OK · 15 left`.

## 4.4 Repeating and pausing

- **Repeating a test** after a fix is a new result: the previous line is never edited or removed, and the last execution wins. Device and OS go in `--note` when they matter.
- After a branch moves, the owner says by word which manual checks are repeated (R76); the others stay.
- **Pause and resume** at any moment. When nothing is pending, commit the release folder and close the moment (SKILL.md §1).
