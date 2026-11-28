# Stack annex — Spring Boot (Kotlin / Java)

Stack annex of the quality process. The stage skills are stack-agnostic and refer here as "the stack annex §N". Every stack annex has the same sections; a section that does not apply says so instead of being removed. Legacy Java backends follow this annex too.

## 1. Stack in short

- Spring Boot 3+/4+, Kotlin (Java in legacy repos), Gradle.
- Features organised by use case: controller → interactor/use case → repository port → datasource; JPA entities shared; DTOs in the REST layer.
- Security: stateless JWT (`JwtAuthenticationFilter`), company authorisation (`ApplicationAuthorizationFilter`), `CurrentUser`, route rules in `SecurityConfig`.
- Persistence: MariaDB/MySQL with Flyway migrations.
- Tests: JUnit 5 with Mockito/Kotest in `src/test`; infrastructure tests with Testcontainers in a separate source set (`src/test-infrastructure`, task `infrastructureTest`).
- API contract: OpenAPI/Swagger generated from the controllers; where the repo has **Spring Cloud Contract** (contracts in `src/test/resources/contracts/`), those contracts are the REST contract with the apps (§11).

## 2. Conflict questions

Concrete conflict questions for Stage B of the `plan` skill:

- **Access and protection.** Which `requestMatchers` rule in `SecurityConfig` does the new route fall into? Rules are evaluated in order, so a new `/api/v1/...` route can end up as `hasRole("ADMIN")` through the `/api/**` catch-all, or as `permitAll()` through `anyRequest()`. Does `ApplicationAuthorizationFilter.shouldNotFilter` include or skip it? It decides by substring of the path, so a route outside its pattern gets no company check at all.
- **Public surfaces.** Does the change modify a repository port, a use case signature or a `fun interface`/SAM used as a lambda? Converting a SAM into a regular interface breaks every lambda call site.
- **Contracts.** Does it change a DTO, a status code or an endpoint used by the web, the apps or an integration? That is a contract change; the Swagger UI is the contract the client teams read, and with Spring Cloud Contract its contract file changes in the same phase (§11). Payloads that are not REST (push, queues, files) are shared contracts in `contracts/` (data model §4.11).
- **Order.** Does a migration depend on a column created by another phase? Does a use case depend on a port method added in another phase?
- **Transactions and events.** Does the new logic run inside an existing `@Transactional` boundary, and does it publish or consume a domain event that another feature listens to?

## 3. Persisted data changes

- **Tool:** Flyway versioned migrations (`V<n>__<description>.sql`). Check the latest real migration in the repo before choosing the next number, and renumber every new migration of the plan whenever a phase is added or reordered. Two features planned at once in the repo may pick the same number: before implementing, a new migration on `origin/develop` since the plan's commit counts as a changed file for the phase that adds one (plan `implementation.md`).
- **Backfill before drop:** `INSERT ... SELECT` (or `UPDATE`) always goes before `DROP COLUMN`/`DROP TABLE`, in the same file when possible.
- **Foreign keys** are declared explicitly if that is the repo's convention: check how existing tables do it.
- **Naming:** follow the repo's existing migrations (case, `snake_case`, date suffixes), never a generic Flyway template.
- **One file per schema change** is the default. Consolidating several phases into one file is a deviation decided with the owner and recorded with date and reason; if consolidated, note the risk: a syntax error in any fragment blocks the infrastructure tests of every phase.
- **Test:** the infrastructure source set runs every migration against a real database in Testcontainers. A migration is not done until `infrastructureTest` passes.
- **Seed data:** update local reset scripts and test data factories if a new flow needs data that the column default does not provide.
- **Environments behind:** PRE and PRO may be several migrations behind DEV; never edit a migration that has already run in any shared environment, add a new one.

## 4. Test levels

| Level | Where | Gradle task | What it verifies |
|---|---|---|---|
| Use case unit tests (the bulk) | `src/test` | `test` | A use case against a mocked repository port, no Spring context |
| Controller tests | `src/test` | `test` | Request mapping, validation, security, error handling (`@WebMvcTest`) when risky |
| Infrastructure tests | `src/test-infrastructure` | `infrastructureTest` | Repositories/datasources and migrations against a real DB (Testcontainers) |
| End-to-end inside the backend | `src/test-infrastructure` | `infrastructureTest` | Cross-feature flows (`@SpringBootTest`), used sparingly |

A case with `Backend` verification usually has a use case test and, when it touches persistence or queries, an infrastructure test with the same case ID. Each test carries one case ID; a case may have several tests and fails if any of them fails.

## 5. Case ID in test names

- **Form:** underscore form with the `test_` prefix, in every Kotlin and Java project: `fun test_LOGIN_003_locksAccountAfterFiveFailedAttempts()`. No backticks with case IDs.
- One case ID per test, right after `test_`. Readers normalise `LOGIN_003` → `LOGIN-003`.
- `@DisplayName` is not reliable in Gradle's JUnit XML (depending on the version the XML uses the method name), so the ID goes in the method name.
- **Parameterised tests:** the XML shows each invocation as `[1] param=…`, not the method name. If every data set belongs to the same case, put the ID in the invocation name: `@ParameterizedTest(name = "LOGIN_003 [{index}] {0}")`. If data sets belong to different cases, split the test or put each case's ID in its data set name.
- Maven (Surefire) also reports the method name; same rule.

