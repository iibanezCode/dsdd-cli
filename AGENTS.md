# DSDD CLI

Punto de entrada portable de DSDD. Es un wrapper fino: `dsdd.py` localiza un checkout de DSDD y delega en su CLI (`dsdd.cli.main`). No contiene lógica propia, skills ni scripts.

## Uso

```sh
uv run dsdd.py --root /ruta/al/producto status
uv run dsdd.py --root /ruta/al/producto --json validate
```

Acepta los mismos comandos y opciones que `DSDD/scripts/workflow.py` (`setup`, `specs`, `propose`, `plan`, `implement`, `deliver`, `status`, `validate`, `snapshot`, `resume`…). Ejecútalo con `uv` para que PyYAML llegue fijado.

## Localización de DSDD

1. `$DSDD_HOME`, si está definido.
2. `../DSDD` (checkout hermano).

Si ninguno contiene `src/dsdd/cli.py`, falla con un mensaje claro.

## Reglas

- No copiar código de DSDD aquí: cualquier cambio de comportamiento va en `DSDD/`.
- La versión de PyYAML del bloque de cabecera de `dsdd.py` y `requirements.txt` debe coincidir con la de `DSDD/pyproject.toml`.
- No hay `.venv`, `__pycache__` ni `.DS_Store` versionados (ver `.gitignore`).
