# Spec delta · 20261103-fotos-incidencia · LOGIN

## LOGIN

### New cases

#### LOGIN-005 · Acceso desde la app del móvil
- **Delta:** new
- **Requirement:** LOGIN-R01
- **Feature:** T03
- **Type:** Success
- **Dado** un técnico registrado y activo
- **Cuando** introduce email y contraseña correctos en la app del móvil
- **Entonces** accede a la lista de sus incidencias
- **Verification:** Backend: Automated · iOS: Manual · Android: Manual
- **Verification points** (internal):
  - Backend: issues the token for a mobile client
  - iOS: login screen and the list of incidents, by hand
  - Android: login screen and the list of incidents, by hand
