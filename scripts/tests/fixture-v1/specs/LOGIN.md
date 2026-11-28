# LOGIN — Inicio de sesión

> **Platforms:** Backend · Web
> **Baseline 2026-10-01:** incidencias-backend@COMMIT_BACKEND · incidencias-app@COMMIT_APP

## 1. Purpose

Acceso de los técnicos y responsables a la aplicación.

## 2. Scope

**Includes:** acceso con email y contraseña, bloqueo tras intentos fallidos.
**Excludes:** gestión de usuarios (`USERS`).

## 3. Domain types

| Entity | States |
|---|---|
| LoginAttempt | counting · locked |

## 4. Functional requirements

### LOGIN-R01 · Acceso con credenciales
- **Kind:** Functional
- **Statement:** Solo los usuarios registrados y activos DEBEN poder entrar en la aplicación.
- **Detail** (internal): AuthController, JwtAuthenticationFilter; Backend · Web
- **Evidence** (internal):
  - incidencias-backend src/main/kotlin/demo/auth/AuthController.kt:12 · AuthController.login
  - incidencias-app src/app/features/login/login.component.ts:9 · LoginComponent.submit
- **History:** added (current behaviour, 2026-10-01)

#### LOGIN-001 · Acceso con credenciales correctas
- **Type:** Success
- **Status:** Active
- **Priority:** High
- **Dado** un usuario registrado y activo
- **Cuando** introduce email y contraseña correctos
- **Entonces** accede a la pantalla principal
- **Verification:** Backend: Automated · Web: Manual
- **Verification points** (internal):
  - Web: the main screen shows the user's name in the header
- **History:** added (current behaviour, 2026-10-01)

#### LOGIN-002 · Credenciales incorrectas
- **Type:** Expected error
- **Status:** Active
- **Priority:** Normal
- **Dado** un usuario registrado
- **Cuando** introduce una contraseña incorrecta
- **Entonces** ve "Credenciales incorrectas" y no entra
- **Verification:** Backend: Automated · Web: Manual
- **History:** added (current behaviour, 2026-10-01)

### LOGIN-R02 · Bloqueo tras intentos fallidos
- **Kind:** Functional
- **Statement:** La cuenta DEBE bloquearse un tiempo tras varios intentos fallidos seguidos.
- **Detail** (internal): LoginAttemptService; Backend
- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/auth/LoginAttemptService.kt:8 · LoginAttemptService.registerFailure
- **History:** added (current behaviour, 2026-10-01)

#### LOGIN-003 · Bloqueo tras cinco intentos fallidos
- **Type:** Expected error
- **Status:** Active
- **Priority:** High
- **Dado** un usuario con 5 intentos fallidos seguidos
- **Cuando** intenta entrar de nuevo
- **Entonces** la cuenta se bloquea 15 minutos y ve "Cuenta bloqueada temporalmente"
- **Verification:** Backend: Automated
- **History:** added (current behaviour, 2026-10-01)

## 5. Non-functional requirements

### LOGIN-R03 · Caducidad de la sesión
- **Kind:** Non-functional
- **Statement:** La sesión DEBE caducar tras 30 minutos sin actividad.
- **Detail** (internal): JWT expiry 30 min, no refresh token
- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/auth/AuthController.kt:6 · AuthSettings.TOKEN_MINUTES
- **History:** added (current behaviour, 2026-10-01)

## 6. Design decisions

## 7. Contracts

`POST /api/v1/auth/login` → 200 `{token}` · 401 bad credentials · 423 locked.

## 8. Edge cases and errors

#### LOGIN-004 · El contador de intentos no se reinicia al entrar bien
- **Type:** Known defect
- **Status:** Active
- **Priority:** Normal
- **Dado** un usuario con 4 intentos fallidos seguidos
- **Cuando** entra con la contraseña correcta y después falla una vez
- **Entonces** la cuenta se bloquea, porque el contador seguía en 4
- **Expected:** el contador vuelve a cero al entrar correctamente
- **Verification:** Backend: Manual
- **Evidence** (internal): incidencias-backend src/main/kotlin/demo/auth/LoginAttemptService.kt:8 · LoginAttemptService.registerFailure
- **History:** added (current behaviour, 2026-10-01)

## 9. Open questions

- **LOGIN-Q01** · Ask: client · ¿Debe avisarse por correo al usuario cuando su cuenta se bloquea? · Affects: LOGIN-R02
