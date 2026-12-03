// Tests the watchdog Worker through its scheduled() handler, the one its Cron Trigger calls. A fake fetch stands in for
// the Cloudflare API, Server酱 and GitHub's issues API, a Map for the KV namespace.
//
//   node --test selfhost/watchdog/watchdog.test.js

import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "./src/index.js";

const TUNNEL_URL = "https://api.cloudflare.com/client/v4/accounts/acct/cfd_tunnel/tun";
const ISSUES_URL = "https://api.github.com/repos/owner/fork/issues";

// The world one run sees: the tunnel's status, or an API answer that is not one, what Server酱 answers (null: it
// cannot be reached), and the HTTP status GitHub answers. GitHub's next issue is number 42.
function world({ status, api, serverchan = { code: 0 }, github = 201 }) {
  const sent = [];
  const calls = [];
  const issues = [];
  const fetch = async (url, init = {}) => {
    calls.push({ url: String(url), init });
    if (String(url).startsWith(ISSUES_URL)) {
      const call = { url: String(url), method: init.method, body: JSON.parse(init.body), headers: init.headers };
      issues.push(call);
      if (github >= 300) return Response.json({ message: "nope" }, { status: github });
      return Response.json({ number: 42 }, { status: call.method === "POST" ? 201 : 200 });
    }
    if (String(url) === TUNNEL_URL) {
      if (api) return api();
      return Response.json({ success: true, result: { id: "tun", name: "alas-selfhost", status } });
    }
    if (String(url) === "https://sctapi.ftqq.com/SCTkey.send") {
      if (serverchan === null) throw new TypeError("network down");
      const form = new URLSearchParams(init.body);
      sent.push({ title: form.get("title"), desp: form.get("desp") });
      return Response.json(serverchan);
    }
    throw new Error(`unexpected fetch: ${url}`);
  };
  return { fetch, sent, calls, issues };
}

function kv(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    map,
    get: async (key) => (map.has(key) ? map.get(key) : null),
    put: async (key, value) => void map.set(key, value),
    delete: async (key) => void map.delete(key),
  };
}

const secrets = {
  CF_API_TOKEN: "cftoken",
  ACCOUNT_ID: "acct",
  TUNNEL_ID: "tun",
  SERVERCHAN_SENDKEY: "SCTkey",
  GITHUB_TOKEN: "ghtoken",
  GITHUB_REPO: "owner/fork",
};

async function run(w, store) {
  const saved = globalThis.fetch;
  globalThis.fetch = w.fetch;
  try {
    await worker.scheduled({ cron: "0 * * * *" }, { ...secrets, STATE: store }, { waitUntil() {} });
  } finally {
    globalThis.fetch = saved;
  }
}

test("a tunnel that goes down sends one WeChat", async () => {
  const w = world({ status: "down" });
  await run(w, kv());
  assert.equal(w.sent.length, 1);
  assert.match(w.sent[0].title, /tunnel 掉线/);
});

test("a tunnel still down an hour later sends nothing more", async () => {
  const store = kv();
  await run(world({ status: "down" }), store);
  const w = world({ status: "down" });
  await run(w, store);
  assert.equal(w.sent.length, 0);
});

test("a tunnel back up after going down sends one recovery WeChat", async () => {
  const store = kv();
  await run(world({ status: "down" }), store);
  const w = world({ status: "healthy" });
  await run(w, store);
  assert.equal(w.sent.length, 1);
  assert.match(w.sent[0].title, /tunnel 恢复/);
  const later = world({ status: "healthy" });
  await run(later, store);
  assert.equal(later.sent.length, 0);
});

for (const status of ["healthy", "degraded"]) {
  test(`a ${status} tunnel, still connected, sends nothing`, async () => {
    const w = world({ status });
    await run(w, kv());
    assert.equal(w.sent.length, 0);
  });
}

test("an inactive tunnel, no connection at all, counts as down", async () => {
  const w = world({ status: "inactive" });
  await run(w, kv());
  assert.equal(w.sent.length, 1);
  assert.match(w.sent[0].title, /tunnel 掉线/);
});

