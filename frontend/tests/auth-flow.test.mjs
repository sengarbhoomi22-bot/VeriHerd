import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { describe, it, before, after } from "node:test";
import { pathToFileURL } from "node:url";

const frontendDir = path.resolve(import.meta.dirname, "..");
const outDir = fs.mkdtempSync(path.join(os.tmpdir(), "vatasara-auth-test-"));
const require = createRequire(import.meta.url);
const ts = require(path.join(frontendDir, "node_modules", "typescript"));

const CFG = {
  supabaseUrl: "https://example.supabase.co",
  supabaseAnonKey: "test-anon-key",
};

let auth;

before(async () => {
  const src = fs.readFileSync(
    path.join(frontendDir, "src", "lib", "supabase-auth.ts"),
    "utf8"
  );
  const { outputText } = ts.transpileModule(src, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
    },
  });
  const outPath = path.join(outDir, "supabase-auth.js");
  fs.writeFileSync(outPath, outputText, "utf8");
  auth = await import(pathToFileURL(outPath).href);
});

after(() => {
  fs.rmSync(outDir, { recursive: true, force: true });
});

describe("sanitizeNextPath (redirect loop & open redirect guards)", () => {
  it("allows safe internal relative paths", () => {
    assert.equal(auth.sanitizeNextPath("/dashboard"), "/dashboard");
    assert.equal(auth.sanitizeNextPath("/animals/abc-123?tab=events"), "/animals/abc-123?tab=events");
    assert.equal(auth.sanitizeNextPath("/recovery?tab=reminders"), "/recovery?tab=reminders");
  });

  it("blocks external URLs, protocol-relative URLs, backslashes, and /login loops", () => {
    assert.equal(auth.sanitizeNextPath(null), "/dashboard");
    assert.equal(auth.sanitizeNextPath(""), "/dashboard");
    assert.equal(auth.sanitizeNextPath("https://evil.example/steal"), "/dashboard");
    assert.equal(auth.sanitizeNextPath("//evil.example"), "/dashboard");
    assert.equal(auth.sanitizeNextPath("/\\evil.example"), "/dashboard");
    assert.equal(auth.sanitizeNextPath("/login"), "/dashboard");
    assert.equal(auth.sanitizeNextPath("/login?next=/dashboard"), "/dashboard");
    assert.equal(auth.sanitizeNextPath("/login/callback"), "/dashboard");
  });
});

describe("parseAuthCallbackHash (verification & recovery links)", () => {
  it("parses recovery and signup session hashes", () => {
    const rec = auth.parseAuthCallbackHash(
      "#access_token=rec-jwt&refresh_token=rec-ref&type=recovery"
    );
    assert.deepEqual(rec, {
      kind: "session",
      type: "recovery",
      accessToken: "rec-jwt",
      refreshToken: "rec-ref",
    });

    const sup = auth.parseAuthCallbackHash("#access_token=sup-jwt&type=signup");
    assert.deepEqual(sup, {
      kind: "session",
      type: "signup",
      accessToken: "sup-jwt",
      refreshToken: null,
    });
  });

  it("maps expired and invalid error hashes cleanly", () => {
    const exp = auth.parseAuthCallbackHash(
      "#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired"
    );
    assert.equal(exp.kind, "error");
    assert.match(exp.message, /expired/i);

    const bad = auth.parseAuthCallbackHash("#error=server_error&error_description=Bad+token");
    assert.equal(bad.kind, "error");
    assert.equal(bad.message, "Bad token");

    assert.deepEqual(auth.parseAuthCallbackHash(""), { kind: "none" });
    assert.deepEqual(auth.parseAuthCallbackHash("#foo=bar"), { kind: "none" });
  });
});

describe("supabaseSignInWithPassword", () => {
  it("returns tokens on success", async () => {
    const mockFetch = async () =>
      new Response(
        JSON.stringify({
          access_token: "acc-1",
          refresh_token: "ref-1",
          user: { email: "farmer@example.org" },
        }),
        { status: 200 }
      );

    const res = await auth.supabaseSignInWithPassword(
      CFG,
      "farmer@example.org",
      "secret123",
      mockFetch
    );
    assert.deepEqual(res, {
      accessToken: "acc-1",
      refreshToken: "ref-1",
      email: "farmer@example.org",
    });
  });

  it("maps invalid credentials, unconfirmed email, banned user, and rate limit", async () => {
    const cases = [
      [400, { error_code: "invalid_credentials" }, /incorrect email or password/i],
      [400, { error_code: "email_not_confirmed" }, /not been verified/i],
      [400, { error_code: "user_banned" }, /disabled/i],
      [429, { msg: "Rate limit" }, /too many attempts/i],
    ];
    for (const [status, body, regex] of cases) {
      await assert.rejects(
        () =>
          auth.supabaseSignInWithPassword(
            CFG,
            "a@b.org",
            "pw",
            async () => new Response(JSON.stringify(body), { status })
          ),
        regex
      );
    }
  });

  it("handles non-JSON 502 responses and network failures safely", async () => {
    await assert.rejects(
      () =>
        auth.supabaseSignInWithPassword(
          CFG,
          "a@b.org",
          "pw",
          async () => new Response("<html>Bad Gateway</html>", { status: 502 })
        ),
      /unable to sign in/i
    );

    await assert.rejects(
      () =>
        auth.supabaseSignInWithPassword(CFG, "a@b.org", "pw", async () => {
          throw new TypeError("fetch failed");
        }),
      /unable to reach/i
    );
  });
});

