# Stack annex — Android (Kotlin + Jetpack Compose)

Stack annex of the quality process. The stage skills are stack-agnostic and refer here as "the stack annex §N". Every stack annex has the same sections.

## 1. Stack in short

- Kotlin, Jetpack Compose, Gradle (single or multi-module).
- Layers UI / Domain / Data with unidirectional data flow: composables and ViewModels, use cases, repositories and data sources.
- Retrofit for the API, Room and DataStore for local persistence, a Keystore-backed token store for credentials.
- Navigation Compose with type-safe routes; dependency injection with Hilt or Koin.
- Tests: local tests in `src/test` (ViewModels, use cases, repositories with fakes), instrumented and Compose UI tests in `src/androidTest`.
- Build variants: flavours such as `dev` / `staging` / `prod` × `debug` / `release`.

## 2. Conflict questions

Concrete conflict questions for Stage B of the `plan` skill:

- **Access and protection.** Is the new screen reachable only behind the session check of the navigation graph, or can a deep link or a notification open it without a session? Does a new token or credential go through the token store, never DataStore or Room?
- **Platform.** Does the change need a runtime permission (camera, location, notifications on Android 13+)? What does the screen show when it is denied, and when it is denied permanently? Does it behave on `minSdk` and on the latest Android? Does it survive process death (`SavedStateHandle`, routes carrying identifiers only)? What happens offline?
- **Public surfaces.** Does the change modify a domain interface, a repository contract or a `fun interface` used as a lambda?
- **Contracts.** Does it depend on a backend endpoint or field that does not exist yet, or that changes shape? Where the backend has Spring Cloud Contract, the app's tests run against its stubs, and a change of shape needs the new stubs first (Spring Boot annex §11). Payloads that are not REST (push, files) come from `contracts/`. Old app versions stay installed: the backend change must stay compatible or force a minimum version.
- **Order and release.** Does it need a Room migration (§3)? Does it go in an already planned release, or does it need its own store release?

## 3. Persisted data changes

- **Room:** every schema change bumps the database `version` and adds a `Migration` (or an `AutoMigration` when Room can infer it). `exportSchema = true` with the schema JSON committed, so migrations can be tested.
- **Users skip versions:** a device can go from any shipped version to the new one. Migrations chain from every shipped schema version, not only from the previous one.
- **Test:** each migration has a test with `MigrationTestHelper` that opens the old schema, migrates and validates the data. A migration is not done without it.
- `fallbackToDestructiveMigration()` is acceptable only before the first release with user data.
- **DataStore:** renaming or retyping a preference key needs a `DataMigration`, or an explicit decision that losing the old value is acceptable.
- **Credentials:** changes to the token store format keep the user logged in, or are an explicit decision recorded in the plan.

## 4. Test levels

| Level | Where | Gradle task | What it verifies |
|---|---|---|---|
| ViewModel and use case tests (the bulk) | `src/test` | `testDebugUnitTest` | State and behaviour against hand-written fakes, Turbine for flows |
| Repository / data source tests | `src/test` (or `src/androidTest` for in-memory Room when needed) | `testDebugUnitTest` / `connectedDebugAndroidTest` | Room DAOs in memory, Retrofit with `MockWebServer`, error mapping |
| Room migration tests | `src/androidTest` | `connectedDebugAndroidTest` | `MigrationTestHelper` per migration (§3) |
| Compose UI tests | `src/androidTest` | `connectedDebugAndroidTest` | Rendering per UI state and interactions, through `testTag` |
| Instrumented end-to-end | `src/androidTest` | `connectedDebugAndroidTest` | Only the critical journeys |

## 5. Case ID in test names

