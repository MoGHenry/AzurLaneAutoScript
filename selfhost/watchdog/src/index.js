// The external watchdog of the self-hosted Alas (CONTEXT.md, "Self-hosted Alas"): a Cloudflare Worker whose Cron
// Trigger runs it every hour, from outside this desktop, so it still speaks when the desktop is off or offline and its
// own health check with it.
//
// Each run reads the tunnel's status from the Cloudflare API. "healthy" and "degraded" have connections, so the tunnel
// is up; "down" and "inactive" have none, so it is down. Henry gets a WeChat through Server酱 only when that differs
// from what he was last told: once when the tunnel goes down, once when it comes back. Nothing told counts as up.
//
// A status it cannot read, the API refusing the token, failing, unreachable or answering no status, sends no WeChat:
// it files one issue on the fork instead, since a watchdog that cannot see is a fault to fix, not an outage. While the
// status stays unreadable no other issue is filed; once it reads again, the issue is closed and commented on. What the
// tunnel was last told stays as it was meanwhile. With the GitHub token failing too, only the Worker's logs show it.
//
// The KV namespace STATE holds what was done: "tunnel", "up" or "down", and "issue", the open issue's number. A
// WeChat or an issue that fails is not recorded and the run throws, so the next run tries again.
//
// Secrets (`npx wrangler@4 secret put <name>`, from selfhost/watchdog/): CF_API_TOKEN, an API token with Account → Cloudflare Tunnel → Read; ACCOUNT_ID;
// TUNNEL_ID; SERVERCHAN_SENDKEY; GITHUB_TOKEN, a fine-grained token with Issues read and write on the fork only.
// GITHUB_REPO is a plain var in wrangler.jsonc.

const MESSAGES = {
  down: [
    "alas-selfhost tunnel 掉线",
    "Cloudflare 查到 tunnel 没有连接：云手机可能重启了，或手机上的 cloudflared 停了。重启过的话告诉 session，按 CONTEXT.md 把新云 Alas 拉起来。",
  ],
  up: ["alas-selfhost tunnel 恢复", "tunnel 又连上 Cloudflare 了。"],
};

// The tunnel's status, "up" or "down"; or throws an Error whose message says why it could not be read. The message
// holds no URL, since the URL holds the account and tunnel ids, and the issue it goes into is public.
async function readTunnel(env) {
  let reply;
  try {
    reply = await fetch(
      `https://api.cloudflare.com/client/v4/accounts/${env.ACCOUNT_ID}/cfd_tunnel/${env.TUNNEL_ID}`,
      { headers: { Authorization: `Bearer ${env.CF_API_TOKEN}` } },
    );
  } catch (e) {
    throw new Error(`连不上 Cloudflare API：${e.name}`);
  }
  const answer = await reply.json().catch(() => null);
  const status = answer && answer.result && answer.result.status;
  if (!reply.ok || !status) {
    const errors = ((answer && answer.errors) || []).map((e) => `${e.code} ${e.message}`).join("；");
    throw new Error(`Cloudflare API 回答 HTTP ${reply.status}${errors ? `：${errors}` : "，没有 status"}`);
  }
  return status === "healthy" || status === "degraded" ? "up" : "down";
}

async function wechat(env, [title, desp]) {
  const reply = await fetch(`https://sctapi.ftqq.com/${env.SERVERCHAN_SENDKEY}.send`, {
    method: "POST",
    body: new URLSearchParams({ title, desp }),
  });
  const answer = await reply.json();
  if (answer.code !== 0) throw new Error(`Server酱 answered: ${JSON.stringify(answer)}`);
}

// Calls GitHub's issues API on the fork: path after /issues, a method and a JSON body. Returns the answer.
async function github(env, path, method, body) {
  const reply = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/issues${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "alas-watchdog",
    },
    body: JSON.stringify(body),
  });
  if (!reply.ok) {
    const error = new Error(`GitHub answered HTTP ${reply.status} to ${method} /issues${path}`);
    error.status = reply.status;
    throw error;
  }
  return reply.json();
}

async function fileIssue(env, why) {
  const issue = await github(env, "", "POST", {
    title: "外部看门狗读不到 tunnel 状态",
    body: [
      `Worker \`alas-watchdog\` 这次读不到 tunnel 的状态：${why}。`,
      "",
      "读不到的这段时间，tunnel 掉线也不会发微信。常见原因是 Worker secret 里的 `CF_API_TOKEN` 过期或被撤销：在 Cloudflare 建一个有 Cloudflare Tunnel Read 权限的新 token，再在仓库的 `selfhost/watchdog/` 下 `npx wrangler@4 secret put CF_API_TOKEN`。",
      "",
      "能读到之后，Worker 会在这里留言并关掉这个 issue。",
    ].join("\n"),
  });
  await env.STATE.put("issue", String(issue.number));
}

// Closes the issue, then comments on it: a comment that fails leaves the issue recorded, and closing it again next run
// does nothing more. An issue deleted by hand, 404 or 410, counts as closed.
async function closeIssue(env, number) {
  try {
    await github(env, `/${number}`, "PATCH", { state: "closed" });
    await github(env, `/${number}/comments`, "POST", { body: "又读到 tunnel 的状态了，Worker 关掉这个 issue。" });
  } catch (e) {
    if (e.status !== 404 && e.status !== 410) throw e;
  }
  await env.STATE.delete("issue");
}

export default {
  async scheduled(event, env, ctx) {
    const issue = await env.STATE.get("issue");
    let now;
    try {
      now = await readTunnel(env);
    } catch (e) {
      console.error(`watchdog: ${e.message}`);
      if (!issue) await fileIssue(env, e.message);
      return;
    }
    // The tunnel comes first, so a GitHub that refuses to close the issue never holds back an outage's WeChat.
    const told = (await env.STATE.get("tunnel")) || "up";
    if (now !== told) {
      await wechat(env, MESSAGES[now]);
      await env.STATE.put("tunnel", now);
    }
    if (issue) await closeIssue(env, issue);
  },
};