describe("supabaseSignUpWithPassword", () => {
  it("passes redirect_to and handles email confirmation", async () => {
    let seenUrl = "";
    const res = await auth.supabaseSignUpWithPassword(
      CFG,
      "Asha Patil",
      "asha@example.org",
      "strongpass1",
      "http://localhost:3000/login",
      async (url) => {
        seenUrl = String(url);
        return new Response(
          JSON.stringify({ user: { email: "asha@example.org", identities: [{ id: "1" }] } }),
          { status: 200 }
        );
      }
    );
    assert.match(seenUrl, /redirect_to=http%3A%2F%2Flocalhost%3A3000%2Flogin/);
    assert.equal(res.status, "confirmation_required");
    assert.equal(res.possibleDuplicate, false);
  });

  it("detects obfuscated duplicate signup (empty identities) and explicit duplicate error", async () => {
    const obf = await auth.supabaseSignUpWithPassword(
      CFG,
      "Dup",
      "dup@example.org",
      "strongpass1",
      undefined,
      async () =>
        new Response(JSON.stringify({ user: { email: "dup@example.org", identities: [] } }), {
          status: 200,
        })
    );
    assert.equal(obf.status, "confirmation_required");
    assert.equal(obf.possibleDuplicate, true);
    assert.match(obf.message, /already registered/i);

    await assert.rejects(
      () =>
        auth.supabaseSignUpWithPassword(
          CFG,
          "Dup",
          "dup@example.org",
          "strongpass1",
          undefined,
          async () =>
            new Response(JSON.stringify({ error_code: "user_already_exists" }), { status: 422 })
        ),
      /already exists/i
    );

    await assert.rejects(
      () =>
        auth.supabaseSignUpWithPassword(
          CFG,
          "New",
          "new@example.org",
          "strongpass1",
          undefined,
          async () =>
            new Response(JSON.stringify({ error_code: "signup_disabled" }), { status: 403 })
        ),
      /disabled/i
    );
  });

  it("returns authenticated session tokens when auto-confirm is enabled", async () => {
    const res = await auth.supabaseSignUpWithPassword(
      CFG,
      "Asha",
      "asha@example.org",
      "strongpass1",
      undefined,
      async () =>
        new Response(
          JSON.stringify({
            access_token: "new-acc",
            refresh_token: "new-ref",
            user: { email: "asha@example.org" },
          }),
          { status: 200 }
        )
    );
    assert.equal(res.status, "authenticated");
    assert.equal(res.accessToken, "new-acc");
    assert.equal(res.refreshToken, "new-ref");
  });
});

describe("supabaseRefreshToken & supabaseSignOut", () => {
  it("refreshes valid tokens and returns null on invalid/expired/network errors", async () => {
    const ok = await auth.supabaseRefreshToken(CFG, "ref-old", async () =>
      new Response(JSON.stringify({ access_token: "acc-new", refresh_token: "ref-new" }), {
        status: 200,
      })
    );
    assert.deepEqual(ok, { accessToken: "acc-new", refreshToken: "ref-new" });

    assert.equal(
      await auth.supabaseRefreshToken(CFG, "ref-bad", async () =>
        new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 })
      ),
      null
    );

    assert.equal(
      await auth.supabaseRefreshToken(CFG, "ref-net", async () => {
        throw new Error("offline");
      }),
      null
    );
  });

  it("sends Bearer token on logout and swallows network failures", async () => {
    let seenAuth = "";
    await auth.supabaseSignOut(CFG, "acc-live", async (_url, init) => {
      seenAuth = init.headers.Authorization;
      return new Response(null, { status: 204 });
    });
    assert.equal(seenAuth, "Bearer acc-live");

    // Must not throw when network fails
    await auth.supabaseSignOut(CFG, "acc-live", async () => {
      throw new Error("offline");
    });
  });
});

describe("password recovery & update flows", () => {
  it("requests password recovery with redirect_to and handles rate limits", async () => {
    let seenUrl = "";
    await auth.supabaseRequestPasswordRecovery(
      CFG,
      "user@example.org",
      "http://localhost:3000/login",
      async (url) => {
        seenUrl = String(url);
        return new Response("{}", { status: 200 });
      }
    );
    assert.match(seenUrl, /\/auth\/v1\/recover\?redirect_to=/);

    await assert.rejects(
      () =>
        auth.supabaseRequestPasswordRecovery(
          CFG,
          "user@example.org",
          undefined,
          async () => new Response(JSON.stringify({ error_code: "over_request_rate_limit" }), { status: 429 })
        ),
      /too many attempts/i
    );

    await assert.rejects(
      () =>
        auth.supabaseRequestPasswordRecovery(
          { supabaseUrl: "", supabaseAnonKey: "" },
          "user@example.org"
        ),
      /not configured/i
    );
  });

  it("updates password with recovery token and maps expired/weak/same errors", async () => {
    let seenMethod = "";
    let seenAuth = "";
    await auth.supabaseUpdatePassword(CFG, "rec-jwt", "newstrongpw", async (_url, init) => {
      seenMethod = init.method;
      seenAuth = init.headers.Authorization;
      return new Response("{}", { status: 200 });
    });
    assert.equal(seenMethod, "PUT");
    assert.equal(seenAuth, "Bearer rec-jwt");

    await assert.rejects(
      () =>
        auth.supabaseUpdatePassword(
          CFG,
          "expired-jwt",
          "newstrongpw",
          async () => new Response(JSON.stringify({ error_code: "bad_jwt" }), { status: 401 })
        ),
      /expired or is invalid/i
    );

    await assert.rejects(
      () =>
        auth.supabaseUpdatePassword(
          CFG,
          "rec-jwt",
          "samepw",
          async () => new Response(JSON.stringify({ error_code: "same_password" }), { status: 422 })
        ),
      /different from your current password/i
    );
  });
});
