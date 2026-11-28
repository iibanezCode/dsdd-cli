# plan · Contract changes with other teams or services (§9)

Part of the `plan` skill, kept apart because it applies only when a phase touches a surface used outside the propose (another team, another service, a consumer outside the product). The principles of the skill (SKILL.md §1) and the definition of `Detailed` (§4.2) apply here too.

## 9. Contract changes with other teams or services

Contracts **inside** the propose (two repos of the product that must say the same thing) were closed in the spec and live in `contracts/`, or in the backend as Spring Cloud Contract (its annex §11: the backend phase changes the contract and publishes the stubs before the app's phase uses them); this plan only consumes or produces them. This section is for surfaces consumed by or consuming from **outside the propose**: another team's service, an external integration, an ERP, old app versions still installed.

- **Identify who is on the other side** and which exact part of the contract changes (payload, status code, route, event, field that disappears).
- **Record the coordination as an explicit pending item**, with the same weight as an unclosed decision: *"Pending coordination with <X> before implementing: <what changes on their side and why>."*
- **Do not assume the other side adapts on the fly.** If the change blocks their work, it is a blocker of the phase.
- **Breaking changes** (a field removed, a body shape changed, a status code changed) are decided explicitly with the person: temporary compatibility or an accepted cut.
- **Consumers that do not update at the same time** (installed apps, third parties): decide explicitly whether compatibility is kept or a minimum version is forced.
- The responsibility for warning lies with whoever designs the plan, in both directions.
