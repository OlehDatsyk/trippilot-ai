/* TripPilot AI - tiny fetch wrapper used by every page script. */
const Api = (() => {
  async function request(method, url, body) {
    const opts = { method, headers: {} };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(url, opts);
    } catch (err) {
      throw new Error("Network error - is the server running?");
    }
    let data = null;
    const text = await res.text();
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = null; }
    if (!res.ok) {
      const message = (data && (data.detail || data.error)) || `Request failed (${res.status})`;
      const err = new Error(typeof message === "string" ? message : JSON.stringify(message));
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }
  return {
    get: (url) => request("GET", url),
    post: (url, body) => request("POST", url, body || {}),
    put: (url, body) => request("PUT", url, body || {}),
    patch: (url, body) => request("PATCH", url, body || {}),
    del: (url) => request("DELETE", url),
  };
})();
