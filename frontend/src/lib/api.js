let csrf = "";
export const setCsrf = (value) => {
  csrf = value;
};
export async function api(path, body) {
  const form = body instanceof FormData;
  const r = await fetch("/api/" + path, {
    method: body === undefined ? "GET" : "POST",
    credentials: "same-origin",
    headers:
      body === undefined
        ? {}
        : {
            "X-CSRFToken": csrf,
            ...(form ? {} : { "Content-Type": "application/json" }),
          },
    body: body === undefined ? undefined : form ? body : JSON.stringify(body),
  });
  let data;
  try {
    data = await r.json();
  } catch {
    throw Error("服务暂时无法响应，请检查本地服务状态。");
  }
  if (!r.ok) {
    const detail = data.detail;
    throw Error(
      Array.isArray(detail)
        ? detail.map((e) => e.msg || String(e)).join("；")
        : typeof detail === "string"
          ? detail
          : JSON.stringify(data),
    );
  }
  return data;
}

export async function patchApi(path, body, method = "PATCH") {
  const response = await fetch("/api/" + path, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok)
    throw Error(
      typeof result.detail === "string" ? result.detail : "更新未完成",
    );
  return result;
}

export async function readTurnStream(id, signal, onEvent) {
  const response = await fetch("/api/turns/" + id + "/events", {
    credentials: "same-origin",
    signal,
  });
  if (!response.ok || !response.body)
    throw Error("回答连接未建立，请重新打开此对话");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const lines = block.split("\n");
        const kind = lines
          .find((line) => line.startsWith("event:"))
          ?.slice(6)
          .trim();
        const data = lines
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5).trim())
          .join("\n");
        if (kind && data) onEvent(kind, JSON.parse(data));
      }
    }
  } finally {
    reader.releaseLock();
  }
}
