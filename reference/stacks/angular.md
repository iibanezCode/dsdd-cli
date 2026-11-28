# Stack annex — Angular web and Ionic/Capacitor hybrid apps

Stack annex of the quality process. The stage skills are stack-agnostic and refer here as "the stack annex §N". Every stack annex has the same sections. It covers web front ends (admin panels, client webs) and hybrid apps built with Ionic and Capacitor, which ship the same code as Web, iOS and Android.

## 1. Stack in short

- Angular (standalone components, signals, RxJS), TypeScript, SCSS.
- Hybrid apps: Ionic components and Capacitor plugins for native capabilities; the same code runs in the browser and inside the iOS and Android shells.
- Unit tests with Karma + Jasmine (`ng test`) in older repos, or Jest/Vitest in newer ones.
- End-to-end tests live in the quality repo's `e2e/` (stack annex `e2e`).

## 2. Conflict questions

Concrete conflict questions for Stage B of the `plan` skill:

- **Access and protection.** Is the new route behind the right guard? Can a deep link or a push open it without a session?
- **Contracts.** Does it depend on an endpoint or field that does not exist yet? Is the generated API client regenerated? Payloads that are not REST (push, files) come from `contracts/`.
- **Hybrid platform differences.** Does the behaviour depend on a Capacitor plugin that behaves differently on iOS and Android (permissions, background, push in foreground)? Those parts are verified manually on each platform (§7).
- **Old versions.** Hybrid apps from the stores stay installed: the backend change must stay compatible or force a minimum version. Live updates (OTA), if used, change what "installed version" means.

## 3. Persisted data changes

- **Browser storage and Capacitor Preferences:** renaming or retyping a key needs a read-old/write-new step, or an explicit decision that losing the old value is acceptable.
- **SQLite (hybrid):** versioned migrations that chain from every shipped version, with a test that opens the old schema and migrates.
- **Caches:** bump the cache key; never migrate a cache.
- Most web features have no persisted data change: say so explicitly in the plan.

## 4. Test levels

| Level | Where | How it runs | What it verifies |
|---|---|---|---|
| Component and service tests | `*.spec.ts` next to the code | `ng test` (Karma) or `npx jest` | Behaviour of components, services and pipes with mocked dependencies |
| End-to-end | Quality repo `e2e/` | Playwright (stack annex `e2e`) | Whole flows against the running environment |

## 5. Case ID in test names

- The ID at the start of the `it` title, never in the `describe`: `it('LOGIN-003 locks the account after five failed attempts', ...)`.
- One case ID per test. `should create` tests carry no ID.
- `it.each` / data-driven tests: put the ID in each generated title, or split the test if rows belong to different cases.

## 6. Running the tests and collecting results

- **Karma:** add `karma-junit-reporter`; run `npx ng test --watch=false --browsers=ChromeHeadless` (on the commit of the branch recorded in `release.yaml`, clean working tree). The XML goes where the reporter's `outputDir` says.
- **Jest:** `npx jest --ci --reporters=default --reporters=jest-junit`.
- **Platforms of a run (hybrid):** unit tests run in a browser count for `Web`. For a hybrid app they also count for `iOS` and `Android` for logic and screens (same code); native behaviour stays manual on the affected platform, as each case's verification points say.

## 7. Manual verification

- **Web:** staging, with the browsers the client supports.
- **Hybrid:** the staging build installed on a real device per platform (TestFlight / Firebase App Distribution / Play internal testing). Native behaviour is checked here: push with the app in foreground, background and closed; permissions denied; offline; Bluetooth.
- **What to record:** one line per case and platform in `results.yaml`.

## 8. Deployment and distribution

- **Version file:** `version` in `package.json` (and the native versions in the iOS and Android shells for store builds), read by `propose` when the repo has no tags.

## 9. Setup

1. **Karma:** recent Angular projects have no `karma.conf.js`: generate it first with `ng generate config karma`. Then install `karma-junit-reporter`, add it to `reporters` with an `outputDir` (e.g. `test-results/`) and make sure `ChromeHeadless` is available. **Jest:** install `jest-junit`.
2. **Contracts:** Karma runs in a browser and cannot read the disk; enable `resolveJsonModule` in `tsconfig.spec.json` and import the JSON: `import push from '../../contracts/push/sensor-out-of-zone.json';`. Jest can `require` it.
3. **Repos without tests** (e.g. a web that never had any): set up the test runner, a first spec and its JUnit reporter.
4. **Sample test** with a case ID, run once, and check that the ID appears in the XML.
5. **`CLAUDE.md` → Testing:** the full-suite command, Chrome headless as a prerequisite, and where the XML lands, verified by running it.

## 10. Entry points (product map)

What `map.py` extracts from a repo of this stack (keys of data model §4.15):

| Kind | Found in | Key |
|---|---|---|
| route | `path:` entries of `Routes` arrays (`*.routes.ts`, `RouterModule.forRoot/forChild`), joined with their parent paths, with their `canActivate` guards and component | `route wastes/:id` |
| api-call | `HttpClient` calls (`this.http.get/post/put/patch/delete`) with their URL | `call GET /api/v1/wastes/{id}` |

What Claude checks by hand, because the script cannot see it:

- URLs built from environment files or interceptors (`environment.apiUrl + …`), generated API clients, calls through a wrapper service.
- Lazy routes (`loadChildren`, `loadComponent`) and their final full path; redirects; the wildcard route.
- Guards and roles per route: a route without a guard is a question if it is not obviously public.
- Which backend endpoint each call reaches (`calls:` of the route that triggers it); a call with no endpoint in any repo of the product is a question (external API or dead code?).
- Screens reachable without a route (dialogs and modals opened from a route): part of that route's module.
- Parameters in `environment*.ts`, runtime config files or values fetched from the backend that change what the user sees (limits, intervals, feature flags): the module's parameters table (specs `draft-rules.md` §5.1.2).
