# Stack annex — end-to-end tests (quality repo `e2e/`)

Stack annex of the quality process for the end-to-end environment that lives in the product's quality repo. The stage skills refer here as "the e2e annex §N". It follows the same sections as the other annexes.

## 1. What it is

- The `e2e/` folder of `<product>-quality` holds a Docker Compose environment that starts the product (backend, webs, the web inside Android/iOS emulators for hybrid apps) and the end-to-end tests that drive it, usually with **Playwright**.
- It reads the shared contracts directly from `../contracts/`; third-party backends are replaced by **WireMock** with responses recorded from the third party's real staging (`contracts/thirdparty/<system>/`), never invented.
- **When it is mandatory:** for High priority cases in products that already have an e2e environment (`product.yaml` → `e2e: true`). Elsewhere it is recommended.
- **Native apps:** "the web inside an emulator" works only for hybrid apps. The tool for native apps is postponed until the first native project with an e2e environment.

## 2. What an e2e test covers

- A whole behaviour, exactly as a case describes it: one test, one case.
- **Journeys** that walk through several behaviours and are not worth splitting stay **without ID** as smoke tests: they keep running but count for no case.
- No partial coverage: if an e2e test covers only part of a case on a platform (e.g. the flow but not the end with real hardware), the case is split or that platform stays Manual.

## 3. Persisted data

- Each run starts from a known database state (seed or snapshot) and leaves no residue; the restore is part of the run, not of the tests.

## 4. Projects and platforms

- **One Playwright project per platform** (e.g. `admin-web`, `front-web`, `front-android`), so each run declares exactly which platforms it counts for.
- A run over the web build of a hybrid app counts for `Web`, and for `iOS` and `Android` for logic and screens; native behaviour (push, permissions, Bluetooth, background, camera) stays manual on the affected platform.
- Device configurations (e.g. Android WebView on a real device) need their own JUnit reporter too: evidence without JUnit XML and `run.yaml` does not count.

## 5. Case ID in test names

- The ID at the start of the test title, never in the `describe`: `test('VALLADO-005 edits a zone with animals', ...)`.
- One case ID per test. Tests' own codes (e.g. `A-CO-AU-001`) are not used: the spec catalog is the only reference.

## 6. Running the tests and collecting results

- **Reporter:** `--reporter=list,junit` with `PLAYWRIGHT_JUNIT_OUTPUT_NAME` pointing to the output file; one run per project.
- **System under test:** the environment must run exactly the commits recorded in `release.yaml` for every repo it exercises. The `run.yaml` lists them in `system_under_test`; if any differs, the run counts as Not run.
- **Simulated third parties:** cases verified against WireMock count as Automated with a visible note in the report ("verified against a simulated third-party server"); a periodic check against the real staging warns when recorded responses no longer match.

## 7. Manual verification

Not applicable: what e2e does not cover is verified manually in each platform's own annex.

## 8. Deployment and distribution

Not applicable: the e2e environment is not deployed to the client.

## 9. Setup

1. Docker Compose environment in `e2e/` able to start every repo of the product at a given commit.
2. Playwright with a JUnit reporter in every configuration, device ones included, and one project per platform.
3. WireMock for third-party backends, with recorded responses in `contracts/thirdparty/`.
4. A sample test with a case ID; check that the ID appears in the XML.
5. **Existing e2e repo** (e.g. Pappstor's `pappstor-e2e-test`): it stays as it is, in its own repo; it is not moved into the quality repo. `product.yaml` names it in `e2e_repo`, and its runs declare `system_under_test` and `platforms` like any e2e run. Steps 2 and 4 (JUnit reporter, case IDs) are changes to that repo: they are made only when the owner decides to touch it.

## 10. Entry points (product map)

The e2e environment is not product code: it has no entry points of its own and is not extracted into the map. Its tests are classified against cases like any other tests (`specs/_tests.yaml`, data model §4.17).
