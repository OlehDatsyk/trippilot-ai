/* TripPilot AI - Dashboard page logic */
(function () {
  async function loadStats() {
    try {
      const stats = await Api.get("/api/dashboard/stats");
      document.getElementById("stat-total").textContent = stats.total_trips;
      document.getElementById("stat-ready").textContent = stats.ready;
      document.getElementById("stat-planning").textContent = stats.planning;
      document.getElementById("stat-needs-info").textContent = stats.needs_info;
      document.getElementById("stat-budget").textContent = stats.total_budget_planned;
      const providers = Object.keys(stats.provider_usage || {});
      document.getElementById("stat-provider").textContent = providers.length ? providers.join(", ") : "-";
    } catch (e) {
      Toast.error("Failed to load dashboard stats: " + e.message);
    }
  }

  async function loadRecentTrips() {
    const container = document.getElementById("recent-trips");
    try {
      const data = await Api.get("/api/trips");
      renderTripList(container, data.trips.slice(0, 6));
    } catch (e) {
      container.innerHTML = `<div class="empty-state">Failed to load trips.</div>`;
    }
  }

  document.getElementById("quick-plan-btn").addEventListener("click", async () => {
    const request = document.getElementById("quick-request").value.trim();
    if (!request) { Toast.warning("Describe a trip first."); return; }
    const btn = document.getElementById("quick-plan-btn");
    btn.disabled = true;
    btn.textContent = "Planning...";
    try {
      const result = await Api.post("/api/agent/run", { request });
      if (result.trip_id) {
        window.location.href = `/trip/${result.trip_id}`;
      } else {
        Toast.error(result.error || "Could not plan trip.");
      }
    } catch (e) {
      Toast.error("Failed to plan trip: " + e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "✈ Plan My Trip";
    }
  });

  loadStats();
  loadRecentTrips();
})();
