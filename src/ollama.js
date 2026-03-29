const settings = require("../settings.json");

const config = settings.ollama || {
  baseUrl: "http://localhost:11434",
  model: "mistral:latest",
  temperature: 0.3,
};

async function isAvailable() {
  try {
    const res = await fetch(`${config.baseUrl}/api/tags`);
    if (!res.ok) return false;
    const data = await res.json();
    const modelExists = data.models?.some((m) => m.name === config.model);
    if (!modelExists) {
      console.error(
        `\x1b[33mModel "${config.model}" not found. Available models: ${data.models?.map((m) => m.name).join(", ") || "none"}\x1b[0m`
      );
      console.error(`Run: ollama pull ${config.model}`);
      return false;
    }
    return true;
  } catch (err) {
    if (err.cause?.code === "ECONNREFUSED") {
      console.error("\x1b[31mOllama is not running. Start it with: ollama serve\x1b[0m");
    } else {
      console.error(`\x1b[31mCannot connect to Ollama: ${err.message}\x1b[0m`);
    }
    return false;
  }
}

async function chat(messages, { stream = false, temperature } = {}) {
  const body = {
    model: config.model,
    messages,
    stream,
    options: {
      temperature: temperature ?? config.temperature,
    },
  };

  const res = await fetch(`${config.baseUrl}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Ollama API error (${res.status}): ${text}`);
  }

  if (!stream) {
    const data = await res.json();
    return data.message?.content || "";
  }

  // Streaming: return an async generator that yields content chunks
  return streamResponse(res);
}

async function* streamResponse(res) {
  const decoder = new TextDecoder();
  for await (const chunk of res.body) {
    const text = decoder.decode(chunk, { stream: true });
    const lines = text.split("\n").filter((l) => l.trim());
    for (const line of lines) {
      try {
        const data = JSON.parse(line);
        if (data.message?.content) {
          yield data.message.content;
        }
        if (data.done) return;
      } catch {
        // skip malformed chunks
      }
    }
  }
}

async function streamToStdout(messages, { temperature } = {}) {
  const stream = await chat(messages, { stream: true, temperature });
  let full = "";
  for await (const chunk of stream) {
    process.stdout.write(chunk);
    full += chunk;
  }
  process.stdout.write("\n");
  return full;
}

module.exports = { isAvailable, chat, streamToStdout };