for (const [why, serverchan] of [
  ["answers an error code", { code: 40001, message: "bad key" }],
  ["cannot be reached", null],
]) {
  test(`a WeChat that fails because Server酱 ${why} is sent again next hour`, async () => {
    const store = kv();
    await run(world({ status: "down", serverchan }), store).catch(() => {});
    const w = world({ status: "down" });
    await run(w, store);
    assert.equal(w.sent.length, 1);
    assert.match(w.sent[0].title, /tunnel 掉线/);
  });
}

// Answers the tunnel API can give that hold no status, or no answer at all.
const TOKEN_REFUSED = () =>
  Response.json({ success: false, errors: [{ code: 10000, message: "Authentication error" }] }, { status: 403 });
const CLOUDFLARE_FAILS = () => new Response("bad gateway", { status: 502 });
const UNREADABLE = [
  ["the token is refused", TOKEN_REFUSED],
  ["Cloudflare fails", CLOUDFLARE_FAILS],
  ["the API cannot be reached", () => { throw new TypeError("network down"); }],
  ["the answer has no status", () => Response.json({ success: true, result: {} })],
];

for (const [why, api] of UNREADABLE) {
  test(`a status unreadable because ${why} files one GitHub issue and sends no WeChat`, async () => {
    const w = world({ api });
    await run(w, kv());
    assert.equal(w.sent.length, 0);
    assert.equal(w.issues.length, 1);
    assert.equal(w.issues[0].method, "POST");
    assert.equal(w.issues[0].url, ISSUES_URL);
    assert.match(w.issues[0].body.title, /看门狗/);
    assert.equal(w.issues[0].headers.Authorization, "Bearer ghtoken");
    assert.doesNotMatch(JSON.stringify(w.issues[0].body), /cftoken|ghtoken|SCTkey/);
  });
}

test("a status still unreadable an hour later files no second issue", async () => {
  const store = kv();
  await run(world({ api: TOKEN_REFUSED }), store);
  const w = world({ api: TOKEN_REFUSED });
  await run(w, store);
  assert.equal(w.issues.length, 0);
  assert.equal(w.sent.length, 0);
});

test("a status readable again closes the issue and comments on it", async () => {
  const store = kv();
  await run(world({ api: TOKEN_REFUSED }), store);
  const w = world({ status: "healthy" });
  await run(w, store);
  assert.deepEqual(
    w.issues.map((c) => [c.method, c.url]),
    [
      ["PATCH", `${ISSUES_URL}/42`],
      ["POST", `${ISSUES_URL}/42/comments`],
    ],
  );
  assert.equal(w.issues[0].body.state, "closed");
  const later = world({ status: "healthy" });
  await run(later, store);
  assert.equal(later.issues.length, 0);
});

test("an issue GitHub refuses is filed again next hour", async () => {
  const store = kv();
  await run(world({ api: TOKEN_REFUSED, github: 401 }), store).catch(() => {});
  const w = world({ api: TOKEN_REFUSED });
  await run(w, store);
  assert.equal(w.issues.length, 1);
  assert.equal(w.issues[0].method, "POST");
});

test("a tunnel down before the status went unreadable sends its recovery once readable and up", async () => {
  const store = kv();
  await run(world({ status: "down" }), store);
  await run(world({ api: CLOUDFLARE_FAILS }), store);
  const w = world({ status: "healthy" });
  await run(w, store);
  assert.equal(w.sent.length, 1);
  assert.match(w.sent[0].title, /tunnel 恢复/);
});

for (const github of [401, 404]) {
  test(`a tunnel down once readable again sends its WeChat though GitHub answers ${github} to closing the issue`, async () => {
    const store = kv();
    await run(world({ api: TOKEN_REFUSED }), store);
    const w = world({ status: "down", github });
    await run(w, store).catch(() => {});
    assert.equal(w.sent.length, 1);
    assert.match(w.sent[0].title, /tunnel 掉线/);
  });
}

test("an issue deleted by hand counts as closed", async () => {
  const store = kv();
  await run(world({ api: TOKEN_REFUSED }), store);
  await run(world({ status: "healthy", github: 404 }), store);
  const w = world({ status: "healthy" });
  await run(w, store);
  assert.equal(w.issues.length, 0);
});
