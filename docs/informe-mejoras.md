# Informe integral del proyecto — ShopLite Microservices

- **Asignatura:** Desarrollo de Software Seguro
- **Institución:** ESPE
- **Fecha:** 14 de diciembre de 2026
- **Repositorio:** [proyecto-devsecops-microservicios](https://github.com/arieleMM-dev/proyecto-devsecops-microservicios)
- **Modelo de seguridad:** [modelo-seguridad-semma](https://github.com/arieleMM-dev/modelo-seguridad-semma)

---

## 1. Resumen ejecutivo

ShopLite Microservices es un proyecto políglota que implementa una tienda simplificada mediante tres servicios independientes: autenticación, catálogo y órdenes. Su propósito no es únicamente exponer endpoints, sino demostrar cómo integrar controles de seguridad en el diseño, las pruebas y el ciclo de entrega.

El proyecto combina:

- Microservicios Python y Node.js sin frameworks web pesados.
- Autenticación JWT y autorización por rol y propiedad del recurso.
- Consultas SQL parametrizadas, validación de entradas y límites de consumo.
- Pruebas unitarias, de integración, funcionales, de API y de autorización.
- Pipeline DevSecOps con promoción `feature/* → dev → test → main`.
- Análisis SEMMA, artefactos de seguridad y alertas por Telegram.
- Despliegue con Docker, healthchecks, usuarios no root y persistencia de órdenes.

Este informe describe el proyecto completo y utiliza como evidencia la ejecución local de **21 pruebas automatizadas**, la validación del contrato OpenAPI y un flujo extremo a extremo en Docker. Las mejoras recientes se organizan en PR temáticos para facilitar su revisión.

## 2. Objetivos y alcance

### 2.1 Objetivo general

Construir una solución de microservicios con controles de seguridad verificables y un pipeline que impida la promoción de cambios cuando existan vulnerabilidades bloqueantes, errores del modelo o pruebas fallidas.

### 2.2 Objetivos específicos

1. Separar responsabilidades de autenticación, catálogo y órdenes.
2. Prevenir debilidades frecuentes de aplicaciones y APIs: credenciales expuestas, BFLA, BOLA/IDOR, inyección SQL y consumo sin límites.
3. Automatizar controles progresivos por ambiente.
4. Mantener trazabilidad de hallazgos, ejecuciones y decisiones de bloqueo.
5. Documentar un contrato API reutilizable por consumidores y pruebas.

### 2.3 Alcance y limitaciones

La solución representa un flujo comercial simplificado. No incluye pagos, frontend, gestión real de inventario ni un proveedor externo de identidad. Los productos y usuarios se mantienen en memoria; las órdenes pueden persistirse en SQLite mediante un volumen. Estas decisiones son adecuadas para una demostración académica, pero no equivalen a una plataforma productiva.

## 3. Arquitectura del proyecto

![Arquitectura del proyecto ShopLite](evidencias/arquitectura-proyecto.png)

### 3.1 Componentes

| Servicio | Tecnología | Puerto interno | Responsabilidad |
|---|---|---:|---|
| `auth-service` | Python 3.12 | 8001 | Usuarios, hash de contraseñas, emisión y verificación de JWT. |
| `catalog-service` | Node.js 22 | 8002 | Productos, paginación, validación y creación restringida a administradores. |
| `orders-service` | Python 3.12 + SQLite | 8003 | Órdenes, propiedad por usuario, consulta de productos y persistencia. |

Los servicios se comunican por HTTP dentro de la red de Docker Compose. Catálogo y órdenes delegan la validación del token en `auth-service`; órdenes obtiene el precio desde catálogo para evitar que el cliente manipule el importe.

### 3.2 Flujo principal

1. El cliente envía credenciales a `POST /auth/login`.
2. `auth-service` valida la contraseña y devuelve un JWT de corta duración.
3. El cliente consulta `GET /products` o crea una orden en `POST /orders`.
4. `orders-service` valida el token, consulta el producto y calcula el total con el precio del catálogo.
5. La orden queda asociada al `sub` del token; otro cliente no puede consultarla.

Las respuestas incorporan `X-Request-ID`. Si el cliente envía un identificador válido, este se conserva y propaga en las llamadas internas; si no, el servicio genera uno.

## 4. Contrato API

El contrato se mantiene en `docs/openapi.json` e incluye servidores por servicio, esquemas, parámetros, ejemplos, seguridad Bearer y respuestas de error.

![Contrato OpenAPI del proyecto](evidencias/openapi-contrato.png)

| Método y ruta | Servicio | Acceso | Resultado principal |
|---|---|---|---|
| `GET /health` | Todos | Público | Estado del servicio. |
| `POST /auth/login` | Auth | Público, limitado por IP | Token JWT y rol. |
| `POST /auth/verify` | Auth | Bearer | Validez, sujeto y rol del token. |
| `GET /products` | Catálogo | Público | Lista paginada, máximo 50 elementos. |
| `POST /products` | Catálogo | Administrador | Crea un producto. |
| `GET /products/{id}` | Catálogo | Público | Detalle de producto. |
| `GET /orders` | Órdenes | Autenticado | Órdenes propias; todas para administrador. |
| `POST /orders` | Órdenes | Autenticado | Crea una orden validando producto y stock. |
| `GET /orders/{id}` | Órdenes | Propietario o admin | Consulta una orden autorizada. |

La validación se ejecuta con Redocly y el lockfile del proyecto:

```bash
npm --prefix catalog-service ci
npm --prefix catalog-service run lint:api
```

Resultado: **OpenAPI description is valid**. Redocly mantiene dos advertencias no bloqueantes sobre respuestas 4XX en endpoints públicos; la regla no está deshabilitada. Evidencia textual: [openapi-lint.txt](evidencias/openapi-lint.txt).

### 4.1 Evidencia de un endpoint en ejecución

![Respuesta real del catálogo](evidencias/api-catalogo.png)

## 5. Controles de seguridad

| Riesgo o debilidad | Control implementado | Evidencia |
|---|---|---|
| Contraseñas almacenadas de forma reversible | PBKDF2-SHA256 con salt aleatorio y coste configurable; comparación en tiempo constante. | `auth-service/app.py` y pruebas unitarias. |
| Tokens manipulados o algoritmo no permitido | JWT HS256 con firma HMAC, `exp`, `iss` y `aud`; rechazo de tokens con otro algoritmo. | Pruebas de manipulación, expiración y `alg: none`. |
| Fuerza bruta sobre login | Limitación de intentos fallidos por IP, respuesta `429` y cabecera `Retry-After`. | `test_login_rate_limit_and_request_id`. |
| BFLA: cliente creando productos | Verificación del rol `admin` antes de `POST /products`. | Respuesta `403` para cliente. |
| BOLA/IDOR: acceso a órdenes ajenas | Comparación entre `owner_id` y `sub`; administrador puede auditar. | Respuestas `403` para otro cliente y `200` para propietario/admin. |
| Inyección SQL | Consultas con marcadores `?`, incluso en búsquedas y listados. | Repositorio de órdenes y pruebas de persistencia. |
| Entradas excesivas o inválidas | Límite de 16 KB, paginación máxima 50, cantidad entre 1 y 100, precio/stock acotados y rechazo de booleanos como cantidad. | Pruebas API y de catálogo. |
| SSRF en llamadas internas | Lista de hosts permitidos, esquemas controlados y timeouts de tres segundos. | `ALLOWED_INTERNAL_HOSTS` y validación de URL. |
| Respuestas almacenadas indebidamente | `Cache-Control: no-store` en respuestas de autenticación, catálogo y órdenes. | Pruebas de cabeceras. |
| Contenedores con privilegios innecesarios | Usuario no root, `read_only`, `no-new-privileges`, healthchecks y `.dockerignore`. | Dockerfiles y `docker-compose.yml`. |

El limitador de login es local a cada instancia. Para un despliegue con varias réplicas debe trasladarse a un gateway o a un almacén compartido.

## 6. Pipeline DevSecOps

![Pipeline DevSecOps del proyecto](evidencias/pipeline-proyecto.png)

### 6.1 Flujo de ramas

```text
feature/* ──PR──> dev ──PR──> test ──PR──> main
```

Los saltos `feature/* → test`, `feature/* → main` y `dev → main` se rechazan. Los scripts de protección exigen Pull Request, revisión de CODEOWNERS, una aprobación, checks obligatorios y prohibición de force-push/eliminación.

### 6.2 Controles por etapa

| Control | DEV | TEST | MAIN |
|---|:---:|:---:|:---:|
| Validación de ramas | Sí | Sí | Sí |
| Análisis SEMMA | Sí | Sí | Sí |
| Compilación y pruebas unitarias | Sí | Sí | Sí |
| Integración | Sí | Sí | Sí |
| Funcionales, API y auth/authz | — | Sí | Sí |
| Validación final total | — | — | Sí |
| Artefactos y notificación | Sí | Sí | Sí |

El job **Veredicto DevSecOps** consolida los resultados. El código del modelo `1` bloquea por vulnerabilidades; el código `2` bloquea preventivamente por error de ejecución.

### 6.3 Cadena de suministro y secretos

- GitHub Actions se referencian por SHA completo.
- El CLI SEMMA se instala desde un commit fijo, no desde una rama mutable.
- Dependabot propone actualizaciones de Actions, npm, pip y Docker.
- Los jobs de Telegram no descargan el código del PR.
- Los envíos al grupo y al chat privado opcional usan `--soft-fail`.
- Los artefactos incluyen análisis JSON/HTML y metadatos de trazabilidad.

## 7. Persistencia y despliegue

`orders-service` utiliza SQLite con una conexión protegida por `RLock`. En Docker Compose se define `ORDERS_DB_PATH=/data/orders.db` y se monta el volumen `orders-data`. El directorio `/data` pertenece al usuario no root de la imagen.

Los tres servicios tienen healthchecks. Catálogo espera a que auth esté saludable y órdenes espera a auth y catálogo. Los puertos del host pueden cambiarse sin modificar los puertos internos:

```powershell
$env:AUTH_HOST_PORT=18001
$env:CATALOG_HOST_PORT=18002
$env:ORDERS_HOST_PORT=18003
docker compose --env-file .env.example up --build -d
```

### 7.1 Prueba de persistencia

![Despliegue Docker y persistencia](evidencias/docker-e2e.png)

Se ejecutó el flujo login → creación de producto → creación de orden → consulta, se reinició `orders-service` y se recuperó la misma orden. El resultado estructurado se encuentra en [docker-e2e.json](evidencias/docker-e2e.json).

## 8. Estrategia y resultados de pruebas

| Nivel | Contenido | Resultado |
|---|---|---:|
| Unitarias auth | Hash, compatibilidad, coste PBKDF2, JWT, expiración, secreto corto y rate limiting | 7 |
| Unitarias orders | Propiedad, aislamiento, persistencia y escrituras concurrentes | 2 |
| Unitarias catalog | Health, paginación, request ID, autenticación, autorización y validación | 3 |
| API y contrato | OpenAPI, esquemas de seguridad, cabeceras, entradas y stock | 3 |
| Auth/authz | `alg: none`, BFLA, BOLA y listado aislado por usuario | 3 |
| Funcional | Admin crea producto y cliente lo ordena | 1 |
| Integración | Comunicación real entre los tres servicios | 1 |
| **Total** |  | **21 aprobadas** |

### 8.1 Pruebas unitarias

![Pruebas unitarias del proyecto](evidencias/pruebas-unitarias.png)

Salidas: [pruebas-unitarias.txt](evidencias/pruebas-unitarias.txt), [python312-unitarias.txt](evidencias/python312-unitarias.txt) y [node22-unitarias.txt](evidencias/node22-unitarias.txt).

### 8.2 Integración y etapa TEST

![Pruebas de integración y etapa TEST](evidencias/pruebas-integracion.png)

Salida completa: [pruebas-integracion.txt](evidencias/pruebas-integracion.txt).

Las pruebas no se limitan a mocks: `MicroservicesCluster` levanta los tres servicios, ejecuta llamadas HTTP reales y cierra los recursos al finalizar.

## 9. Mejoras incorporadas y organización de PR

Las mejoras se dividieron en ramas pequeñas para evitar un PR monolítico. Cada rama contiene un commit funcional y fue sincronizada con `dev`; el diff del PR muestra solamente su alcance temático.

| PR | Rama | Alcance | Commit principal |
|---:|---|---|---|
| [#24](https://github.com/arieleMM-dev/proyecto-devsecops-microservicios/pull/24) | `feature/devsecops-supply-chain` | Actions/CLI por SHA, Dependabot, gobierno y validación OpenAPI en CI | `2e73526` |
| [#25](https://github.com/arieleMM-dev/proyecto-devsecops-microservicios/pull/25) | `feature/auth-hardening` | PBKDF2, JWT, rate limiting, request ID y pruebas | `b33bcfc`, `4d79334` |
| [#26](https://github.com/arieleMM-dev/proyecto-devsecops-microservicios/pull/26) | `feature/catalog-validation` | Validación de productos, UUID, trazabilidad y graceful shutdown | `17c4f04` |
| [#27](https://github.com/arieleMM-dev/proyecto-devsecops-microservicios/pull/27) | `feature/orders-runtime` | Persistencia, concurrencia, stock, healthchecks y Compose | `6a6dcbe`, `6775c51` |
| [#28](https://github.com/arieleMM-dev/proyecto-devsecops-microservicios/pull/28) | `feature/api-contract-testing` | OpenAPI, Redocly y pruebas API/authz ampliadas | `3ad13a5`, `ee19880` |
| [#30](https://github.com/arieleMM-dev/proyecto-devsecops-microservicios/pull/30) | `feature/docs-project-report` | README, arquitectura, informe integral y evidencias | `3c605a6`, `d461491`, `4eb583f` |

## 10. Repositorio y trazabilidad

![Repositorio del proyecto en GitHub](evidencias/repositorio-github.png)

El historial del proyecto conserva los escenarios E01–E12, las promociones entre ambientes y los PR anteriores. Los nuevos PR se dirigen a `dev` para respetar el flujo establecido.

## 11. Limitaciones y trabajo futuro

1. Migrar órdenes a PostgreSQL para escalamiento horizontal y operaciones transaccionales.
2. Implementar reserva/descuento de inventario de forma atómica e idempotencia en `POST /orders`.
3. Representar importes como `Decimal`, `NUMERIC` o centavos enteros.
4. Externalizar el rate limiting y agregar TLS, gateway y políticas de red.
5. Incorporar métricas, trazas distribuidas y logs estructurados sin datos sensibles.
6. Ejecutar y revisar los checks reales de GitHub Actions, SEMMA y Telegram en cada PR.

## 12. Conclusiones

El proyecto demuestra que la seguridad puede incorporarse como una propiedad verificable del software y no como una revisión final. Los controles de autenticación, autorización, validación y persistencia se acompañan de pruebas reproducibles; el pipeline agrega gobierno y bloqueo progresivo.

Las mejoras recientes aumentan la robustez sin cambiar la arquitectura ni el propósito académico. El siguiente salto hacia producción requiere principalmente persistencia transaccional, operación distribuida y validación continua en GitHub Actions.

---

### Anexos de evidencia

- [Estado de contenedores Docker](evidencias/docker-ps.txt)
- [Resultado E2E estructurado](evidencias/docker-e2e.json)
- [Validación OpenAPI](evidencias/openapi-lint.txt)
- [Pruebas unitarias](evidencias/pruebas-unitarias.txt)
- [Pruebas de integración](evidencias/pruebas-integracion.txt)
- [Pruebas Python 3.12](evidencias/python312-unitarias.txt)
- [Pruebas Node.js 22](evidencias/node22-unitarias.txt)
