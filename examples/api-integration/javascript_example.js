/**
 * DeepSeek API integration examples in JavaScript (Node.js).
 *
 * Run:
 *   node examples/api-integration/javascript_example.js
 *
 * Requires: DEEPSEEK_API_KEY environment variable.
 */

const API_BASE = process.env.DEEPSEEK_API_BASE || "https://api.deepseek.com";
const API_KEY = process.env.DEEPSEEK_API_KEY;

if (!API_KEY) {
  console.error("Error: DEEPSEEK_API_KEY environment variable is not set.");
  process.exit(1);
}

// ─── Basic Completion ───────────────────────────────────────────────────────

async function basicCompletion() {
  console.log("═══ Basic Completion ═══");
  const response = await fetch(`${API_BASE}/chat/completions`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${API_KEY}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      model: "deepseek-chat",
      messages: [
        { role: "system", content: "You are a helpful coding assistant." },
        {
          role: "user",
          content: "Write a JavaScript function that reverses a string.",
        },
      ],
      temperature: 0.7,
      max_tokens: 1024,
    }),
  });

  const data = await response.json();
  if (!response.ok) {
    throw new Error(`API error ${response.status}: ${JSON.stringify(data)}`);
  }
  console.log(data.choices[0].message.content);
  console.log(`\nTokens used: ${data.usage.total_tokens}\n`);
}

// ─── Streaming ──────────────────────────────────────────────────────────────

async function streamingCompletion() {
  console.log("═══ Streaming ═══");
  const response = await fetch(`${API_BASE}/chat/completions`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${API_KEY}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      model: "deepseek-chat",
      messages: [
        {
          role: "user",
          content: "Write a TypeScript interface for a User model.",
        },
      ],
      stream: true,
      max_tokens: 1024,
    }),
  });

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";

    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const payload = line.slice(6).trim();
      if (payload === "[DONE]") break;
      const chunk = JSON.parse(payload);
      const content = chunk.choices?.[0]?.delta?.content;
      if (content) process.stdout.write(content);
    }
  }
  console.log("\n");
}

// ─── Error Handling ─────────────────────────────────────────────────────────

async function errorHandlingExample() {
  console.log("═══ Error Handling ═══");
  try {
    const response = await fetch(`${API_BASE}/chat/completions`, {
      method: "POST",
      headers: {
        Authorization: "Bearer invalid-key",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model: "deepseek-chat",
        messages: [{ role: "user", content: "test" }],
      }),
    });

    if (response.status === 401) {
      console.log("Authentication error (expected with invalid key)");
    } else if (response.status === 429) {
      const retryAfter = response.headers.get("Retry-After");
      console.log(`Rate limited. Retry after: ${retryAfter}s`);
    } else if (!response.ok) {
      const data = await response.json();
      console.log(`API error ${response.status}: ${JSON.stringify(data)}`);
    }
  } catch (err) {
    console.log(`Network error: ${err.message}`);
  }
  console.log();
}

// ─── Main ───────────────────────────────────────────────────────────────────

async function main() {
  console.log("\nDeepSeek API — JavaScript Examples\n");
  await basicCompletion();
  await streamingCompletion();
  await errorHandlingExample();
}

main().catch(console.error);
