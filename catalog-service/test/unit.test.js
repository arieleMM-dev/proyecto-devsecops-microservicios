"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const http = require("node:http");
const { createServer, MAX_PAGE_SIZE } = require("../server");

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return server.address().port;
}

async function close(server) {
  await new Promise((resolve) => server.close(resolve));
}

function createAuthStub() {
  return http.createServer((req, res) => {
    const token = req.headers.authorization || "";
    const claims = {
      "Bearer admin-token": { valid: true, sub: "usr-admin", role: "admin" },
      "Bearer customer-token": { valid: true, sub: "usr-alice", role: "customer" },
    }[token];
    const body = JSON.stringify(claims || { valid: false });
    res.writeHead(claims ? 200 : 401, {
      "Content-Type": "application/json",
      "Content-Length": Buffer.byteLength(body),
    });
    res.end(body);
  });
}

test("catalog-service: health, paginación y request-id", async () => {
  const server = createServer();
  const port = await listen(server);
  try {
    const health = await fetch(`http://127.0.0.1:${port}/health`, {
      headers: { "X-Request-ID": "catalog-health-001" },
    });
    assert.equal(health.status, 200);
    assert.equal(health.headers.get("x-request-id"), "catalog-health-001");
    assert.equal(health.headers.get("cache-control"), "no-store");
    const healthJson = await health.json();
    assert.equal(healthJson.service, "catalog-service");

    const capped = await fetch(`http://127.0.0.1:${port}/products?limit=9999`);
    assert.equal(capped.status, 200);
    const cappedJson = await capped.json();
    assert.equal(cappedJson.limit, MAX_PAGE_SIZE);
    assert.ok(Array.isArray(cappedJson.items) && cappedJson.items.length >= 3);

    const missing = await fetch(`http://127.0.0.1:${port}/products/no-existe`);
    assert.equal(missing.status, 404);
  } finally {
    await close(server);
  }
});

test("catalog-service: autenticación, autorización y validación estricta de productos", async () => {
  const authServer = createAuthStub();
  const authPort = await listen(authServer);
  const server = createServer({ authServiceUrl: `http://127.0.0.1:${authPort}` });
  const port = await listen(server);
  const url = `http://127.0.0.1:${port}/products`;
  try {
    const unauthenticated = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "Producto", price: 10 }),
    });
    assert.equal(unauthenticated.status, 401);

    const forbidden = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer customer-token" },
      body: JSON.stringify({ name: "Producto", price: 10 }),
    });
    assert.equal(forbidden.status, 403);

    for (const invalidBody of [
      JSON.stringify({ name: "   ", price: 10 }),
      JSON.stringify({ name: "Producto", price: 0 }),
      JSON.stringify({ name: "Producto", price: 10, stock: -1 }),
      '{"name":"Producto","price":1e400}',
    ]) {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer admin-token" },
        body: invalidBody,
      });
      assert.equal(response.status, 400);
    }

    const created = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer admin-token",
        "X-Request-ID": "catalog-create-001",
      },
      body: JSON.stringify({ name: "  Teclado Inalámbrico  ", price: 49.999 }),
    });
    assert.equal(created.status, 201);
    assert.equal(created.headers.get("x-request-id"), "catalog-create-001");
    const product = await created.json();
    assert.match(product.id, /^prod-[0-9a-f-]{36}$/);
    assert.equal(product.name, "Teclado Inalámbrico");
    assert.equal(product.price, 50.0);
    assert.equal(product.stock, 1);
  } finally {
    await close(server);
    await close(authServer);
  }
});

test("catalog-service: una URL de auth inválida no interrumpe el proceso", async () => {
  const server = createServer({ authServiceUrl: "http://[url-invalida" });
  const port = await listen(server);
  try {
    const response = await fetch(`http://127.0.0.1:${port}/products`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer token" },
      body: JSON.stringify({ name: "Producto", price: 10 }),
    });
    assert.equal(response.status, 401);
  } finally {
    await close(server);
  }
});