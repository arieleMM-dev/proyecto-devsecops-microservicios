# ShopLite Microservices — Pipeline DevSecOps (SEMMA + GitHub Actions + Telegram)

Proyecto políglota basado en **3 microservicios independientes** diseñado para el **Proyecto Integrador Parcial II** (*Desarrollo de Software Seguro — ESPE*). Implementa un flujo de integración continua segura (`feature/* -> dev -> test -> main`) con análisis automatizado de vulnerabilidades mediante el modelo de minería de datos SEMMA (`OWASP Top 10:2025` y `OWASP API Security Top 10:2023`), pruebas progresivas por etapa y alertas estructuradas mediante **Telegram Bot API**.

- **Repositorio de microservicios y pipeline:** `https://github.com/arieleMM-dev/proyecto-devsecops-microservicios`
- **Repositorio del modelo de minería de datos (SEMMA):** `https://github.com/arieleMM-dev/modelo-seguridad-semma`
- **Diagrama de arquitectura de la solución:** [docs/arquitectura.md](docs/arquitectura.md)
- **Especificación OpenAPI:** [docs/openapi.json](docs/openapi.json)
- **Informe de mejoras y evidencias:** [docs/informe-mejoras.md](docs/informe-mejoras.md)

---

## 1. Arquitectura de microservicios

| Microservicio | Tecnología | Puerto | Responsabilidad y controles de seguridad |
| :--- | :--- | :---: | :--- |
| `auth-service/` | Python 3.12 | `8001` | JWT `HS256` con expiración, `issuer`, `audience` y validación `hmac.compare_digest`; hash `PBKDF2-SHA256` configurable, limitación de intentos de login y `X-Request-ID`. |
| `catalog-service/` | Node.js 22 | `8002` | Catálogo con paginación acotada (`limit <= 50`), validación estricta de productos, control de rol `admin` (prevención de BFLA), identificadores UUID y apagado graceful. |
| `orders-service/` | Python 3.12 + SQLite | `8003` | Órdenes con SQL parametrizado, prevención de BOLA/IDOR, validación de stock, escrituras serializadas, persistencia configurable por `ORDERS_DB_PATH` y trazabilidad por solicitud. |

---

## 2. Requisitos previos e instalación

### Software requerido (entorno local)
- **Git** 2.40+
- **Python** 3.12+
- **Node.js** 20 o 22+ (con `npm`)
- **Docker** y **Docker Compose** (opcional, para levantar los 3 microservicios en contenedores)
- **GitHub CLI (`gh`)** (solo para aplicar protección de ramas desde terminal por el propietario del repositorio)

### Clonar e instalar dependencias locales

```bash
git clone https://github.com/arieleMM-dev/proyecto-devsecops-microservicios.git
cd proyecto-devsecops-microservicios
cp .env.example .env
```

Antes de iniciar sesión, reemplace los valores de `.env`. `JWT_SECRET` debe tener al menos 16 caracteres (se recomiendan 32 o más); los valores de ejemplo son solo marcadores y no secretos reales. La autenticación incorpora `issuer`/`audience`, coste PBKDF2 configurable (`PBKDF2_ITERATIONS`, valor por defecto `600000`) y bloqueo temporal tras intentos fallidos (`429` con `Retry-After`).

Para ejecutar el escáner SEMMA localmente (opcional, versión fijada por commit para builds reproducibles):

```bash
python3 -m pip install "git+https://github.com/arieleMM-dev/modelo-seguridad-semma.git@b66f1151548e2677cb9ef125e0ac98337d3640c3"
```

---

## 3. Configuración en GitHub (Ramas, Secrets y Telegram)

### 3.1. Protección de ramas (`dev`, `test`, `main`)
Las ramas principales deben estar protegidas prohibiendo `push` directo, exigiendo Pull Request, revisión de `CODEOWNERS` y aprobación obligatoria de los checks del pipeline:

- `1. Validar flujo de ramas y políticas`
- `2. Análisis de vulnerabilidades (Modelo SEMMA)`
- `Veredicto DevSecOps (Check obligatorio)`

Scripts incluidos en el repositorio:

```bash
# macOS / Linux
./.github/devsecops/setup_branch_protection.sh arieleMM-dev/proyecto-devsecops-microservicios
```

```powershell
# Windows PowerShell
.\.github\devsecops\setup_branch_protection.ps1 -Repo "arieleMM-dev/proyecto-devsecops-microservicios"
```

Los archivos críticos del pipeline (`.github/workflows/`, `.github/devsecops/`, `.github/CODEOWNERS`) están protegidos mediante [.github/CODEOWNERS](.github/CODEOWNERS).

### 3.2. Credenciales de Telegram Bot API (`Settings -> Secrets and variables -> Actions`)
Configurar los siguientes **Repository secrets** (nunca en el código fuente):

