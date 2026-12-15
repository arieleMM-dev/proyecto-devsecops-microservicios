// catalog-service: Microservicio de catálogo de productos (Node.js)
"use strict";

const http = require("node:http");
const { randomUUID } = require("node:crypto");
const { URL } = require("node:url");

const MAX_PAGE_SIZE = 50;
const MAX_PRICE = 1_000_000;
const MAX_STOCK = 1_000_000;
const REQUEST_ID_PATTERN = /^[A-Za-z0-9._-]{1,64}$/;

function initialProducts() {
  return new Map([
    ["prod-1", { id: "prod-1", name: "Teclado Mecánico", price: 75.0, stock: 20 }],
    ["prod-2", { id: "prod-2", name: "Mouse Ergonómico", price: 35.5, stock: 40 }],
    ["prod-3", { id: "prod-3", name: "Monitor 24 pulgadas", price: 189.99, stock: 12 }],
  ]);
}

function resolveRequestId(header) {
  const candidate = Array.isArray(header) ? header[0] : header || "";
  return REQUEST_ID_PATTERN.test(candidate) ? candidate : randomUUID();
}

function sendJson(res, status, payload, requestId = randomUUID()) {
  const body = Buffer.from(JSON.stringify(payload), "utf8");
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Request-ID": requestId,
    "Content-Length": String(body.length),
  });
  res.end(body);
}

function readJsonBody(req) {
  return new Promise((resolve) => {
    const chunks = [];
    let total = 0;
    req.on("data", (chunk) => {
      total += chunk.length;
      if (total <= 16384) {
        chunks.push(chunk);
      }
    });
    req.on("end", () => {
      if (total === 0 || total > 16384) {
        resolve(null);
        return;
      }
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      } catch {
        resolve(null);
      }
    });
    req.on("error", () => resolve(null));
  });
}

async function verifyBearerToken(authServiceUrl, authHeader, requestId) {
  if (!authServiceUrl || !authHeader || !authHeader.startsWith("Bearer ")) {
    return null;
  }
  let parsed;
  try {
    parsed = new URL(authServiceUrl);
  } catch {
    return null;
  }
  if (!["127.0.0.1", "localhost", "auth-service"].includes(parsed.hostname)) {
    return null;
  }
  try {
    const response = await fetch(`${parsed.origin}/auth/verify`, {
      method: "POST",
      headers: {
        Authorization: authHeader,
        "X-Request-ID": requestId,
      },
      signal: AbortSignal.timeout(3000),
    });
    if (!response.ok) {
      return null;
    }
    const claims = await response.json();
    if (!claims || claims.valid !== true || typeof claims.role !== "string") {
      return null;
    }
    return claims;
  } catch {
    return null;
  }
}

function createServer({ authServiceUrl = process.env.AUTH_SERVICE_URL || "" } = {}) {
  const products = initialProducts();

  return http.createServer(async (req, res) => {
    req.requestId = resolveRequestId(req.headers["x-request-id"]);
    const url = new URL(req.url || "/", "http://localhost");
    const pathname = url.pathname;

    if (req.method === "GET" && pathname === "/health") {
      sendJson(res, 200, { service: "catalog-service", status: "ok" }, req.requestId);
      return;
    }

    if (req.method === "GET" && pathname === "/products") {
      const requestedLimit = Number.parseInt(url.searchParams.get("limit") || "20", 10);
      const safeLimit = Number.isFinite(requestedLimit)
        ? Math.max(1, Math.min(requestedLimit, MAX_PAGE_SIZE))
        : 20;
      const items = Array.from(products.values()).slice(0, safeLimit);
      sendJson(res, 200, { items, limit: safeLimit, total: products.size }, req.requestId);
      return;
    }

    if (req.method === "GET" && pathname.startsWith("/products/")) {
      const id = pathname.slice("/products/".length);
      const item = products.get(id);
      if (!item) {
        sendJson(res, 404, { error: "Producto no encontrado" }, req.requestId);
        return;
      }
      sendJson(res, 200, item, req.requestId);
      return;
    }

    if (req.method === "POST" && pathname === "/products") {
      const claims = await verifyBearerToken(
        authServiceUrl,
        req.headers.authorization || "",
        req.requestId,
      );
      if (!claims) {
        sendJson(res, 401, { error: "Autenticación requerida" }, req.requestId);
        return;
      }
      if (claims.role !== "admin") {
        sendJson(res, 403, { error: "Se requiere rol admin para crear productos" }, req.requestId);
        return;
      }
      const body = await readJsonBody(req);
      if (!body || typeof body !== "object" || Array.isArray(body)) {
        sendJson(res, 400, { error: "Datos de producto inválidos" }, req.requestId);
        return;
      }
      const name = typeof body.name === "string" ? body.name.trim() : "";
      const price = body.price;
      const stock = body.stock === undefined ? 1 : body.stock;
      if (
        !name ||
        typeof price !== "number" ||
        !Number.isFinite(price) ||
        price <= 0 ||
        price > MAX_PRICE ||
        !Number.isInteger(stock) ||
        stock < 0 ||
        stock > MAX_STOCK
      ) {
        sendJson(res, 400, { error: "Datos de producto inválidos" }, req.requestId);
        return;
      }
      const newId = `prod-${randomUUID()}`;
      const record = {
        id: newId,
        name: name.slice(0, 80),
        price: Number(price.toFixed(2)),
        stock,
      };
      products.set(newId, record);
      sendJson(res, 201, record, req.requestId);
      return;
    }

    sendJson(res, 404, { error: "Recurso no encontrado" }, req.requestId);
  });
}

if (require.main === module) {
  const host = process.env.HOST || "0.0.0.0";
  const port = Number.parseInt(process.env.PORT || "8002", 10);
  const server = createServer();
  server.listen(port, host);

  const shutdown = () => {
    server.close(() => process.exit(0));
    setTimeout(() => process.exit(1), 5000).unref();
  };
  process.on("SIGTERM", shutdown);
  process.on("SIGINT", shutdown);
}

module.exports = { createServer, MAX_PAGE_SIZE };
