import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { describe, it, before, after } from "node:test";
import { pathToFileURL } from "node:url";

const frontendDir = path.resolve(import.meta.dirname, "..");
const outDir = fs.mkdtempSync(path.join(os.tmpdir(), "vatasara-api-test-"));
const require = createRequire(import.meta.url);
const ts = require(path.join(frontendDir, "node_modules", "typescript"));

let apiRequest;
let ApiError;
let configureApiClient;

before(async () => {
  const compilerOptions = {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  };

  for (const name of ["brand", "config", "api-client"]) {
    const src = fs.readFileSync(
      path.join(frontendDir, "src", "lib", `${name}.ts`),
      "utf8"
    );
    const { outputText } = ts.transpileModule(src, { compilerOptions });
    const rewritten = outputText
      .replace('from "@/lib/brand"', 'from "./brand.js"')
      .replace('from "@/lib/config"', 'from "./config.js"');
    fs.writeFileSync(path.join(outDir, `${name}.js`), rewritten, "utf8");
  }

  const mod = await import(pathToFileURL(path.join(outDir, "api-client.js")).href);
  apiRequest = mod.apiRequest;
  ApiError = mod.ApiError;
  configureApiClient = mod.configureApiClient;
});

after(() => {
  fs.rmSync(outDir, { recursive: true, force: true });
});

describe("apiRequest 401 refresh-and-retry", () => {
  it("retries first 401 once with refreshed token, preserving X-Request-ID and Idempotency-Key", async () => {
    const calls = [];
    let currentToken = "expired-token";
    let refreshCount = 0;
    let unauthorizedCount = 0;

    configureApiClient({
      getToken: () => currentToken,
      onRefreshToken: async () => {
        refreshCount += 1;
        currentToken = "fresh-token";
        return currentToken;
      },
      onUnauthorized: () => {
        unauthorizedCount += 1;
      },
    });

    const origFetch = globalThis.fetch;
    globalThis.fetch = async (url, init) => {
      const headers = new Headers(init.headers);
      calls.push({
        url: String(url),
        auth: headers.get("Authorization"),
        requestId: headers.get("X-Request-ID"),
        idempotencyKey: headers.get("Idempotency-Key"),
      });
      if (calls.length === 1) {
        return new Response(JSON.stringify({ detail: "Token expired" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    };

    try {
      const result = await apiRequest("/farms", {
        method: "POST",
        body: { name: "Test Farm" },
        idempotencyKey: "idem-123",
      });
      assert.deepEqual(result, { ok: true });
      assert.equal(calls.length, 2);
      assert.equal(refreshCount, 1);
      assert.equal(unauthorizedCount, 0);
      assert.equal(calls[0].auth, "Bearer expired-token");
      assert.equal(calls[1].auth, "Bearer fresh-token");
      assert.equal(calls[0].requestId, calls[1].requestId);
      assert.equal(calls[0].idempotencyKey, "idem-123");
      assert.equal(calls[1].idempotencyKey, "idem-123");
    } finally {
      globalThis.fetch = origFetch;
    }
  });

  it("does not loop when retried request still returns 401", async () => {
    let fetchCalls = 0;
    let refreshCount = 0;
    let unauthorizedCount = 0;

    configureApiClient({
      getToken: () => "old-token",
      onRefreshToken: async () => {
        refreshCount += 1;
        return "new-still-rejected-token";
      },
      onUnauthorized: () => {
        unauthorizedCount += 1;
      },
    });

    const origFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      fetchCalls += 1;
      return new Response(JSON.stringify({ detail: "Account inactive" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    };

    try {
      await assert.rejects(
        () => apiRequest("/farms"),
        (err) => err instanceof ApiError && err.status === 401
      );
      assert.equal(fetchCalls, 2);
      assert.equal(refreshCount, 1);
      assert.equal(unauthorizedCount, 1);
    } finally {
      globalThis.fetch = origFetch;
    }
  });

  it("calls onUnauthorized and throws 401 when refresh returns null", async () => {
    let fetchCalls = 0;
    let unauthorizedCount = 0;

    configureApiClient({
      getToken: () => "expired-token",
      onRefreshToken: async () => null,
      onUnauthorized: () => {
        unauthorizedCount += 1;
      },
    });

    const origFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      fetchCalls += 1;
      return new Response(JSON.stringify({ detail: "Expired" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    };

    try {
      await assert.rejects(
        () => apiRequest("/farms"),
        (err) => err instanceof ApiError && err.status === 401
      );
      assert.equal(fetchCalls, 1);
      assert.equal(unauthorizedCount, 1);
    } finally {
      globalThis.fetch = origFetch;
    }
  });

  it("skips refresh and onUnauthorized when skipRefresh is true", async () => {
    let refreshCount = 0;
    let unauthorizedCount = 0;

    configureApiClient({
      getToken: () => "new-unregistered-token",
      onRefreshToken: async () => {
        refreshCount += 1;
        return "should-not-happen";
      },
      onUnauthorized: () => {
        unauthorizedCount += 1;
      },
    });

    const origFetch = globalThis.fetch;
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: "Unregistered" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });

    try {
      await assert.rejects(
        () => apiRequest("/auth/me", { skipRefresh: true }),
        (err) => err instanceof ApiError && err.status === 401
      );
      assert.equal(refreshCount, 0);
      assert.equal(unauthorizedCount, 0);
    } finally {
      globalThis.fetch = origFetch;
    }
  });

  it("coalesces concurrent 401 refreshes into a single retry per request", async () => {
    let refreshCalls = 0;
    let inFlight = null;

    configureApiClient({
      getToken: () => "expired-token",
      onRefreshToken: async () => {
        if (inFlight) return inFlight;
        inFlight = (async () => {
          refreshCalls += 1;
          await new Promise((r) => setTimeout(r, 20));
          return "fresh-shared-token";
        })();
        try {
          return await inFlight;
        } finally {
          inFlight = null;
        }
      },
      onUnauthorized: () => {
        throw new Error("should not call onUnauthorized");
      },
    });

    const origFetch = globalThis.fetch;
    globalThis.fetch = async (_url, init) => {
      const auth = new Headers(init.headers).get("Authorization");
      if (auth === "Bearer expired-token") {
        return new Response(JSON.stringify({ detail: "Expired" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    };

    try {
      const results = await Promise.all([
        apiRequest("/farms"),
        apiRequest("/cooperatives"),
        apiRequest("/welfare-rule-versions"),
      ]);
      assert.equal(results.length, 3);
      assert.equal(refreshCalls, 1);
    } finally {
      globalThis.fetch = origFetch;
    }
  });
});
