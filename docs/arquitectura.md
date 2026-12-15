# Arquitectura de la Solución DevSecOps — ShopLite Microservices

Este documento describe la arquitectura implementada para el **Proyecto Integrador Parcial II** (*Desarrollo de Software Seguro — ESPE*), integrando tres microservicios independientes, protección obligatoria de ramas en GitHub, análisis automatizado de vulnerabilidades mediante el modelo de minería de datos SEMMA (`OWASP Top 10:2025` y `OWASP API Security Top 10:2023`), pruebas progresivas por etapa y notificaciones aisladas por Telegram Bot API.

## 1. Arquitectura general del pipeline DevSecOps

```mermaid
flowchart TB
    subgraph Dev["Entorno de desarrollo del equipo"]
        D1["Desarrolladores (@arieleMM-dev, @afvillacres, @mt-arl)"]
        F["Ramas temporales feature/* (creadas desde dev)"]
        D1 --> F
    end

    subgraph GH["Repositorio GitHub: proyecto-devsecops-microservicios"]
        DEV["Rama protegida: dev"]
        TEST["Rama protegida: test"]
        MAIN["Rama protegida: main (versiones estables v1.0.0+)"]
        GOV["Gobierno: Branch Protection + CODEOWNERS"]
        F -- "Pull Request" --> DEV
        DEV -- "Pull Request" --> TEST
        TEST -- "Pull Request" --> MAIN
    end

    subgraph CI["GitHub Actions: .github/workflows/devsecops-pipeline.yml"]
        J1["1. Validar flujo de ramas y políticas"]
        J2["2. Análisis SEMMA sobre git diff (códigos 0 / 1 / 2)"]
        J2B["2b. Notificar por Telegram (job aislado sin checkout)"]
        J3["3. Controles Etapa DEV (build, unitarias e integración)"]
        J4["4. Controles Etapa TEST (funcionales, API y auth/authz)"]
        J5["5. Validación final Etapa MAIN (escaneo total + políticas)"]
        J5B["5b. Notificar fallo MAIN por Telegram (aislado)"]
        JV["Veredicto DevSecOps (Check obligatorio)"]

        J1 --> J2
        J2 -- "Código 0" --> J3
        J2 -- "Código 1 o 2" --> J2B
        J3 -- "Etapa TEST o MAIN" --> J4
        J4 -- "Etapa MAIN" --> J5
        J5 -- "Fallo en MAIN" --> J5B
        J1 & J2 & J3 & J4 & J5 --> JV
    end

    subgraph Ext["Servicios externos y artefactos"]
        ML["Repo modelo SEMMA: arieleMM-dev/modelo-seguridad-semma"]
        ART["Artefactos GitHub Actions: analisis.json, analisis.html, meta.json"]
        SEC["GitHub Secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_DIRECT_CHAT_ID (opcional)"]
        TG["Telegram Bot API (HTTPS) -> Grupo del equipo + Chat privado opcional"]
    end

    GH -- "pull_request / push" --> J1
    ML -- "CLI modelo-seguridad" --> J1
    ML -- "CLI modelo-seguridad" --> J2
    ML -- "CLI modelo-seguridad" --> J5
    J2 --> ART
    J5 --> ART
    ART --> J2B
    ART --> J5B
    SEC --> J2B
    SEC --> J5B
    J2B -- "--soft-fail (E12)" --> TG
    J5B -- "--soft-fail (E12)" --> TG
    JV -- "Aprobar o bloquear merge" --> GH
```

## 2. Arquitectura de microservicios y comunicación interna

```mermaid
flowchart LR
    CLI["Cliente / Suite de pruebas API"]
    AUTH["auth-service (Python 3.12 · :8001)<br/>JWT HS256 + PBKDF2-SHA256"]
    CAT["catalog-service (Node.js 22 · :8002)<br/>Paginación acotada + Control admin (BFLA)"]
    ORD["orders-service (Python 3.12 + SQLite · :8003)<br/>SQL parametrizado + Propiedad (BOLA/IDOR)"]
    DB[("SQLite en volumen<br/>orders-data")]

    CLI -- "POST /auth/login, POST /auth/verify" --> AUTH
    CLI -- "GET/POST /products" --> CAT
    CLI -- "GET/POST /orders" --> ORD
    CAT -- "Validación de token y rol" --> AUTH
    ORD -- "Validación de identidad JWT" --> AUTH
    ORD -- "Consulta de producto y precio" --> CAT
    ORD --> DB
```

## 3. Flujo obligatorio de ramas y controles por etapa

```mermaid
flowchart LR
    FEAT["feature/*<br/>Desarrollo individual"]
    DEV["dev (Protegida)<br/>Build · Unitarias · Integración · SEMMA"]
    TEST["test (Protegida)<br/>Funcionales · API · Auth/Authz · SEMMA"]
    MAIN["main (Protegida)<br/>Escaneo total · Políticas · Tag estable"]

    FEAT -- "Permitido (PR)" --> DEV
    DEV -- "Permitido (PR)" --> TEST
    TEST -- "Permitido (PR)" --> MAIN

    FEAT -. "Bloqueado (E03)" .-> TEST
    FEAT -. "Bloqueado (E04)" .-> MAIN
    DEV -. "Bloqueado (E05)" .-> MAIN
```

## 4. Aislamiento de credenciales y trazabilidad

- **Separación de privilegios en GitHub Actions:** los jobs `notificar-telegram` y `notificar-telegram-main` no ejecutan `actions/checkout` del código de la Pull Request, por lo que código no confiable nunca accede a `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` ni `TELEGRAM_DIRECT_CHAT_ID`.
- **Notificación dual opcional:** con un único bot (`TELEGRAM_BOT_TOKEN`), las alertas se envían obligatoriamente al grupo del equipo (`TELEGRAM_CHAT_ID`) y, cuando `TELEGRAM_DIRECT_CHAT_ID` está configurado en GitHub Secrets, también se envía una copia directa al chat privado previamente habilitado con `/start`.
- **Bloqueo independiente de notificaciones (`E12`):** los envíos a Telegram usan `--soft-fail`; ante fallos de red o credenciales, el incidente queda registrado en logs sin desbloquear el merge.
- **Trazabilidad:** cada ejecución guarda `analisis.json`, `analisis.html` y `meta.json` (commit, actor, PR, ramas origen/destino y URL de ejecución) como artefactos en GitHub Actions.
