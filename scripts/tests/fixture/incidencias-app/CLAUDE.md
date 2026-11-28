# incidencias-app

## Quality process (batura-quality)

- Quality repo: `incidencias-quality`, cloned next to this repo.

## Testing

- **Full suite:** `npx ng test --watch=false --browsers=ChromeHeadless`  # (verified)
- **Prerequisites:** Chrome headless
- **JUnit XML:** `test-results/*.xml` (karma-junit-reporter)
- **Case IDs:** `<PREFIX>-<NNN>` at the start of the `it()` name (stack annex §5)
