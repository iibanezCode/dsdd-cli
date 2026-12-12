# DSDD CLI

Comando `dsdd` para usar [DSDD](https://github.com/iibanezCode/dsdd-multirepo) desde cualquier terminal. Es un wrapper fino: localiza un checkout de DSDD y delega en su CLI, con todos sus comandos (`setup`, `specs`, `propose`, `plan`, `implement`, `integrate`, `deliver`, `status`, `validate`, `snapshot`, `resume`…). Añade `doctor`, que diagnostica el entorno.

## Instalación

Necesita Python 3.11+, `git` y `uv`, además de un checkout de DSDD.

```sh
uv tool install -e ~/Documents/Personal/dsdd-cli   # deja el comando `dsdd` en el PATH
```

Sin instalar: `uv run ~/Documents/Personal/dsdd-cli/dsdd_cli.py <comando>`.

El checkout de DSDD se busca en `$DSDD_HOME` y, si no está definido, en `../DSDD` (hermano de este repo).

## Uso

```sh
dsdd doctor                  # entorno, checkout de DSDD, producto y repos
dsdd status                  # estado del producto
dsdd --json validate
dsdd --root /ruta/al/producto status
```

`--root` es opcional: DSDD descubre el producto desde el directorio actual (un `product.yaml` en el repo o junto a él) o con los productos ya registrados. Si hay varios candidatos, pide `--root`.

`doctor` sale con 0 si todo está bien y con 2 si hay algún fallo; admite `--json`, `--root` y `--state-dir`.

## Tests

```sh
uv run --with PyYAML==6.0.3 python -m unittest discover -s tests -v
```
