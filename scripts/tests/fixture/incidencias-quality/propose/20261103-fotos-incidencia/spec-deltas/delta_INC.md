# Spec delta · 20261103-fotos-incidencia · INC

Petición del cliente: "Queremos que los técnicos puedan añadir fotos a las incidencias desde el móvil".

## INC

### INC-R02 · Fotos en las incidencias
- **Delta:** new
- **Statement:** Los técnicos pueden adjuntar fotos a una incidencia desde la app y se ven también en la web.
- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/incidents/AttachmentController.kt:14 · AttachmentController.attach

#### INC-025 · Adjuntar una foto hecha con la cámara
- **Delta:** new
- **Feature:** T01
- **Type:** Success
- **Priority:** High
- **Dado** un técnico con una incidencia abierta
- **Cuando** hace una foto desde el detalle de la incidencia y pulsa "Adjuntar"
- **Entonces** la foto aparece en la incidencia, tanto en la app como en la web
- **Verification:** Backend: Automated · Web: Automated · iOS: Manual · Android: Manual
- **Verification points** (internal):
  - Backend: stores the photo and emits `push/incident-photo-added.json`
  - Web: shows the photo in the detail
  - iOS: camera capture and upload, by hand
  - Android: camera capture and upload, by hand
- **Contract** (internal): `push/incident-photo-added.json` · produced by: Backend · consumed by: iOS, Android · fields: type, incidentId, title, body

#### INC-026 · Máximo de 5 fotos por incidencia
- **Delta:** new
- **Feature:** T01
- **Type:** Expected error
- **Dado** una incidencia que ya tiene 5 fotos
- **Cuando** el técnico intenta adjuntar otra
- **Entonces** ve "Máximo 5 fotos por incidencia" y la foto no se adjunta
- **Verification:** Backend: Automated · Android: Manual

### Modified cases

#### INC-011 · Adjuntos en una incidencia cerrada
- **Delta:** modified
- **Requirement:** INC-R01
- **Feature:** T02
- **Change:** se pueden adjuntar fotos durante las 24 horas siguientes al cierre
- **Dado** una incidencia cerrada hace más de 24 horas
- **Verification points** (internal):
  - Backend: rejects the attachment with 409 after 24 h
  - Web: the attach button is disabled and the message is shown

### Removed

#### INC-009 · Correo al responsable por cada adjunto
- **Delta:** removed
- **Requirement:** INC-R01
- **Feature:** T01
- **Reason:** con las fotos desde la app el número de correos se multiplicaría; se sustituye por el aviso de INC-025

### Design decisions

### INC-D01 · Los adjuntos en incidencias cerradas, solo 24 horas
- **Delta:** modified
- **Change:** se permite adjuntar durante 24 horas tras el cierre
- **Decision:** Una incidencia cerrada admite adjuntos durante las 24 horas siguientes al cierre.
- **Reason:** Los técnicos cierran desde el lugar y suben las fotos al volver.
- **Source:** client 2026-11-03
