/* TripPilot AI - shared rendering helpers used across pages. */
function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function statusTag(status) {
  return `<span class="tag tag-${status}">${escapeHtml((status || "").replace("_", " "))}</span>`;
}

function dataModeTag(mode) {
  if (!mode) return "";
  return `<span class="data-mode data-mode-${escapeHtml(mode)}">${escapeHtml(mode.replace("_", " "))}</span>`;
}

function tripCardHtml(trip) {
  return `
    <div class="trip-card" data-id="${trip.id}">
      <div class="trip-card-top">
        <span class="trip-name">${escapeHtml(trip.title || trip.destination || "Untitled trip")}</span>
        ${statusTag(trip.status)}
      </div>
      <div class="trip-route">${escapeHtml(trip.origin || "?")} -> ${escapeHtml(trip.destination || "?")} · ${trip.duration_days || "?"} days · ${trip.travellers || 1} traveller(s)</div>
      <div class="trip-tags">
        ${trip.travel_style ? `<span class="tag">${escapeHtml(trip.travel_style)}</span>` : ""}
        ${trip.budget ? `<span class="tag">${trip.budget} ${escapeHtml(trip.currency)}</span>` : ""}
        ${trip.is_demo ? `<span class="tag tag-demo">example</span>` : ""}
      </div>
    </div>`;
}

function renderTripList(container, trips) {
  if (!trips || trips.length === 0) {
    container.innerHTML = `<div class="empty-state">No trips yet. <a href="/planner">Plan your first trip -></a></div>`;
    return;
  }
  container.innerHTML = trips.map(tripCardHtml).join("");
  container.querySelectorAll(".trip-card").forEach((card) => {
    card.addEventListener("click", () => {
      window.location.href = `/trip/${card.dataset.id}`;
    });
  });
}

function renderAgentProgress(container, steps) {
  container.classList.remove("hidden");
  container.innerHTML = (steps || []).map((s) => `<div class="step ${s.status === "error" ? "error" : "done"}">${escapeHtml(s.step)}</div>`).join("");
}
