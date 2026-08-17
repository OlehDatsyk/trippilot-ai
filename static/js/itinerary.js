/* TripPilot AI - Itinerary page logic */
(function () {
  const daysEl = document.getElementById("itinerary-days");
  const poolEl = document.getElementById("activity-pool");

  function dayHtml(day) {
    return `
      <div class="itinerary-day" data-id="${day.id}">
        <div class="itinerary-day-header">
          <h3>Day ${day.day_number}${day.date ? " · " + escapeHtml(day.date) : ""}</h3>
          <span class="muted">Est. cost: ${day.estimated_cost} · <button class="btn btn-ghost remove-day-btn" data-id="${day.id}">🗑 Remove</button></span>
        </div>
        <div class="itinerary-blocks">
          <div class="itinerary-block"><h4>Morning</h4><ul>${(day.morning || []).map((a) => `<li>${escapeHtml(a)}</li>`).join("") || "<li>-</li>"}</ul></div>
          <div class="itinerary-block"><h4>Afternoon</h4><ul>${(day.afternoon || []).map((a) => `<li>${escapeHtml(a)}</li>`).join("") || "<li>-</li>"}</ul></div>
          <div class="itinerary-block"><h4>Evening</h4><ul>${(day.evening || []).map((a) => `<li>${escapeHtml(a)}</li>`).join("") || "<li>-</li>"}</ul></div>
        </div>
        ${day.transport_notes ? `<p class="muted"><b>Transport:</b> ${escapeHtml(day.transport_notes)}</p>` : ""}
        ${(day.food_recommendations || []).length ? `<p class="muted"><b>Food:</b> ${day.food_recommendations.map(escapeHtml).join(", ")}</p>` : ""}
        ${day.notes ? `<p class="muted">${escapeHtml(day.notes)}</p>` : ""}
      </div>`;
  }

  async function loadItinerary() {
    try {
      const data = await Api.get(`/api/trips/${TRIP_ID}/itinerary`);
      if (!data.itinerary.length) {
        daysEl.innerHTML = `<div class="empty-state">No itinerary yet. Click "Regenerate Itinerary" to build one.</div>`;
        return;
      }
      daysEl.innerHTML = data.itinerary.map(dayHtml).join("");
      daysEl.querySelectorAll(".remove-day-btn").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
          e.stopPropagation();
          if (!window.confirm("Remove this day from the itinerary?")) return;
          // No dedicated delete-day endpoint; PATCH it to empty content instead
          // so the record (and any linked activities) stays traceable.
          try {
            await Api.patch(`/api/itinerary/${btn.dataset.id}`, { morning: [], afternoon: [], evening: [], notes: "Removed by user." });
            Toast.success("Day cleared.");
            loadItinerary();
          } catch (err) { Toast.error(err.message); }
        });
      });
    } catch (e) {
      daysEl.innerHTML = `<div class="empty-state">Failed to load itinerary: ${escapeHtml(e.message)}</div>`;
    }
  }

  async function loadActivityPool() {
    try {
      const data = await Api.get(`/api/trips/${TRIP_ID}/activities`);
      const unscheduled = data.activities.filter((a) => !a.itinerary_day_id);
      poolEl.innerHTML = unscheduled.length
        ? unscheduled.map((a) => `<div class="activity-chip">${escapeHtml(a.name)} <span class="muted">(${escapeHtml(a.category)}, ~${a.estimated_cost})</span></div>`).join("")
        : `<div class="empty-state">No suggested activities yet.</div>`;
    } catch (e) {
      poolEl.innerHTML = `<div class="empty-state">Failed to load activities.</div>`;
    }
  }

  document.getElementById("regenerate-btn").addEventListener("click", async () => {
    const btn = document.getElementById("regenerate-btn");
    btn.disabled = true;
    btn.textContent = "Regenerating...";
    try {
      await Api.post(`/api/trips/${TRIP_ID}/itinerary`, {});
      Toast.success("Itinerary regenerated.");
      loadItinerary();
    } catch (e) {
      Toast.error("Regeneration failed: " + e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "↻ Regenerate Itinerary";
    }
  });

  document.getElementById("add-activity-btn").addEventListener("click", async () => {
    const name = window.prompt("Activity name:");
    if (!name) return;
    try {
      await Api.post(`/api/trips/${TRIP_ID}/activities`, { name, category: "other" });
      Toast.success("Activity added.");
      loadActivityPool();
    } catch (e) {
      Toast.error("Failed to add activity: " + e.message);
    }
  });

  loadItinerary();
  loadActivityPool();
})();
