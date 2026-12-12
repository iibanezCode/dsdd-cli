# DSDD CLI

Punto de entrada portable de DSDD. Es un wrapper fino: `dsdd_cli.py` localiza un checkout de DSDD y delega en su CLI (`dsdd.cli.main`). Solo añade `doctor`; no contiene skills ni scripts.

## Uso

Ver `README.md`. Entrada: `dsdd_cli.py` (comando `dsdd` al instalar con `uv tool install -e .`). Acepta los mismos comandos y opciones que `DSDD/scripts/workflow.py`, más `doctor` (propio de este wrapper). `--root` es opcional porque DSDD descubre el producto.

## Localización de DSDD

1. `$DSDD_HOME`, si está definido.
2. `../DSDD` (checkout hermano).

Si ninguno contiene `src/dsdd/cli.py`, falla con un mensaje claro.

## Reglas

- No copiar código de DSDD aquí: cualquier cambio de comportamiento va en `DSDD/`.
- La versión de PyYAML del bloque de cabecera de `dsdd_cli.py` y `pyproject.toml` debe coincidir con la de `DSDD/pyproject.toml`.
- No hay `.venv`, `__pycache__` ni `.DS_Store` versionados (ver `.gitignore`).
