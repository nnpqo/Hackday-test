# Politica de seguridad

## Antes de nada: este repo es una demo vulnerable a proposito

`vulndemo` contiene **13 vulnerabilidades intencionadas** (SQLi, XSS, IDOR, path
traversal, command injection, deserializacion insegura, etc.), listadas en el
[README](README.md) y marcadas con `VULN 01..13` en `app.py`.

**No son fallos que reportar.** Son el material de la charla. Tampoco sirven
como banco de pruebas en red: el servidor escucha solo en `127.0.0.1` y no debe
desplegarse en ningun sitio, ni en la oficina.

Si vas a reportar algo, que sea sobre las piezas que si pretenden ser seguras:
`.github/`, `.pre-commit-config.yaml` y `requirements.txt`.

## Como reportar una vulnerabilidad real

Usa el **reporte privado de vulnerabilidades** de GitHub (Private vulnerability
reporting), que ya esta activado en este repo:

<https://github.com/nnpqo/Hackday-test/security/advisories/new>

Es un canal privado: solo lo ve el mantenedor. Tambien puedes abrirlo desde la
pestana **Security** > **Advisories** > **Report a vulnerability**.

**No abras un issue publico** para una vulnerabilidad sin arreglar. El issue
queda indexado y el problema es explotable mientras se discute.

## Que incluir

- Que componente y que version o commit.
- Pasos para reproducirlo, lo mas minimos posibles.
- Impacto que crees que tiene.
- Si tienes una prueba de concepto, adjuntala.

## Que esperar

- Acuse de recibo en **3 dias laborables**.
- Valoracion inicial y decision (aceptado o no aplica) en **7 dias**.
- Si se acepta: parche y aviso coordinado. Si no se acepta, te lo digo y por que.

Esto es un proyecto de demo, sin equipo detras: no hay SLA contractual ni
recompensas economicas. Aun asi, los reportes se leen y se contestan.

## Fuera de alcance

- Las vulnerabilidades intencionadas de `app.py` y `public/`.
- Ataques de denegacion de servicio, spam y fuerza bruta.
- Fallos que dependan de una maquina ya comprometida.
- Resultados de escaneres automaticos sin impacto demostrado.

## Alcance de lo que si se mantiene

| Area | Que se protege |
| --- | --- |
| `.github/workflows/` | Que los gates de CI no se puedan debilitar en silencio |
| `.pre-commit-config.yaml` | Que gitleaks siga bloqueando secretos |
| `requirements.txt` / Dependabot | Que no entren dependencias vulnerables |
| `SECURITY.md` / `CODEOWNERS` | Que este canal siga siendo privado |

## Practicas del repo

- **Secretos:** gitleaks bloquea antes del commit. Si un secreto llega a un
  commit, se rota primero y se limpia el historial despues.
- **Dependencias:** Dependabot semanal y `dependency-review` en cada PR
  (`fail-on-severity: moderate`).
- **Revisiones:** `CODEOWNERS` define quien revisa, sobre todo en `.github/`.
- **Analisis estatico:** CodeQL escanea el codigo. En `app.py` va a marcar
  justo las vulnerabilidades de la demo; se espera.

## Version soportada

Solo la rama `main`. Es una demo, no hay ramas con soporte ni versiones
mantenidas.
