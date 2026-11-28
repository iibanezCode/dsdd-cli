# INC — Incidencias

> **Platforms:** Backend · Web
> **Baseline 2026-10-01:** incidencias-backend@COMMIT_BACKEND · incidencias-app@COMMIT_APP

## 1. Purpose

Alta, consulta y cierre de incidencias.

## 2. Scope

**Includes:** listado, detalle, adjuntos y avisos.
**Excludes:** informes (`REPORTS`).

## 3. Domain types

| Entity | States |
|---|---|
| Incident | open · closed |

## 4. Functional requirements

### INC-R01 · Avisos al responsable
- **Kind:** Functional
- **Statement:** El responsable de una incidencia DEBE enterarse de lo que cambia en ella.
- **Detail** (internal): IncidentNotifier, MailSender; Backend
- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/incidents/AttachmentController.kt:14 · AttachmentController.attach
- **History:** added (current behaviour, 2026-10-01)

#### INC-009 · Correo al responsable por cada adjunto
- **Type:** Success
- **Status:** Active
- **Priority:** Normal
- **Dado** una incidencia con responsable
- **Cuando** alguien adjunta un documento
- **Entonces** el responsable recibe un correo con el adjunto
- **Verification:** Backend: Automated
- **History:** added (current behaviour, 2026-10-01)

#### INC-011 · Adjuntos en una incidencia cerrada
- **Type:** Expected error
- **Status:** Active
- **Priority:** Normal
- **Dado** una incidencia cerrada
- **Cuando** alguien intenta adjuntarle una foto o un documento
- **Entonces** ve "La incidencia está cerrada" y no se adjunta nada
- **Verification:** Backend: Automated · Web: Manual
- **History:** added (current behaviour, 2026-10-01)

## 5. Non-functional requirements

## 6. Design decisions

### INC-D01 · Los adjuntos solo en incidencias abiertas
- **Decision:** Una incidencia cerrada no admite adjuntos.
- **Reason:** El cliente archiva las incidencias cerradas y no quiere que cambien después.
- **Source:** client 2026-09-15
- **Affects:** INC-011
- **History:** added (current behaviour, 2026-10-01)

## 7. Contracts

`POST /api/v1/incidents/{id}/attachments` → 201 · 409 incident closed.

## 8. Edge cases and errors

## 9. Open questions
