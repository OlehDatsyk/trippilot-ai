/* TripPilot AI - About page logic */
(function () {
  const listEl = document.getElementById("tools-list");

  function toolHtml(tool) {
    const params = Object.entries(tool.parameters || {})
      .map(([name, hint]) => `<code>${escapeHtml(name)}</code> <span class="muted">(${escapeHtml(hint)})</span>`)
      .join(", ");
    return `
      <div class="tool-card">
        <div class="tool-card-top"><b>${escapeHtml(tool.name)}</b></div>
        <p class="muted">${escapeHtml(tool.description)}</p>
        ${params ? `<div class="tool-params">${params}</div>` : ""}
      </div>`;
  }

  async function load() {
    try {
      const data = await Api.get("/api/tools");
      listEl.innerHTML = data.tools.length
        ? data.tools.map(toolHtml).join("")
        : `<div class="empty-state">No tools registered.</div>`;
    } catch (e) {
      listEl.innerHTML = `<div class="empty-state">Failed to load tools: ${escapeHtml(e.message)}</div>`;
    }
  }

  load();
})();
