/* TripPilot AI - AI Providers page logic */
(function () {
  const statusEl = document.getElementById("provider-status");
  const chainEl = document.getElementById("fallback-chain");
  const routingEl = document.getElementById("task-routing");
  const dataProvidersEl = document.getElementById("data-providers");
  const usageEl = document.getElementById("usage-list");
  const executionsEl = document.getElementById("executions-list");

  function providerCardHtml(name, info) {
    return `
      <div class="provider-card ${info.configured ? "configured" : "not-configured"}">
        <div class="provider-card-top">
          <b>${escapeHtml(name)}</b>
          <span class="tag ${info.configured ? "tag-ready" : "tag-needs_info"}">${info.configured ? "Configured" : "Not configured"}</span>
        </div>
        ${info.model ? `<div class="muted">${escapeHtml(info.model)}</div>` : ""}
      </div>`;
  }

  async function loadProviders() {
    try {
      const data = await Api.get("/api/providers");
      statusEl.innerHTML = Object.entries(data.providers)
        .map(([name, info]) => providerCardHtml(name, info))
        .join("");

      chainEl.innerHTML = `
        <div class="kv-list">
          <div class="kv-row"><b>Primary</b><span>${escapeHtml(data.primary)}</span></div>
          <div class="kv-row"><b>Fallback</b><span>${escapeHtml(data.fallback)}</span></div>
          <div class="kv-row"><b>Secondary Fallback</b><span>${escapeHtml(data.secondary_fallback)}</span></div>
          <div class="kv-row"><b>Currently Configured</b><span>${data.configured.length ? data.configured.map(escapeHtml).join(" -> ") : "None - set API keys in your .env file"}</span></div>
          <div class="kv-row"><b>User Preferred</b><span>${data.preferred ? escapeHtml(data.preferred) : "Auto (routing config)"}</span></div>
        </div>`;

      routingEl.innerHTML = `
        <div class="kv-list">
          ${Object.entries(data.task_routing).map(([task, provider]) => `
            <div class="kv-row"><b>${escapeHtml(task.replace("_", " "))}</b><span>${escapeHtml(provider || "default chain")}</span></div>
          `).join("")}
        </div>`;

      dataProvidersEl.innerHTML = `
        <div class="provider-card ${data.data_providers.search.configured ? "configured" : "not-configured"}">
          <div class="provider-card-top"><b>Search</b><span class="tag ${data.data_providers.search.configured ? "tag-ready" : "tag-needs_info"}">${data.data_providers.search.configured ? "Configured" : "Demo mode"}</span></div>
          <div class="muted">${escapeHtml(data.data_providers.search.provider)}</div>
        </div>
        <div class="provider-card ${data.data_providers.weather.configured ? "configured" : "not-configured"}">
          <div class="provider-card-top"><b>Weather</b><span class="tag ${data.data_providers.weather.configured ? "tag-ready" : "tag-needs_info"}">${data.data_providers.weather.configured ? "Live (OpenWeather)" : "Estimate mode"}</span></div>
        </div>
        <div class="provider-card ${data.data_providers.currency.configured ? "configured" : "not-configured"}">
          <div class="provider-card-top"><b>Currency</b><span class="tag ${data.data_providers.currency.configured ? "tag-ready" : "tag-needs_info"}">${data.data_providers.currency.configured ? "Live (ExchangeRate-API)" : "Static fallback"}</span></div>
        </div>`;
    } catch (e) {
      statusEl.innerHTML = `<div class="empty-state">Failed to load provider status: ${escapeHtml(e.message)}</div>`;
    }
  }

  async function loadActivity() {
    try {
      const data = await Api.get("/api/activity?limit=15");
      usageEl.innerHTML = data.ai_usage.length
        ? data.ai_usage.map((u) => `
            <div class="activity-row">
              <span>${escapeHtml(u.provider)} · ${escapeHtml(u.operation)}</span>
              <span class="tag ${u.success ? "tag-ready" : "tag-needs_info"}">${u.success ? "ok" : "failed"}</span>
              ${u.fallback_used ? `<span class="tag">fallback used</span>` : ""}
              <span class="muted">${escapeHtml(u.created_at || "")}</span>
            </div>`).join("")
        : `<div class="empty-state">No AI calls recorded yet.</div>`;

      executionsEl.innerHTML = data.executions.length
        ? data.executions.map((ex) => `
            <div class="activity-row">
              <span>${escapeHtml(ex.task_description || "Agent run")}</span>
              <span class="tag ${ex.status === "completed" ? "tag-ready" : (ex.status === "failed" ? "tag-needs_info" : "tag-planning")}">${escapeHtml(ex.status)}</span>
              <span class="muted">${ex.iterations} iteration(s), ${(ex.tools_used || []).length} tool call(s)</span>
              <span class="muted">${escapeHtml(ex.created_at || "")}</span>
            </div>`).join("")
        : `<div class="empty-state">No agent executions recorded yet.</div>`;
    } catch (e) {
      usageEl.innerHTML = `<div class="empty-state">Failed to load usage.</div>`;
      executionsEl.innerHTML = `<div class="empty-state">Failed to load executions.</div>`;
    }
  }

  loadProviders();
  loadActivity();
})();