| Tipo | Nombre | Descripción |
| :--- | :--- | :--- |
| Secret (obligatorio) | `TELEGRAM_BOT_TOKEN` | Token del bot creado con `@BotFather` (con permisos mínimos en el grupo). |
| Secret (obligatorio) | `TELEGRAM_CHAT_ID` | Identificador del chat o grupo de desarrollo donde se reciben las alertas. |
| Secret (opcional) | `TELEGRAM_DIRECT_CHAT_ID` | Identificador numérico de un chat privado de Telegram para recibir una copia directa de la alerta usando el mismo bot. |
| Variable (opcional) | `SIMULATE_MODEL_FAILURE` | Establecer en `true` únicamente para probar el escenario `E08` (error del modelo código `2`) y luego restaurar a `false`. |

#### 3.2.1. Obtención y configuración del secret opcional `TELEGRAM_DIRECT_CHAT_ID`
Por política anti-spam de Telegram Bot API, un bot no puede enviar mensajes directamente a un número telefónico, sino al `chat_id` numérico de un chat privado previamente iniciado por el usuario. Para configurarlo:

1. **Habilitar el chat con el bot:** desde la cuenta personal de Telegram, abrir el bot del proyecto (`DevSecOps Bot`) y enviar `/start`. *(Es normal que el bot no responda, ya que funciona únicamente como emisor desde GitHub Actions.)*
2. **Obtener el `chat_id` personal:** buscar `@userinfobot` (o `@RawDataBot`) en el buscador general de Telegram, iniciar ese chat con `/start` y copiar el valor numérico de **`Id`** (solo dígitos, por ejemplo `1234567890`). Como alternativa, también puede leerse `chat.id` consultando el endpoint `getUpdates` del bot.
3. **Registrar el secret en GitHub:** ir a `Settings -> Secrets and variables -> Actions -> Secrets` -> **New repository secret**:
   - **Name:** `TELEGRAM_DIRECT_CHAT_ID`
   - **Value:** el número de `Id` obtenido (sin espacios ni texto adicional).
   - Mantener intactos `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` (grupo del equipo).
4. **Comportamiento en el pipeline:** en los jobs aislados `2b` y `5b` de [.github/workflows/devsecops-pipeline.yml](.github/workflows/devsecops-pipeline.yml), tras notificar al grupo, el workflow verifica si `TELEGRAM_DIRECT_CHAT_ID` tiene valor; si está definido, envía una copia de la misma alerta estructurada al chat privado con `--soft-fail`, y si no existe, omite el paso sin afectar el flujo.

**Medidas de seguridad aplicadas en notificaciones:**
- Los jobs `notificar-telegram` y `notificar-telegram-main` no ejecutan `actions/checkout` del PR (aislamiento de secretos ante código no confiable).
- Comunicación exclusivamente por HTTPS hacia `api.telegram.org`, sin fragmentos de código fuente ni credenciales en logs.
- Bandera `--soft-fail` habilitada tanto en el envío al grupo como en la copia privada para garantizar que un fallo de Telegram se registre sin desbloquear el merge (`E12`).

---

## 4. Flujo obligatorio de ramas y controles del pipeline

El único flujo permitido es:

```text
feature/*  --PR-->  dev  --PR-->  test  --PR-->  main
```

- **Integraciones permitidas:** `feature/* -> dev`, `dev -> test`, `test -> main`.
- **Integraciones bloqueadas automáticamente:** `feature/* -> test`, `feature/* -> main`, `dev -> main` y cualquier `push` directo a `dev`, `test` o `main`.

### Trabajo diario de cada integrante

```bash
git fetch origin
git checkout -b feature/mi-funcionalidad origin/dev
# ... implementar cambios y probar localmente ...
git add .
git commit -m "feat(modulo): descripcion del cambio"
git push -u origin feature/mi-funcionalidad
# Abrir Pull Request hacia dev en GitHub
```

### Controles progresivos por etapa (Tabla 2)

| Control | `DEV` | `TEST` | `MAIN` | Implementación |
| :--- | :---: | :---: | :---: | :--- |
| Validación de ramas y políticas | Sí | Sí | Sí | `modelo-seguridad check-branch` |
| Modelo SEMMA (OWASP 2025 / API 2023) | Sí | Sí | Sí | `modelo-seguridad scan` sobre `git diff` |
| Compilación de microservicios | Sí | Sí | Sí | `py_compile` (`auth`, `orders`) + `npm --prefix catalog-service run build` |
| Pruebas unitarias | Sí | Sí | Sí | `auth-service/tests/`, `catalog-service/test/`, `orders-service/tests/` |
| Pruebas de integración | Sí | Sí | Sí | `tests/test_integration.py` |
| Pruebas funcionales | — | Sí | Sí | `tests/test_functional.py` |
| Pruebas de API | — | Sí | Sí | `tests/test_api_endpoints.py` + validación `docs/openapi.json` |
| Pruebas de autenticación y autorización | — | Sí | Sí | `tests/test_auth_authz.py` (`401`, `alg: none`, `403` BFLA y BOLA) |
| Validación final de seguridad | — | — | Sí | Escaneo total del repo, procedencia exclusiva `test`, gobierno y versión estable |
| Reportes JSON/HTML (artefactos) | Sí | Sí | Sí | `devsecops-report/analisis.json` y `analisis.html` |
| Notificación Telegram | Sí | Sí | Sí | Jobs aislados `2b` y `5b` ante vulnerabilidades o error código `2` |

