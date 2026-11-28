# plan · Persisted data changes (§8)

Part of the `plan` skill, kept apart because it applies only when a phase changes persisted data (schema, migrations, stored formats). The principles of the skill (SKILL.md §1) and the definition of `Detailed` (§4.2) apply here too.

## 8. Persisted data changes

Applies to any phase that changes the shape or content of data that survives a deployment: a server DB schema, an app's local DB, browser storage, infrastructure state. Tools and test rules per technology are in the stack annex §3. Common rules:

- **Order the changes by their real order of application**, not by the order in which the phases were written. Review and reorder every new change each time a phase is added or reordered.
- **Check the real latest version of the schema in the repo** before assigning the next one; something may have been merged meanwhile.
- **Transform the data before deleting.** The copy or transformation always goes before removing the old structure, in the same change if the tool allows it.
- **Take into account which version the change is applied from.** An environment or a device may be several versions behind; the change works from any version still in use.
- **Follow the repo's convention**, verified on a real recent change, not a generic template.
- **One change per schema modification** is the default. Consolidating several phases into one change is a deviation decided explicitly with the person and recorded with date, reason and its risk (an error in any fragment blocks the tests of every phase).
- **Update the seed and development data** if a new flow needs something to be tested by hand.
