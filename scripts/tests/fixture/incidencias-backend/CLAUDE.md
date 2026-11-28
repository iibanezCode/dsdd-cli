# incidencias-backend

## Quality process (batura-quality)

- Quality repo: `incidencias-quality` (git@bitbucket.org:example/incidencias-quality.git), cloned next to this repo.
- No implementation of a feature without its plan in `Closed` status; see the `plan` skill of `batura-quality`.

## Testing

- **Full suite:** `./gradlew clean test`  # (verified)
- **Prerequisites:** none
- **JUnit XML:** `build/test-results/test/*.xml`
- **Case IDs:** `test_<PREFIX>_<NNN>_<description>` (stack annex §5)
