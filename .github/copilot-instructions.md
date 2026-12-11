# Instrucciones para asistentes de IA (GitHub Copilot y similares)

Las reglas completas estan en [`../CLAUDE.md`](../CLAUDE.md). Esto es el
resumen operativo, que debe bastar para no romper nada.

## Contexto en una linea

`vulndemo` es una demo **deliberadamente vulnerable** (Python stdlib, solo
`127.0.0.1`). `app.py` y `public/` contienen 13 fallos intencionados marcados
`VULN 01..13`: **no los arregles ni los reportes**, son el material de la
charla. Pregunta antes de tocarlos.

## Reglas duras

1. **SQL parametrizado.** `execute("... WHERE id=?", (x,))`. Nunca f-strings,
   `%` ni concatenacion. Nombres dinamicos, contra allowlist.
2. **Cero secretos en codigo.** Se leen del entorno; `.env` no se commitea.
   Si encuentras uno, no lo copies: dilo.
3. **No anadir dependencias sin preguntar.** El repo es stdlib-only a
   proposito. Explica que aporta, su coste y espera aprobacion. Si se aprueba:
   pin exacto en `requirements.txt` y venv local.
4. **Codigo nuevo, seguro.** Escapa HTML, `realpath` + prefijo en rutas,
   `shell=False`, `json` en vez de `pickle`, autorizacion en servidor.
5. **No debilites los gates.** Nada de `--no-verify` ni `SKIP=`. No edites
   `.github/` ni `.pre-commit-config.yaml` para que algo pase.
6. **Verifica y di la verdad.** Compila, pasa `gitleaks dir .`, prueba con
   `curl` lo que toques, y declara lo que no hayas podido comprobar.

## Al generar codigo

- Sigue el estilo de `app.py` (stdlib, `http.server`, `sqlite3`).
- Prefiere la libreria estandar; casi siempre alcanza.
- Si el cambio afecta a una `VULN`, detente y pregunta.
