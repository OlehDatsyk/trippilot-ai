/* TripPilot AI - Trip Details page logic */
(function () {
  const panel = document.getElementById("trip-panel");

  function renderTrip(trip) {
    if (trip.is_demo) {
      document.getElementById("demo-banner").classList.remove("hidden");
    }
    panel.innerHTML = `
      <div class="detail-meta">
        <strong>Destination</strong><span>${escapeHtml(trip.destination) || "Not set yet"}</span>
        <strong>Origin</strong><span>${escapeHtml(trip.origin) || "-"}</span>
        <strong>Dates</strong><span>${escapeHtml(trip.start_date) || "TBC"} -> ${escapeHtml(trip.end_date) || "TBC"}</span>
        <strong>Duration</strong><span>${trip.duration_days || "?"} days</span>
        <strong>Travellers</strong><span>${trip.travellers} (${trip.adults} adult(s), ${trip.children} child(ren))</span>
        <strong>Budget</strong><span>${trip.budget ? trip.budget + " " + trip.currency : "Not specified"}</span>
        <strong>Estimated Total</strong><span>${trip.estimated_total ? trip.estimated_total.toFixed(2) + " " + trip.currency : "Not calculated yet"}</span>
        <strong>Travel Style</strong><span>${escapeHtml(trip.travel_style)}</span>
        <strong>Interests</strong><span class="chip-list">${(trip.interests || []).map((i) => `<span class="chip">${escapeHtml(i)}</span>`).join("") || "-"}</span>
        <strong>Status</strong><span>${statusTag(trip.status)}</span>
        <strong>AI Provider</strong><span>${escapeHtml(trip.ai_provider_used) || "not planned yet"}</span>
      </div>
      <p>${escapeHtml(trip.summary)}</p>
      ${(trip.assumptions || []).length ? `<p class="muted"><b>Assumptions:</b> ${trip.assumptions.map(escapeHtml).join("; ")}</p>` : ""}
    `;
  }

  async function loadTrip() {
    try {
      const trip = await Api.get(`/api/trips/${TRIP_ID}`);
      renderTrip(trip);
    } catch (e) {
      panel.innerHTML = `<div class="empty-state">Failed to load trip: ${escapeHtml(e.message)}</div>`;
    }
  }

  document.getElementById("replan-btn").addEventListener("click", async () => {
    const progressBox = document.getElementById("agent-progress");
    const resultBox = document.getElementById("agent-result");
    progressBox.classList.remove("hidden");
    progressBox.innerHTML = `<div class="step">Starting...</div>`;
    resultBox.classList.add("hidden");
    try {
      const result = await Api.post(`/api/trips/${TRIP_ID}/plan`, { regenerate: true });
      renderAgentProgress(progressBox, result.progress);
      resultBox.classList.remove("hidden");
      resultBox.innerHTML = result.status === "completed"
        ? `<strong>✓ ${escapeHtml(result.summary || "Trip updated.")}</strong>`
        : `<strong>⚠ ${escapeHtml(result.error || "Planning failed.")}</strong>`;
      Toast[result.status === "completed" ? "success" : "error"](result.status === "completed" ? "Trip updated." : (result.error || "Planning failed."));
      loadTrip();
    } catch (e) {
      Toast.error("Planning failed: " + e.message);
    }
  });

  document.getElementById("duplicate-btn").addEventListener("click", async () => {
    try {
      const newTrip = await Api.post(`/api/trips/${TRIP_ID}/duplicate`, {});
      Toast.success("Trip duplicated.");
      window.location.href = `/trip/${newTrip.id}`;
    } catch (e) {
      Toast.error("Duplicate failed: " + e.message);
    }
  });

  document.getElementById("delete-btn").addEventListener("click", async () => {
    if (!window.confirm("Delete this trip? This cannot be undone.")) return;
    try {
      await Api.del(`/api/trips/${TRIP_ID}`);
      Toast.success("Trip deleted.");
      window.location.href = "/trips";
    } catch (e) {
      Toast.error("Delete failed: " + e.message);
    }
  });

  document.querySelectorAll("[data-export]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const result = await Api.post(`/api/trips/${TRIP_ID}/export`, { format: btn.dataset.export });
        Toast.success(`Exported to ${result.path}`);
      } catch (e) {
        Toast.error("Export failed: " + e.message);
      }
    });
  });

  loadTrip();
})();
