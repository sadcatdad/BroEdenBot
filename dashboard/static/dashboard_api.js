// Same-origin dashboard JSON requests. Mutations are never retried automatically.
async function dashboardJSON(url, options = {}, timeoutMs = 20000) {
  const timeout = AbortSignal.timeout(timeoutMs);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  const response = await fetch(url, {credentials: "same-origin", cache: "no-store", ...options, signal});
  if (response.redirected) throw new Error("Your session has changed. Refresh the page and sign in again.");
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    if (Array.isArray(detail)) {
      throw new Error(detail.map(item => [item.path, item.message || item.msg].filter(Boolean).join(" — ")).join("\n"));
    }
    throw new Error(typeof detail === "string" ? detail : `The request failed (HTTP ${response.status}).`);
  }
  if (data === null || typeof data !== "object") throw new Error("The dashboard returned an unreadable response. Refresh and try again.");
  return data;
}