### Códigos de salida del modelo SEMMA (Tabla 1)
- `0`: Sin vulnerabilidades bloqueantes (`critica`/`alta`). Control aprobado.
- `1`: Vulnerabilidades bloqueantes detectadas. Merge bloqueado y alerta por Telegram.
- `2`: Error durante la ejecución del modelo. Bloqueo preventivo del merge y alerta por Telegram.

---

## 5. Ejecución local

### Pruebas unitarias y de etapa

```bash
# Compilación / verificación de sintaxis
python3 -m py_compile auth-service/app.py orders-service/app.py
npm --prefix catalog-service run build

# Pruebas unitarias de cada microservicio
python3 -m unittest discover -s auth-service/tests -p "test_*.py" -v
npm --prefix catalog-service test
python3 -m unittest discover -s orders-service/tests -p "test_*.py" -v

# Pruebas de integración, funcionales, API y autenticación/autorización
python3 -m unittest discover -s tests -p "test_*.py" -v

# Validación del contrato OpenAPI (instala el validador fijado en package-lock)
npm --prefix catalog-service ci
npm --prefix catalog-service run lint:api
```

### Escaneo local con el modelo SEMMA

```bash
modelo-seguridad scan . --fail-on critica,alta --format json,html --output devsecops-report --replace
```

### Levantar los 3 microservicios con Docker Compose

```bash
# Asegúrese de definir JWT_SECRET y las contraseñas semilla en .env
docker compose up --build
```

Los tres servicios declaran healthchecks y los dependientes esperan a que autenticación y catálogo estén saludables. Las órdenes se guardan en el volumen `orders-data` (`ORDERS_DB_PATH=/data/orders.db`), por lo que sobreviven a reinicios del contenedor. Para una prueba desechable puede eliminarse con `docker compose down -v`.

Las respuestas incluyen `X-Request-ID`; si el cliente envía un valor válido se propaga entre servicios y, en caso contrario, se genera uno automáticamente. No se registran tokens ni contraseñas en este identificador.

---

## 6. Escenarios mínimos de validación (`E01`–`E12`)

| ID | Escenario | Cómo validarlo | Resultado esperado |
| :--- | :--- | :--- | :--- |
| `E01` | PR `feature/* -> dev` limpia | Cambio seguro desde `feature/*` hacia `dev` | Controles en verde y merge habilitado |
| `E02` | PR `feature/* -> dev` con vulnerabilidad | Introducir vulnerabilidad bloqueante (ej. SQLi en `orders-service`) | Código `1`, merge bloqueado y alerta en Telegram |
| `E03` | PR `feature/* -> test` | Abrir PR saltando `dev` | Job 1 falla e impide merge |
| `E04` | PR `feature/* -> main` | Abrir PR directo a `main` | Job 1 falla e impide merge |
| `E05` | PR `dev -> main` | Abrir PR saltando `test` | Job 1 falla e impide merge |
| `E06` | PR `dev -> test` válida | Promover cambios integrados de `dev` a `test` | Controles `DEV` + `TEST` exitosos, promoción habilitada |
| `E07` | PR `test -> main` válida | Promover cambios validados de `test` a `main` | Escaneo total exitoso, merge habilitado y liberación etiquetada manualmente |
| `E08` | Fallo de ejecución del modelo | Activar variable `SIMULATE_MODEL_FAILURE=true` en una PR | Código `2`, bloqueo preventivo del merge y alerta en Telegram |
| `E09` | Fallo en pruebas automatizadas | Romper una prueba unitaria sin vulnerabilidades | Job `DEV`/`TEST` falla y bloquea el merge |
| `E10` | Corrección y nuevo commit | Corregir vulnerabilidad en la misma rama `feature/*` y hacer `push` | Reejecución automática del pipeline en verde |
| `E11` | `push` directo a rama protegida | Ejecutar `git push origin dev` (o `test`/`main`) | Operación rechazada por Branch Protection |
| `E12` | Fallo al enviar notificación Telegram | Usar temporalmente un `TELEGRAM_CHAT_ID` inválido en PR vulnerable | Error registrado en logs (`--soft-fail`), merge sigue bloqueado |

### Publicar una versión estable después de integrar en `main`

```bash
git switch main
git pull origin main
git tag -a v1.1.0 -m "ShopLite Microservices v1.1.0"
git push origin v1.1.0
```

El pipeline valida la liberación, pero la creación del tag se mantiene como una acción humana explícita para evitar publicaciones accidentales.

- Validación E01: flujo limpio `feature/* -> dev`.
- Validación E08: simulación de fallo durante la ejecución del modelo SEMMA (código `2`).
