# LOGIN — Inicio de sesión

> **Platforms:** Backend · Web

## 1. Purpose

Acceso de los técnicos y responsables a la aplicación.

## 2. Scope

**Includes:** acceso con email y contraseña, bloqueo tras intentos fallidos.
**Excludes:** gestión de usuarios (`USERS`).

## 3. Domain

- **Intento de acceso** — cada vez que alguien intenta entrar; tras varios fallidos seguidos la cuenta se bloquea un tiempo

## 4. Functional requirements

### LOGIN-R01 · Acceso con credenciales
- **Statement:** Solo los usuarios registrados y activos DEBEN poder entrar en la aplicación.
- **Evidence** (internal):
  - incidencias-backend@COMMIT_BACKEND src/main/kotlin/demo/auth/AuthController.kt:12 · AuthController.login
  - incidencias-app@COMMIT_APP src/app/features/login/login.component.ts:9 · LoginComponent.submit

#### LOGIN-001 · Acceso con credenciales correctas
- **Type:** Success
- **Priority:** High
- **Dado** un usuario registrado y activo
- **Cuando** introduce email y contraseña correctos
- **Entonces** accede a la pantalla principal
- **Verification:** Backend: Automated · Web: Manual
- **Verification points** (internal):
  - Web: the main screen shows the user's name in the header

#### LOGIN-002 · Credenciales incorrectas
- **Type:** Expected error
- **Dado** un usuario registrado
- **Cuando** introduce una contraseña incorrecta
- **Entonces** ve "Credenciales incorrectas" y no entra
- **Verification:** Backend: Automated · Web: Manual

### LOGIN-R02 · Bloqueo tras intentos fallidos
- **Statement:** La cuenta DEBE bloquearse un tiempo tras varios intentos fallidos seguidos.
- **Evidence** (internal): incidencias-backend@COMMIT_BACKEND src/main/kotlin/demo/auth/LoginAttemptService.kt:8 · LoginAttemptService.registerFailure

#### LOGIN-003 · Bloqueo tras cinco intentos fallidos
- **Type:** Expected error
- **Priority:** High
- **Dado** un usuario con 5 intentos fallidos seguidos
- **Cuando** intenta entrar de nuevo
- **Entonces** la cuenta se bloquea 15 minutos y ve "Cuenta bloqueada temporalmente"
- **Verification:** Backend: Automated

## 5. Non-functional requirements

### LOGIN-R03 · Caducidad de la sesión
- **Statement:** La sesión DEBE caducar tras 30 minutos sin actividad.
- **Evidence** (internal): incidencias-backend@COMMIT_BACKEND src/main/kotlin/demo/auth/AuthController.kt:6 · AuthSettings.TOKEN_MINUTES

## 8. Known defects

### LOGIN-004 · El contador de intentos no se reinicia al entrar bien
- **Today:** Dado un usuario con 4 intentos fallidos seguidos, cuando entra con la contraseña correcta y después falla una vez, entonces la cuenta se bloquea, porque el contador seguía en 4
- **Expected:** el contador vuelve a cero al entrar correctamente
- **Evidence** (internal): incidencias-backend@COMMIT_BACKEND src/main/kotlin/demo/auth/LoginAttemptService.kt:8 · LoginAttemptService.registerFailure
- **Affects:** LOGIN-R02

## 9. Open questions

- **LOGIN-Q01** · Ask: client · ¿Debe avisarse por correo al usuario cuando su cuenta se bloquea? · Affects: LOGIN-R02

## 11. History

| Date | Source | Change | IDs |
|---|---|---|---|
| 2026-10-01 | current behaviour | added | * |
| 2026-11-24 | owner | migrated to format 2 | * |
