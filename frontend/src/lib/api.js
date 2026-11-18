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
