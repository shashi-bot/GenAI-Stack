import { getAccessToken, raw, setAccessToken } from "../../lib/api";

const baseURL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export async function streamChatMessage(sessionId, message, onDelta, onDone) {
  const request = () => fetch(`${baseURL}/api/chat/sessions/${sessionId}/messages/stream`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${getAccessToken()}` },
    body: JSON.stringify({ message }),
  });
  let response = await request();
  if (response.status === 401) {
    const refreshed = await raw.post("/api/auth/refresh");
    setAccessToken(refreshed.data.access_token);
    response = await request();
  }
  if (!response.ok || !response.body) throw new Error("Could not start the answer stream.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalMessage = null;
  let pendingText = "";
  let streamEnded = false;
  const reveal = (async () => {
    while (!streamEnded || pendingText.length) {
      if (pendingText.length) {
        // Gemini can deliver several chunks before the browser's next paint.
        const count = Math.max(16, Math.ceil(pendingText.length / 60));
        const visible = pendingText.slice(0, count);
        pendingText = pendingText.slice(count);
        onDelta(visible);
      }
      await new Promise((resolve) => window.setTimeout(resolve, 30));
    }
  })();
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        if (!line) continue;
        const event = JSON.parse(line);
        if (event.type === "delta") pendingText += event.text;
        if (event.type === "done") finalMessage = event.message;
        if (event.type === "error") throw new Error(event.message);
      }
      if (done) break;
    }
    if (!finalMessage) throw new Error("The answer stream ended early.");
    streamEnded = true;
    await reveal;
    onDone(finalMessage);
  } catch (error) {
    pendingText = "";
    streamEnded = true;
    await reveal;
    throw error;
  } finally {
    reader.releaseLock();
  }
}
