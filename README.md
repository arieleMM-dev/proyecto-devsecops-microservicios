# ShopLite Microservices — Proyecto de Prueba DevSecOps (SEMMA + GitHub Actions)

Proyecto políglota basado en **3 microservicios independientes** diseñado para validar el pipeline DevSecOps del Proyecto Integrador Parcial II (`feature/* -> dev -> test -> main`), el modelo supervisado SEMMA (`modelo-seguridad` v2.2.0) y las notificaciones por Telegram.

## Arquitectura de microservicios

| Microservicio | Tecnología | Puerto | Responsabilidad y controles de seguridad |
| :--- | :--- | :---: | :--- |
| `auth-service/` | Python 3.12 | `8001` | Emisión y verificación de JWT (`HS256` con expiración y `hmac.compare_digest`), hash PBKDF2-SHA256, `JWT_SECRET` por variable de entorno. |
| `catalog-service/` | Node.js 22 | `8002` | Catálogo de productos con paginación acotada (`limit <= 50`) y control de rol `admin` (BFLA) en `POST /products`. |
| `orders-service/` | Python 3.12 + SQLite | `8003` | Gestión de órdenes con consultas SQL parametrizadas (`?`), validación de propiedad por usuario (BOLA/IDOR) y comunicación interna validada hacia `auth-service` y `catalog-service`. |

## Suites de pruebas progresivas (Tabla 2)

- **Etapa `DEV` (Compilación, Unitarias e Integración):**
  - `auth-service/tests/test_unit_auth.py`
  - `catalog-service/test/unit.test.js`
  - `orders-service/tests/test_unit_orders.py`
  - `tests/test_integration.py` (levanta los 3 microservicios en puertos locales efímeros y verifica comunicación real entre ellos)
- **Etapa `TEST` (Funcionales, API y Autenticación/Autorización):**
  - `tests/test_functional.py`
  - `tests/test_api_endpoints.py`
  - `tests/test_auth_authz.py` (valida `401` sin/con token inválido o `alg: none`, `403` BFLA y `403` BOLA/IDOR)
- **Etapa `MAIN`:** Validación final de seguridad (escaneo total del repositorio con SEMMA) y verificación de procedencia exclusiva desde `test`.

## Ejecución local de pruebas

```powershell
# Pruebas unitarias de cada microservicio
python -m unittest discover -s auth-service/tests -p "test_*.py" -v
npm --prefix catalog-service test
python -m unittest discover -s orders-service/tests -p "test_*.py" -v

# Pruebas de integración, funcionales, API y autenticación/autorización
python -m unittest discover -s tests -p "test_*.py" -v
```

- Validaci�n E01: flujo limpio feature/* -> dev.
