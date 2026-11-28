# propose · writing rules and edge-case categories (§3.2)

Part of the `propose` skill, kept apart because it is read when the cases are drafted and again in the internal review (§6.1). The principles of the skill (SKILL.md §0) apply here too.

## Writing rules

- **One behaviour per case.** If the "Then" carries an "and also" that could be verified separately, it is two cases, unless both are inseparable ("sees message X and does not get in").
- **Concrete data.** "After 5 failed attempts", not "after several attempts". "Locked for 15 minutes", not "for a while".
- **No technical detail** in title or Given/When/Then: no HTTP codes, tables, endpoints or classes. The client has to understand the case.
- **Products without a user interface** (middlewares, integrations, infrastructure): the actor is the system or whoever consumes the result, and the "Then" is the business effect the client sees.
- **Visible texts in quotes** when the exact text matters ("Credenciales incorrectas").
- **"Given" is a state, not an action.** "Un usuario con la cuenta bloqueada", not "el usuario bloquea su cuenta".
- **Never "to be defined".** An undecided behaviour is an open question, never a case.
- **A modified case is a patch:** write only what changes (a `Then`, a `Verification`, a point) and its `Change`; what is not written stays as the catalog has it. To take a `High` case back to normal, `Priority: Normal`; to delete a field, `<Label>: (removed)`.
- **The default is not written:** no `Status`, no `Priority: Normal` in a new case; `Type` always.
- **Granularity for testing.** A case is fully verifiable on each of its platforms, by tests or by hand, never half and half. If part of a behaviour can only be checked by hand (real hardware, for example), split it into two cases.

## Edge-case categories

Go through the list and propose cases only for the categories that apply, never one per category "for the sake of it".

| Category | Examples |
|---|---|
| Connectivity | No connection, connection dropping halfway, slow response |
| Empty data and limits | Empty list, empty field, maximum characters, zero, negatives, boundary dates |
| Input format | Leading/trailing spaces, upper case, accents, special characters, date or number formats |
| Permissions and account states | User without permission, expired session, locked or inactive account |
| Repetition and concurrency | Double tap, resending the same data, two users editing at the same time |
| Intermediate states | Process half done, app sent to background, closing during the operation |
| Time | Expirations, day changes, time zones, retries |
| Platform | Native permissions denied (camera, location, notifications), minimum OS versions |
| Integrations | The external system does not respond, returns an error or returns unexpected data |