- **Form:** underscore form with the `test_` prefix, everywhere (local and instrumented tests): `fun test_NOTIF_002_opensIncidentWhenTappingNotification()`. No backticks with case IDs.
- Reason: instrumented and Compose UI tests are compiled to DEX, and with `minSdk` < 30 a space in a method name breaks the build. One form for every test avoids two rules.
- One case ID per test, right after `test_`. Readers normalise `NOTIF_002` → `NOTIF-002`.
- **Parameterised tests** (JUnit 4 `Parameterized`, JUnit 5 `@ParameterizedTest`): put the ID in the invocation name, or split the test if data sets belong to different cases.

## 6. Running the tests and collecting results

- **Suite:** `testDebugUnitTest`, and `connectedDebugAndroidTest` on an emulator or device for the instrumented tests.
- **Commands** (local run, on the commit of the branch recorded in `release.yaml`, with a clean working tree): `./gradlew clean testDebugUnitTest`; with an emulator running (an image on `minSdk` when the cases depend on the OS version), `./gradlew connectedDebugAndroidTest`.
- **JUnit XML:** `**/build/test-results/testDebugUnitTest/*.xml` (one folder per module) and `**/build/outputs/androidTest-results/connected/**/*.xml`.

## 7. Manual verification

- **Build:** the `staging` flavour (or the project's equivalent) pointing at staging, distributed through Firebase App Distribution or Play internal testing; never a debug build from a laptop for the record.
- **Device matrix:** at least one device on `minSdk` and one on the latest Android. Add the variations the case needs: permission denied and permanently denied, offline, app in background or killed (process death), dark mode, largest font size, TalkBack for accessibility-relevant cases.
- **What to record:** one line per case in `results.yaml`, platform `Android`, with the device and OS in `note` when it matters.

## 8. Deployment and distribution

- **Version file:** `versionName` in the app module's `build.gradle(.kts)`, read by `propose` when the repo has no tags.

## 9. Setup

What the `setup` skill leaves ready in a repo of this stack:

1. **Contracts:** `sourceSets { getByName("test") { resources.srcDir("../contracts") }; getByName("androidTest") { assets.srcDir("../contracts") } }` in the app module (adjust the path to where `contracts/` sits). Local tests read from the classpath; instrumented tests read with `InstrumentationRegistry.getInstrumentation().context.assets.open("push/x.json")`.
2. **Sample test** with a case ID in `src/test`, run with `./gradlew testDebugUnitTest`, and check that the ID appears in the XML. One instrumented sample if the repo has instrumented tests.
3. Nothing is changed in the Jenkins library.
4. **`CLAUDE.md` → Testing:** the unit and instrumented commands, the emulator needed, where each XML lands and, if the tests use the backend's Spring Cloud Contract stubs, which stub version and how it is fetched, verified by running them.

## 10. Entry points (product map)

What `map.py` extracts from a repo of this stack (keys of data model §4.15):

| Kind | Found in | Key |
|---|---|---|
| screen | Navigation Compose destinations (`composable<Route>`, `composable("route")`), XML navigation graphs | `screen <route>` |
| api-call | Retrofit interfaces (`@GET`, `@POST`, `@PUT`, `@PATCH`, `@DELETE`) | `call GET /api/v1/wastes/{id}` |
| push | `FirebaseMessagingService.onMessageReceived` and the message types it handles | `push <type>` |
| job | `Worker` / `CoroutineWorker` classes | `job Class` |
| listener | `BroadcastReceiver` subclasses | `listener Class` |
| entity | Room `@Entity` classes | `entity Name` |

What Claude checks by hand, because the script cannot see it:

- Deep links and app links (manifest intent filters), permissions requested at run time, Bluetooth, location and background behaviour (they are usually Manual cases, R26).
- Which backend endpoint each Retrofit call reaches (base URL per flavour) and which screen triggers it.
- Offline behaviour and local storage (Room, DataStore): non-functional requirements of the module that owns them.
- Parameters per flavour (`BuildConfig`, `gradle.properties`), Remote Config or values fetched from the backend: the module's parameters table (specs `draft-rules.md` §5.1.2). Minimum SDK and forced update: `GEN` non-functional.
