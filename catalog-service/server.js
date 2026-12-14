// catalog-service: Microservicio de catálogo de productos (Node.js)
"use strict";

const http = require("node:http");
const { URL } = require("node:url");

const MAX_PAGE_SIZE = 50;

function initialProducts() {
  return new Map([
    ["prod-1", { id: "prod-1", name: "Teclado Mecánico", price: 75.0, stock: 20 }],
    ["prod-2", { id: "prod-2", name: "Mouse Ergonómico", price: 35.5, stock: 40 }],
    ["prod-3", { id: "prod-3", name: "Monitor 24 pulgadas", price: 189.99, stock: 12 }],
  ]);
}

function sendJson(res, status, payload) {
  const body = Buffer.from(JSON.stringify(payload), "utf8");
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "X-Content-Type-Options": "nosniff",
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

async function verifyBearerToken(authServiceUrl, authHeader) {
  if (!authServiceUrl || !authHeader || !authHeader.startsWith("Bearer ")) {
    return null;
  }
  const parsed = new URL(authServiceUrl);
  if (!["127.0.0.1", "localhost", "auth-service"].includes(parsed.hostname)) {
    return null;
  }
  try {
    const response = await fetch(`${parsed.origin}/auth/verify`, {
      method: "POST",
      headers: { Authorization: authHeader },
      signal: AbortSignal.timeout(3000),
    });
    if (!response.ok) {
      return null;
    }
    return await response.json();
  } catch {
    return null;
  }
}

function createServer({ authServiceUrl = process.env.AUTH_SERVICE_URL || "" } = {}) {
  const products = initialProducts();

  return http.createServer(async (req, res) => {
    const url = new URL(req.url || "/", "http://localhost");
    const pathname = url.pathname;

    if (req.method === "GET" && pathname === "/health") {
      sendJson(res, 200, { service: "catalog-service", status: "ok" });
      return;
    }

    if (req.method === "GET" && pathname === "/products") {
      const requestedLimit = Number.parseInt(url.searchParams.get("limit") || "20", 10);
      const safeLimit = Number.isFinite(requestedLimit)
        ? Math.max(1, Math.min(requestedLimit, MAX_PAGE_SIZE))
        : 20;
      const items = Array.from(products.values()).slice(0, safeLimit);
      sendJson(res, 200, { items, limit: safeLimit, total: products.size });
      return;
    }

    if (req.method === "GET" && pathname.startsWith("/products/")) {
      const id = pathname.slice("/products/".length);
      const item = products.get(id);
      if (!item) {
        sendJson(res, 404, { error: "Producto no encontrado" });
        return;
      }
      sendJson(res, 200, item);
      return;
    }

    if (req.method === "POST" && pathname === "/products") {
      const claims = await verifyBearerToken(authServiceUrl, req.headers.authorization || "");
      if (!claims || !claims.valid) {
        sendJson(res, 401, { error: "Autenticación requerida" });
        return;
      }
      if (claims.role !== "admin") {
        sendJson(res, 403, { error: "Se requiere rol admin para crear productos" });
        return;
      }
      const body = await readJsonBody(req);
      if (!body || typeof body.name !== "string" || typeof body.price !== "number" || body.price <= 0) {
        sendJson(res, 400, { error: "Datos de producto inválidos" });
        return;
      }
      const newId = `prod-${products.size + 1}`;
      const record = {
        id: newId,
        name: body.name.trim().slice(0, 80),
        price: Number(body.price.toFixed(2)),
        stock: Number.isInteger(body.stock) && body.stock >= 0 ? body.stock : 1,
      };
      products.set(newId, record);
      sendJson(res, 201, record);
      return;
    }

    sendJson(res, 404, { error: "Recurso no encontrado" });
  });
}

if (require.main === module) {
  const host = process.env.HOST || "0.0.0.0";
  const port = Number.parseInt(process.env.PORT || "8002", 10);
  createServer().listen(port, host);
}

module.exports = { createServer, MAX_PAGE_SIZE };
