# specs · the rules of the as-built draft (§5.1)

Part of the `specs` skill: its §5.1 to §5.1.3, kept apart because only two moments need them. The `spec-drafter` agent follows them to write a module's draft; the session running the skill reads them to review a draft (or to write one itself when no agent is available). The principles of the skill (SKILL.md §0) apply here too.

## 5.1 The draft

`specs/<PREFIX>.md` from the code of **every repo** involved. **Every format** (header, sections, fields of each item) is the data model's §4.2 and §4.18: follow them literally; below is only how to fill them.

- **Scope** points to the other modules for what it excludes. **Domain** gets the module's concepts and states, and `### Parameters` (§5.1.2).
- **Requirements** (sections 4 and 5): one per user action or flow and one per business rule that spans actions; section 4 functional (a presentation agreed with the client too), section 5 non-functional from the checklist of §5.1.3. Statement normative ("DEBE"); `Evidence` at the sha of the map's baseline. There is no Detail: what the code does is read in the code from the Evidence; a business rule that matters is a case or goes in the Statement; a configurable value is a parameter; a payload is a contract.
- **Cases** under each requirement: at least one `Success`, one `Expected error` per distinct error outcome the user sees, `Edge case`s for the limits that matter.

  | Situation | Rule |
  |---|---|
  | Form validations | Same visible outcome with different data → one case; different outcome or message → separate cases |
  | HTTP error codes | One `Expected error` case per outcome the user or API consumer sees; the rest stays in the code (no hand-written table) |
  | Screen states | A case only if the state is agreed and specific; the generic spinner is one requirement of `GEN` |
  | Permissions | One case per role × action where the outcome changes; denied is `Expected error` |
  | Several platforms, same behaviour | One case listing them in `Verification` |
  | Different behaviour per platform | Separate cases |
  | Jobs and loaders | Cases on `Backend`, worded as an observable outcome |
  | Defects found | One known defect each, in section 8 (below) |

  Two cases always tested and failing together are one; if splitting gives near-identical tests, the cases are too fine.
- **Verification:** the platforms where the behaviour is seen (front end `Web`, API and jobs `Backend`, hybrid apps per R26) with their mode (data model §4.18).
- **Verification points:** what the person checks on each platform (§5.1.1).
- **Priority** is set by the session after the grill, without asking (§5.3).
- **Known defects** (section 8): what is wrong today; its `Evidence` points to the defective code.
- **Design decisions** only when the why is not obvious or comes from outside.
- **Contracts:** section 7 is never written: `show.py <quality repo> <PREFIX>:7` generates it from the map and the cases' `Contract` lines. Endpoints are in the map; a Spring Cloud Contract is cited from the case (`` `<repo>:<path>` ``), and one that differs from the code is a known defect or an open question. **Every shared payload that is not REST** (§3 step 2) gets its file in the quality repo's `contracts/` (data model §4.11), the same file the tests of every repo will read:
  - **Between the product's repos** (`push/`, `events/`, `files/`): an example JSON (or file) with the real field names, taken from the code that builds it (the DTO, the serializer, the map that is sent), and realistic values taken from existing test fixtures, seed data or the code; never production data. A field whose meaning or values the code does not make clear is an open question.
  - **With third parties** (`thirdparty/<system>/`): the recorded responses **only if a real one already exists** in the repos (test fixtures, recorded mocks); otherwise `thirdparty/<system>/README.md` names the system and its calls and says `recording: pending`: recordings come from the third party's real staging when an e2e environment needs them (stack annex `e2e.md`), never invented. An analytics event catalogue (names and parameters the apps send) is a payload too: its file goes here.
  - The cases whose behaviour depends on a payload or on a Spring Cloud Contract carry its `Contract` line (data model §4.18). Files and folders are named by system (§4.11, *Names*).
- **Open questions:** everything not confirmed, `Ask: owner` until it is asked. Before drafting, `git grep -n "Ask: owner · <PREFIX>:" specs/`: the rules the migration to format 2 left in other modules for this one (migrate.md §9.4); each becomes this module's case, Statement or parameter, and its question is removed from the other spec with a History row there (`answered <ID> → <PREFIX>-…`).
- While writing the cases, **note which existing test covers each one** (one case, several, none, technical): it is the classification of §5.4.

### 5.1.1 Verification points (R41)

The manual script of every delivery shows them under each case: they say what to look at, where Given/When/Then says what happens. One sub-item per platform, internal, concrete and observable (a field, a message, a state in the database, a file):

```markdown
- **Verification points** (internal):
  - Web: the order detail shows the photo thumbnail; clicking it opens it full size
  - Android: the camera permission is asked once; denied → the "Sin permiso de cámara" message
  - iOS: same as Android; the photo keeps its orientation
```

Required where data model §4.18 says; on a case Manual on more than one platform, say what differs, or "same as <platform>". Device-dependent means camera, files, permissions, push, location, Bluetooth, background, offline, deep links (stack annex §10): `validate` cannot see it, so those are yours to check.

### 5.1.2 Parameters (R42)

Behaviour that depends on a value someone can change without a release is not stated as a constant. For every parameter the module uses (the phase 1 reports list them; the code has the rest):

- an item under `### Parameters` of section 3 (data model §4.2);
- a parameter that several modules read lives in one of them (the one that reads it, or `GEN`), its `Affects` pointing to the requirements of all;
- the requirement's Statement says the behaviour is configurable ("El enlace caduca (configurable)"); its Evidence points to where the value is read, not to the file that sets it;
- the cases use the production value, or name the parameter when it varies ("el máximo de fotos configurado para la empresa");
- the **production value** is asked to the owner (§4.2: never read from production; "I don't know" → `Ask: client`);
- a parameter that varies per company or tenant is said so, and the cases cover the behaviours that differ, not each value.

In sync mode, a parameter whose default changed is drift like any other behaviour change.

### 5.1.3 Non-functional checklist (R43)

Go through the list for every module and, for the product-wide items, for `GEN`. Each item found in the code becomes a `Non-functional` requirement in section 5 with its Evidence (and cases where it is verifiable); each item that matters to the module and is **absent** from the code becomes a question ("no upload size limit: intended?"), never a silent omission. Items that do not apply are skipped.

| Area | What to look for |
|---|---|
| Session and access | token or session expiration, refresh, logout on all devices, password policy, lockout, single session |
| Limits | upload size and types, page sizes, maximum items, request timeouts, rate limits |
| Connectivity | what the app does offline or with a slow network, retries, queued actions, conflict on reconnect |
| Data lifetime | retention and cleanup jobs, soft vs hard delete, backups the product relies on, exports |
| Traceability | audit logs of who did what, history kept for the client |
| Privacy and security | personal data shown or exported, masking, encryption at rest on the device, permissions requested |
| Performance | lists or reports with known volume, slow jobs and their schedule, timeouts the user sees |
| Compatibility | minimum Android and iOS versions, supported browsers, old app versions still accepted by the backend (forced update) |
| Language and region | languages of the interface and of emails or push, date, number and time zone formats |
