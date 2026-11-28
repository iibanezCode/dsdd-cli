# Stack annex — iOS (Swift 6 + SwiftUI)

Stack annex of the quality process. The stage skills are stack-agnostic and refer here as "the stack annex §N". Every stack annex has the same sections.

## 1. Stack in short

- Swift 6 with strict concurrency, SwiftUI, MVVM with `@Observable` view models on the main actor.
- Features with repositories and data sources; networking with `URLSession` and async/await behind an HTTP client.
- Local storage: Keychain (`TokenStore`) for credentials, `UserDefaults` for preferences, disposable caches; SwiftData only when opted in.
- Navigation with `NavigationStack` and typed routes; dependency injection by constructor.
- Tests: Swift Testing in the unit test target; XCUITest only for critical flows.
- Configurations `Development` / `Rc` / `Production`, one shared scheme each, with xcconfig files.

## 2. Conflict questions

Concrete conflict questions for Stage B of the `plan` skill:

- **Access and protection.** Is the new screen reachable only behind the session state of the router, or can a deep link or a notification open it without a session? Does a new token or secret go through the `TokenStore` (Keychain), never `UserDefaults`, a plist or a file?
- **Platform.** Does the change need a permission? Then it needs its `NS…UsageDescription` string in `Info.plist` (App Store review rejects vague ones) and, for data collection or required-reason APIs, an update to `PrivacyInfo.xcprivacy`. What does the screen show when the permission is denied? Does it work on the deployment target and on the latest iOS, with the largest Dynamic Type size? What happens offline and when the app is killed in the background?
- **Concurrency.** Does new work leave the main actor? Under complete strict concurrency, isolation changes can ripple across call sites.
- **Contracts.** Does it depend on a backend endpoint or field that does not exist yet, or that changes shape? Payloads that are not REST (push, files) come from `contracts/`. Old app versions stay installed: the backend change must stay compatible or force a minimum version.
- **Order and release.** Does it need a SwiftData migration (§3)? Does it go in an already planned release, or does it need its own App Store release?

## 3. Persisted data changes

- **Default: no local database.** Local storage is credentials, preferences and disposable caches; the app must work with an empty container. Most features have no persisted data change at all: say so explicitly in the plan.
- **SwiftData (opt-in):** every model change needs a new `VersionedSchema` and a stage in the `SchemaMigrationPlan`, from the first shipped release.
- **Users skip versions:** the migration plan covers every shipped schema version.
- **Test:** a migration test that creates a store with the old schema, migrates and validates the data.
- **Keychain and `UserDefaults`:** renaming a key or changing the stored format needs a read-old/write-new step, or an explicit decision that losing the old value is acceptable (for tokens: the user is logged out). Record it in the plan.
- **Caches:** a cache format change only needs invalidation (bump the cache key or version); never migrate a cache.

## 4. Test levels

| Level | Where | How it runs | What it verifies |
|---|---|---|---|
| View model tests (the bulk) | Unit test target, Swift Testing | `xcodebuild test` | State and behaviour against hand-written stubs |
| Parameterised tests | Unit test target, Swift Testing | `xcodebuild test` | Table-shaped rules |
| Repository / data source tests | Unit test target, Swift Testing | `xcodebuild test` | Decoding and error mapping with a stub `URLProtocol` |
| UI tests | UI test target, XCUITest | `xcodebuild test` | Critical flows only, through `accessibilityIdentifier` |

Views are not unit-tested.

## 5. Case ID in test names

- **Swift Testing:** the ID at the start of the display name, **and** at the start of the function name, so it survives whichever JUnit converter is used: `@Test("LOGIN-003 locks the account after five failed attempts") func LOGIN_003_locksAccountAfterFailedAttempts()`.
- **XCUITest (XCTest):** methods must start with `test` and cannot contain `-`: `func test_LOGIN_003_locksAccountAfterFailedAttempts()`.
- **Parameterised Swift Testing tests** (`arguments:`): one case per test; if the arguments belong to different cases, split the test.
- One case ID per test. Readers normalise `LOGIN_003` → `LOGIN-003`.

## 6. Running the tests and collecting results

- **Suite:** the unit test target, and the UI test target for the cases that need it.
- **Command** (local run, on the commit of the branch recorded in `release.yaml`, with a clean working tree): `xcodebuild test -scheme "<App> RC" -destination "platform=iOS Simulator,name=<device>,OS=<version>" -resultBundlePath test-results/run.xcresult`.
- **JUnit XML:** convert the `.xcresult` with the converter chosen at setup (§9) and keep both files.

## 7. Manual verification

- **Build:** the `Rc` configuration (pointing at staging), distributed through TestFlight or Firebase App Distribution; never a Development build from a laptop for the record.
- **Device matrix:** at least one device on the deployment target and one on the latest iOS. Add the variations the case needs: permission denied, offline, app killed in background, dark mode, largest accessibility Dynamic Type size, VoiceOver for accessibility-relevant cases.
- **What to record:** one line per case in `results.yaml`, platform `iOS`, with the device and OS in `note` when it matters.

## 8. Deployment and distribution

- **Version file:** `MARKETING_VERSION` in the project or xcconfig, read by `propose` when the repo has no tags.

## 9. Setup

What the `setup` skill leaves ready in a repo of this stack:

1. **JUnit converter:** one of `xcbeautify --report junit`, fastlane `scan`/`trainer`, or a script over `xcrun xcresulttool`. Check with a sample test which one keeps the case ID (Swift Testing display names are not kept by every converter, which is why §5 also puts the ID in the function name) and record the choice in the repo's `CLAUDE.md` block.
2. **Contracts:** add the repo's `contracts/` folder once to the unit test target as a **folder reference** (blue folder), so it is copied into the test bundle. Tests read with `Bundle(for: SomeTestClass.self).url(forResource: "sensor-out-of-zone", withExtension: "json", subdirectory: "contracts/push")`.
3. **Sample test** with a case ID, run with `xcodebuild test`, converted, and check that the ID appears in the XML.
4. Nothing is changed in the Jenkins library.
5. **`CLAUDE.md` → Testing:** the `xcodebuild test` command with its simulator, the converter, and where the XML lands, verified by running them.

## 10. Entry points (product map)

`map.py` has **no extractor** for this stack: Claude (the `repo-analyst`) lists the entry points by hand with this table (keys of data model §4.15):

| Kind | Found in | Key |
|---|---|---|
| screen | Route enums used with `NavigationStack` / `navigationDestination(for:)`, top-level `View`s presented as screens | `screen <Route.case>` |
| api-call | Endpoint definitions of the `HTTPClient` layer (path + method) | `call GET /api/v1/wastes/{id}` |
| push | `UNUserNotificationCenterDelegate` handlers and the payload types they read | `push <type>` |

What Claude checks by hand, because the script cannot see it:

- Universal links and URL schemes, background tasks, permissions (camera, location, notifications), Bluetooth: usually Manual cases (R26).
- Which backend endpoint each call reaches (base URL per configuration) and which screen triggers it.
- Local persistence (Keychain, files, SwiftData): non-functional requirements of the module that owns them.
- Parameters per configuration (`xcconfig`, `Info.plist`), Remote Config or values fetched from the backend: the module's parameters table (specs `draft-rules.md` §5.1.2). Minimum iOS version and forced update: `GEN` non-functional.
