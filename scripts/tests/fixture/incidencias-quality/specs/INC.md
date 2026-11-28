# INC — Incidencias

> **Platforms:** Backend · Web

## 1. Purpose

Alta, consulta y cierre de incidencias.

## 2. Scope

**Includes:** listado, detalle, adjuntos y avisos.
**Excludes:** informes (`REPORTS`).

## 3. Domain

- **Incidencia** — un problema que se abre, se consulta y se cierra; una incidencia cerrada no admite cambios

## 4. Functional requirements

### INC-R01 · Avisos al responsable
- **Statement:** El responsable de una incidencia DEBE enterarse de lo que cambia en ella.
- **Evidence** (internal): incidencias-backend@COMMIT_BACKEND src/main/kotlin/demo/incidents/AttachmentController.kt:14 · AttachmentController.attach

#### INC-009 · Correo al responsable por cada adjunto
- **Type:** Success
- **Dado** una incidencia con responsable
- **Cuando** alguien adjunta un documento
- **Entonces** el responsable recibe un correo con el adjunto
- **Verification:** Backend: Automated

#### INC-011 · Adjuntos en una incidencia cerrada
- **Type:** Expected error
- **Dado** una incidencia cerrada
- **Cuando** alguien intenta adjuntarle una foto o un documento
- **Entonces** ve "La incidencia está cerrada" y no se adjunta nada
- **Verification:** Backend: Automated · Web: Manual

## 6. Design decisions

### INC-D01 · Los adjuntos solo en incidencias abiertas
- **Decision:** Una incidencia cerrada no admite adjuntos.
- **Reason:** El cliente archiva las incidencias cerradas y no quiere que cambien después.
- **Source:** client 2026-09-15
- **Affects:** INC-011

## 11. History

| Date | Source | Change | IDs |
|---|---|---|---|
| 2026-10-01 | current behaviour | added | * |
| 2026-11-24 | owner | migrated to format 2 | * |
