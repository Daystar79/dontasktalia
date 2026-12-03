import advice from '../../content/advice.json' with { type: 'json' };

const topics = new Set([...advice.map(item => item.topic.trim()), 'Something else']);
const maxBodyBytes = 16 * 1024;

function reply(status, heading, detail) {
  return new Response(`<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex">
  <title>${heading} — Ask Talia</title>
  <link rel="stylesheet" href="/style.css">
</head>
<body><main class="film page-content"><section class="frame">
  <h1>${heading}</h1><p>${detail}</p><p><a href="/ask/">Back to Ask Talia</a></p>
</section></main></body></html>`, {
    status,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store',
      'Content-Security-Policy': "default-src 'none'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'no-referrer',
    },
  });
}

async function readForm(request) {
  const reader = request.body.getReader();
  const decoder = new TextDecoder();
  let bytes = 0;
  let body = '';
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return new URLSearchParams(body + decoder.decode());
      bytes += value.byteLength;
      if (bytes > maxBodyBytes) {
        await reader.cancel();
        return null;
      }
      body += decoder.decode(value, { stream: true });
    }
  } finally {
    reader.releaseLock();
  }
}

async function dailyIpHash(ip, day, secret) {
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey(
    'raw', encoder.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'],
  );
  const signature = await crypto.subtle.sign('HMAC', key, encoder.encode(`${day}:${ip}`));
  return Array.from(new Uint8Array(signature), byte => byte.toString(16).padStart(2, '0')).join('');
}

function unavailable() {
  return reply(503, 'The mailbox is closed for now.', 'Your question was not saved. Try again later.');
}

function received() {
  return reply(200, 'Your question is in the notebook.', 'It stays private unless an answer is approved for publication.');
}

export async function onRequest({ request, env }) {
  if (request.method !== 'POST') {
    const response = reply(405, 'The mailbox takes questions.', 'Use the form on the Ask Talia page.');
    response.headers.set('Allow', 'POST');
    return response;
  }
  const url = new URL(request.url);
  const origin = request.headers.get('Origin');
  if (origin !== null && origin !== url.origin) {
    return reply(403, 'Use the porch mailbox.', 'Open the form on this site and try again.');
  }
  if (!request.body || request.headers.get('Content-Type')?.split(';')[0] !== 'application/x-www-form-urlencoded') {
    return reply(415, 'Use the porch mailbox.', 'Open the form on this site and try again.');
  }
  const ip = request.headers.get('CF-Connecting-IP');
  if (!env.ASK_DB || !env.TURNSTILE_SECRET_KEY || !(env.ASK_IP_HASH_KEY?.length >= 32) || !ip) {
    return unavailable();
  }

  try {
    const form = await readForm(request);
    if (!form) return reply(413, 'That’s too long for the mailbox.', 'Keep your question to 500 characters.');
    if (form.get('website')) return received();

    const question = form.get('question')?.trim();
    const topic = form.get('topic');
    const name = form.get('name')?.trim() || null;
    const token = form.get('cf-turnstile-response');
    if (!question || question.length > 500 || !topics.has(topic) || name?.length > 60) {
      return reply(400, 'Check your question.', 'Choose a topic, use 500 characters or fewer for the question, and keep any name to 60 characters.');
    }
    if (!token || token.length > 2048) {
      return reply(400, 'Try the verification again.', 'Complete the check on the Ask Talia page before sending.');
    }
    const verification = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {
      method: 'POST',
      body: new URLSearchParams({ secret: env.TURNSTILE_SECRET_KEY, response: token }),
      signal: AbortSignal.timeout(5000),
    });
    if (!verification.ok) return unavailable();
    const check = await verification.json();
    if (!check.success || check.hostname !== url.hostname || check.action !== 'ask_talia') {
      return reply(400, 'Try the verification again.', 'Open the form again and complete a fresh check before sending.');
    }

    const now = new Date().toISOString();
    const hash = await dailyIpHash(ip, now.slice(0, 10), env.ASK_IP_HASH_KEY);
    // One atomic write enforces the limit even when requests arrive together.
    const result = await env.ASK_DB.prepare(`
      INSERT INTO questions (created_at, name, topic, question, ip_hash)
      SELECT ?, ?, ?, ?, ?
      WHERE (SELECT COUNT(*) FROM questions WHERE ip_hash = ?) < 3
    `).bind(now, name, topic, question, hash, hash).run();
    if (!result.success || ![0, 1].includes(result.meta?.changes)) return unavailable();
    if (result.meta.changes === 0) {
      return reply(429, 'The porch is full for today.', 'You can ask another question tomorrow, after midnight UTC.');
    }
    return received();
  } catch {
    return unavailable();
  }
}
