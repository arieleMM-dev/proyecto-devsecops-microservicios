"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { createServer, MAX_PAGE_SIZE } = require("../server");

test("catalog-service: /health y listado paginado con límite seguro", async () => {
  const server = createServer();
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  try {
    const health = await fetch(`http://127.0.0.1:${port}/health`);
    assert.equal(health.status, 200);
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
    await new Promise((resolve) => server.close(resolve));
  }
});
