# Stack annex — React Native

Stack annex of the quality process. The stage skills are stack-agnostic and refer here as "the stack annex §N". Every stack annex has the same sections. This annex is short: Batura's React Native conventions are still being written.

## 1. Stack in short

- React Native with TypeScript, Jest for tests (`__tests__/` or `*.test.ts(x)`), React Native Testing Library for components.
- Native shells in `ios/` and `android/`; distribution with fastlane.

## 2. Conflict questions

Conflict questions: session and deep links; permissions denied on each platform; behaviour with the app in background or killed; old app versions still installed when the backend changes; payloads that are not REST come from `contracts/`.

## 3. Persisted data changes

- AsyncStorage and secure storage keys: read-old/write-new, or an explicit decision to lose the old value.
- SQLite or a local database library: versioned migrations from every shipped version, tested.

## 4. Test levels

| Level | Where | How it runs | What it verifies |
|---|---|---|---|
| Unit and component tests | `__tests__/`, `*.test.ts(x)` | `npx jest` | Logic, hooks, components with mocked native modules |
| End-to-end | Quality repo `e2e/` | Stack annex `e2e` | Whole flows (native e2e tool still to be chosen) |

## 5. Case ID in test names

- The ID at the start of the `it`/`test` title, never in the `describe`: `it('LOGIN-003 locks the account after five failed attempts', ...)`.
- One case ID per test. `test.each`: the ID in each generated title.

## 6. Running the tests and collecting results

- `npx jest --ci --reporters=default --reporters=jest-junit` on the commit of the branch recorded in `release.yaml`, with a clean working tree.
- **Platforms of a run:** Jest results count for `iOS` and `Android` for logic; native behaviour stays manual.

## 7. Manual verification

Staging build per platform (TestFlight / Firebase App Distribution); permissions denied, offline, background and killed app, push in every app state. One line per case and platform in `results.yaml`.

## 8. Deployment and distribution

- **Version file:** `version` in `package.json` and the native versions, read by `propose` when the repo has no tags.

## 9. Setup

1. Install `jest-junit` and check that `jest --ci` runs headless.
2. **Contracts:** `require('../contracts/push/sensor-out-of-zone.json')` from the tests.
3. **Sample test** with a case ID; check that the ID appears in the XML.
4. **`CLAUDE.md` → Testing:** the Jest command and where the XML lands, verified by running it.

## 10. Entry points (product map)

What `map.py` extracts from a repo of this stack (keys of data model §4.15):

| Kind | Found in | Key |
|---|---|---|
| screen | React Navigation `Stack.Screen` / `Tab.Screen` names, Expo Router files under `app/` | `screen <name>` |
| api-call | `fetch` / `axios` calls with a literal URL or path | `call GET /api/v1/wastes/{id}` |

What Claude checks by hand, because the script cannot see it:

- URLs built from configuration, API clients generated or wrapped; push handlers (`expo-notifications`, Firebase); deep links; native modules and permissions.
- Which backend endpoint each call reaches and which screen triggers it.
- Parameters in `app.config`, `.env` files, Remote Config or values fetched from the backend: the module's parameters table (specs `draft-rules.md` §5.1.2). Minimum OS versions and forced update: `GEN` non-functional.
