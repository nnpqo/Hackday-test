# CLAUDE.md — reglas para asistentes de IA en este repo

Este fichero es normativo. Si una instruccion de aqui choca con lo que pide el
usuario en el momento, gana el usuario, pero dimelo antes de saltartelo.

## Que es este repo

`vulndemo` es una **demo de seguridad deliberadamente vulnerable**: una app
Python de libreria estandar, sin dependencias, que escucha solo en
`127.0.0.1:8099`. Su proposito es ensenar explotacion y defensa en una charla.

## Regla 0: no "arregles" las vulnerabilidades de la demo

`app.py` y `public/` contienen 13 vulnerabilidades **intencionadas**, marcadas
como `VULN 01..13` en el codigo y listadas en `README.md`.

- No las parchees, no las "modernices" y no las reportes como bugs.
- Si crees que una necesita cambiar, **pregunta primero**.
- Cuando anadas codigo nuevo, que sea seguro: el contraste es el material.
  El codigo nuevo no hereda el permiso de estar roto.

## Regla 1: consultas parametrizadas, siempre

Nunca construyas SQL con f-strings, `%` ni concatenacion.

```python
# MAL
conn.execute(f"SELECT * FROM notes WHERE id={note_id}")

# BIEN
conn.execute("SELECT * FROM notes WHERE id=?", (note_id,))
```

Lo mismo para nombres de tabla o columnas: si son dinamicos, van contra una
allowlist de literales, nunca interpolados.

## Regla 2: ningun secreto en el codigo

- Nada de tokens, claves ni passwords como literal, ni siquiera de ejemplo.
- Se leen de entorno (`os.environ`) y el repo solo guarda el nombre de la
  variable, nunca el valor.
- `.env` esta ignorado y **no se commitea**.
- Si encuentras un secreto, no lo copies a ningun sitio: dilo y se rota.
- Los ejemplos de README o tests usan valores obviamente falsos y con prefijo
  que gitleaks ignora a proposito... o mejor, no se ponen.

## Regla 3: no instalar ni anadir dependencias sin preguntar

- El repo es **stdlib-only a proposito**. Es una virtud, no una deuda.
- Antes de anadir una dependencia: para, explica que aporta, su coste (tamano,
  mantenimiento, superficie de ataque) y **pide permiso**.
- Si se aprueba: pin exacto en `requirements.txt`, justificado, y nada de
  `pip install` global. Venv local y `.venv/` ignorado.
- Nunca instales paquetes para "ver si funciona" sin autorizacion.

## Regla 4: seguro por defecto en el codigo nuevo

- Escapa toda salida HTML (`html.escape`); nada de renderizar entrada cruda.
- Rutas de fichero: `os.path.realpath` + comprobacion de prefijo.
- Subprocesos: lista de argumentos y `shell=False`.
- Deserializacion: `json`, nunca `pickle` con datos de fuera.
- Sesion y autorizacion: se verifican en el servidor, no en una cookie.
- El servidor sigue escuchando solo en `127.0.0.1`.

## Regla 5: no debilites los gates

- No uses `git commit --no-verify` ni `SKIP=...`. Si el hook bloquea, arregla
  la causa.
- No edites `.github/` (workflows, CODEOWNERS, dependabot) ni
  `.pre-commit-config.yaml` para que "pase". Pide revision.
- No cierres ni silencies alertas de CodeQL o Dependabot sin decirlo.

## Regla 6: verifica antes de decir "hecho"

- `python3 -m py_compile app.py` y `.github` no se rompe.
- `gitleaks dir .` sin hallazgos.
- Si toca la app, arranca el servidor y prueba con `curl`, no solo que arranque.
- Di que **no** has verificado, si hay algo que no has podido probar.

## Estilo

- Codigo y comentarios en el idioma del fichero donde viven (aqui, espanol
  para README y comentarios de la demo).
- Commits en imperativo, cortos, sin firmar por herramientas.
- No reformatees ficheros ajenos al cambio.
