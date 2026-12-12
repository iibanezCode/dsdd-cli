# DSDD CLI

Punto de entrada portable del bootstrap de DSDD. Es una copia del subárbol `plugins/batura-quality` de Batura Quality 0.6.0 (commit upstream `9a5bee7378ada244827d6c374a469a80b2a2bab9`) más un `dsdd.py` que lo expone sin depender de Claude Code. El detalle de procedencia y las huellas están en `DSDD.md`.

## Estructura

- `dsdd.py`: entrada. Recibe `--root <directorio con product.yaml>` y un comando: `doctor`, `validate` o `status` (este último siempre de solo lectura, añade `--no-fetch`).
- `scripts/`: scripts de Batura (`doctor.py`, `status.py`, `validate.py`, `collect_run.py`, `record_result.py`, `merge.py`, etc.). `scripts/tests/` tiene la suite de fixtures del upstream.
- `skills/`, `agents/`, `commands/`, `hooks/`, `reference/`, `templates/`, `.claude-plugin/`: material del plugin original. Son referencia y adaptadores, no lógica propia de este repo.

## Comandos

```sh
pip install -r requirements.txt            # PyYAML fijado
python scripts/tests/test_scripts.py       # suite de fixtures del upstream
python dsdd.py --root /ruta/al/producto doctor
```

## Reglas

- Mantener el contenido importado tal cual viene del upstream. Si hay que desviarse, que quede en `dsdd.py` o en un cambio explícito y documentado en `DSDD.md`, para que se pueda saber qué difiere del origen.
- Los scripts de recogida de evidencias y escritura de releases (`collect_run.py`, `record_result.py`, `merge.py`…) están solo para pruebas de compatibilidad. No exponerlos desde `dsdd.py` ni usarlos con un producto real: las operaciones de release de FitOS están pendientes de validar procedencia y de un procedimiento de cierre aislado y verificado.
- `status` no debe hacer `fetch` ni escribir en el producto.
- Las dependencias van fijadas con versión exacta en `requirements.txt`.
- No hay `.venv`, `__pycache__` ni `.DS_Store` versionados (ver `.gitignore`).
