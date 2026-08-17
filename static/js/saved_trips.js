/* TripPilot AI - Saved Trips page logic */
(function () {
  const listEl = document.getElementById("trip-list");
  const statusFilter = document.getElementById("filter-status");

  async function load() {
    listEl.innerHTML = `<div class="loading">Loading trips...</div>`;
    try {
      const status = statusFilter.value;
      const data = await Api.get(`/api/trips${status ? "?status=" + status : ""}`);
      renderTripList(listEl, data.trips);
    } catch (e) {
      listEl.innerHTML = `<div class="empty-state">Failed to load trips: ${escapeHtml(e.message)}</div>`;
    }
  }

  statusFilter.addEventListener("change", load);
  load();
})();
