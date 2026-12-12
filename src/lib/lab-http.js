export async function readJson(request, max = 4096) {
  const reader = request.body?.getReader();
  if (!reader) throw new Error("Empty body");
  const decoder = new TextDecoder();
  let size = 0;
  let json = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return JSON.parse(json + decoder.decode());
      size += value.byteLength;
      if (size > max) {
        await reader.cancel();
        throw new Error("Request too large");
      }
      json += decoder.decode(value, { stream: true });
    }
  } finally { reader.releaseLock(); }
}