## 6. Running the tests and collecting results

- **Suite:** `test` and `infrastructureTest` (Docker running for Testcontainers), plus `contractTest` where Spring Cloud Contract generates its tests there.
- **Command** (local run, on the commit of the branch recorded in `release.yaml`, with a clean working tree): `./gradlew clean test infrastructureTest` (and `contractTest`).
- **JUnit XML:** `build/test-results/**/*.xml` (one folder per task: `test`, `infrastructureTest`, `contractTest`).

## 7. Manual verification

- **Environment:** staging (PRE), never production, with the data the plan prepared.
- **Tools:** Swagger UI (authenticated), the project's Postman collections, application logs, and read-only queries against the staging database when the result is only observable in data.
- **What to record:** one line per case in `results.yaml`, platform `Backend`.
- A case whose observable result is in the web or an app is verified there (platform `Web`, `iOS` or `Android`), not through Swagger.

## 8. Deployment and distribution

- **Version file:** `version` in `build.gradle(.kts)` (or `pom.xml`), read by `propose` when the repo has no tags.

## 9. Setup

What the `setup` skill leaves ready in a repo of this stack:

1. **JUnit 5** on the test tasks (`useJUnitPlatform()`), and the infrastructure source set if the repo uses Testcontainers.
2. **Contracts as test resources:** in `build.gradle.kts`, `sourceSets { test { resources.srcDir("contracts") } }` (and the same for the infrastructure source set if it reads contracts). Tests load a contract from the classpath: `javaClass.getResource("/push/sensor-out-of-zone.json")`.
3. **Sample test** with a case ID, run with `./gradlew test`, and check that the ID appears in `build/test-results/test/*.xml`.
4. **`CLAUDE.md` → Testing:** the full-suite command (`test` and `infrastructureTest`, plus `contractTest` where Spring Cloud Contract generates its tests there), Docker as a prerequisite, and `build/test-results/**/*.xml` as the place of the XML, verified by running it.

## 10. Entry points (product map)

What `map.py` extracts from a repo of this stack (keys of data model §4.15):

| Kind | Found in | Key |
|---|---|---|
| endpoint | `@GetMapping`, `@PostMapping`, `@PutMapping`, `@PatchMapping`, `@DeleteMapping`, `@RequestMapping(method = …)` in `@RestController` / `@Controller` classes, joined with the class-level `@RequestMapping` | `GET /api/v1/wastes/{id}` |
| job | `@Scheduled` methods | `job Class.method` |
| listener | `@EventListener`, `@TransactionalEventListener`, `@KafkaListener`, `@RabbitListener`, `@JmsListener`, `@SqsListener` | `listener Class.method` |
| loader | `ApplicationRunner`, `CommandLineRunner`, `@PostConstruct` data loaders | `loader Class` |
| entity | `@Entity` classes | `entity Name` |

What Claude checks by hand, because the script cannot see it:

- Paths built from constants or properties (`"${api.base}/…"`), functional routes (`RouterFunction`), WebFlux handlers, Spring Data REST repositories exposed as endpoints.
- Security per endpoint: `SecurityFilterChain` matchers, `@PreAuthorize`, roles; a public endpoint is a question if it is not obviously public.
- Outbound integrations (`RestTemplate`, `WebClient`, Feign clients, mail, push, storage): they are not entry points but belong to the module that uses them: its `Evidence` points to them and, if they exchange a payload, its file goes to `contracts/` (a third party with no recorded response: `thirdparty/<system>/README.md`, `recording: pending`).
- Error handling (`@ControllerAdvice`): the outcomes the user or API consumer sees are `Expected error` cases; the rest of the table stays in the code (no hand-written section 7).
- Technical endpoints (actuator, health, swagger) are marked `ignored` with a reason.
- Parameters that change behaviour (`@Value`, `@ConfigurationProperties`, `application*.yml` and profiles, parameter tables read at run time): names and defaults go to the module's parameters table; production values are asked (specs `draft-rules.md` §5.1.2).

## 11. Spring Cloud Contract

When the repo has it, its contracts (`src/test/resources/contracts/**/*.groovy|yml`) are **the REST contract between this backend and the apps**: they generate the producer tests (`ContractVerifierTest`, or one class per contract folder) and the stubs the apps' tests run against. They are code, so they stay in this repo; the quality repo never copies them (data model §4.11).

- **Specs.** A case that depends on one cites it in its `Contract` line as `` `<repo>:<path>` `` (`validate` checks that it exists), and `show.py <PREFIX>:7` lists it with the module's endpoints. One that does not match the controller or what the app reads becomes a known defect or an open question of its module (data model §4.11), fixed when a feature touches that endpoint or in a bug propose.
- **Plans.** A phase that changes an endpoint changes its contract in the same phase; the app's plan consumes the new stubs, so the backend phase that publishes them comes first.
- **Tests.** The generated tests are named after the contract (`validate_<contract>`). Each is linked to the case it verifies in `specs/_tests.yaml` (`action: link`, data model §4.17) or classified `technical`; they cannot be renamed, because the generator names them.
- **Map.** Contracts are not entry points: each one belongs to the module of the endpoint it describes.

