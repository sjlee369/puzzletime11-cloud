const encoder = new TextEncoder();
const discordApi = "https://discord.com/api/v10";
const approvalPattern = /^(approve|check):(\d{4}-\d{2}-\d{2}):(\d{1,20}):([a-f0-9]{24})$/;

function fromHex(hex) {
  if (!hex || !/^(?:[a-fA-F0-9]{2})+$/.test(hex)) throw new Error("Invalid hex");
  return Uint8Array.from(hex.match(/../g), (byte) => Number.parseInt(byte, 16));
}

async function isSigned(request, body, publicKey) {
  const stamp = request.headers.get("X-Signature-Timestamp");
  const signature = request.headers.get("X-Signature-Ed25519");
  if (!stamp || !/^\d{10}$/.test(stamp) || Math.abs(Date.now() / 1000 - Number(stamp)) > 300) return false;
  try {
    const key = await crypto.subtle.importKey("raw", fromHex(publicKey), "Ed25519", false, ["verify"]);
    return await crypto.subtle.verify("Ed25519", key, fromHex(signature), encoder.encode(stamp + body));
  } catch {
    return false;
  }
}

function reply(content) {
  return Response.json({ type: 4, data: { content, flags: 64, allowed_mentions: { parse: [] } } });
}

function approvalOpen(day, check) {
  const now = Date.now();
  const deadline = Date.parse(`${day}T19:57:00+09:00`);
  return new Date(now + 9 * 60 * 60 * 1000).toISOString().slice(0, 10) === day && (check || now < deadline);
}

async function dispatchToGitHub(env, eventType, payload) {
  const response = await fetch(`https://api.github.com/repos/${env.GITHUB_REPOSITORY}/dispatches`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "Content-Type": "application/json",
      "User-Agent": "puzzlejam-discord-approval",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ event_type: eventType, client_payload: payload }),
  });
  if (!response.ok) throw new Error(`GitHub dispatch ${eventType} failed with HTTP ${response.status}`);
}

async function dispatch(env, event, payload, check) {
  let message = check ? "GitHub에 테스트 요청을 보냈어요. 연결 결과는 이 채널에 표시됩니다."
    : "GitHub에 승인 요청을 전달했어요. YouTube 예약이 확인되면 이 채널에 알려드릴게요.";
  try {
    const secret = await crypto.subtle.importKey("raw", encoder.encode(env.APPROVAL_SIGNING_KEY),
      { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    const { day, run, fingerprint, actor, interaction } = payload;
    const fields = [day, run, fingerprint, actor, interaction];
    if (check) fields.unshift("check");
    const bytes = encoder.encode(fields.join("|"));
    const proof = Array.from(new Uint8Array(await crypto.subtle.sign("HMAC", secret, bytes)),
      (byte) => byte.toString(16).padStart(2, "0")).join("");
    await dispatchToGitHub(env, check ? "puzzlejam-approval-check" : "puzzlejam-approved", { ...payload, proof });
  } catch (error) {
    console.error(error.name, "Discord approval dispatch failed");
    message = check ? "GitHub에 테스트 요청을 보내지 못했어요. 연결 설정을 확인해 주세요."
      : "GitHub로 승인을 전달하지 못했어요. 연결 상태를 확인한 뒤 마감 전 다시 눌러 주세요.";
  }
  const response = await fetch(`${discordApi}/webhooks/${env.DISCORD_APPLICATION_ID}/${event.token}/messages/@original`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content: message, allowed_mentions: { parse: [] } }),
  });
  if (!response.ok) console.error("Discord response update failed", response.status);
}

export default {
  async scheduled(_controller, env) {
    await dispatchToGitHub(env, "puzzlejam-instagram-release");
  },

  async fetch(request, env, context) {
    if (new URL(request.url).pathname !== "/interactions") return new Response(null, { status: 404 });
    if (request.method !== "POST") return new Response(null, { status: 405 });
    const body = await request.text();
    if (!(await isSigned(request, body, env.DISCORD_PUBLIC_KEY))) return new Response(null, { status: 401 });
    let event;
    try { event = JSON.parse(body); } catch { return new Response(null, { status: 400 }); }
    if (event.type === 1) return Response.json({ type: 1 });
    if (event.type !== 3) return new Response(null, { status: 400 });

    const actor = event.member?.user?.id ?? event.user?.id;
    if (actor !== env.DISCORD_APPROVER_ID || event.channel_id !== env.DISCORD_CHANNEL_ID ||
        event.application_id !== env.DISCORD_APPLICATION_ID || event.message?.author?.id !== env.DISCORD_APPLICATION_ID) {
      return reply("등록된 승인자만 이 채널에서 승인할 수 있어요.");
    }
    const approval = approvalPattern.exec(event.data?.custom_id ?? "");
    if (!approval) return reply("이 버튼은 사용할 수 없어요.");
    const [, action, day, run, fingerprint] = approval;
    const check = action === "check";
    if (!approvalOpen(day, check)) return reply("이 버튼의 사용 시간이 끝났어요.");
    context.waitUntil(dispatch(env, event, { day, run, fingerprint, actor, interaction: event.id }, check));
    return Response.json({ type: 5, data: { flags: 64 } });
  },
};
