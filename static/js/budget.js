/* TripPilot AI - Budget page logic */
(function () {
  const summaryEl = document.getElementById("budget-summary");
  const chartEl = document.getElementById("budget-chart");

  async function load() {
    try {
      const data = await Api.get(`/api/trips/${TRIP_ID}/budget`);
      if (!data.items.length) {
        summaryEl.innerHTML = `<div class="empty-state">No budget calculated yet. Click "Recalculate Budget".</div>`;
        chartEl.innerHTML = "";
        return;
      }
      summaryEl.innerHTML = `
        <div class="kv-list">
          <div class="kv-row"><b>Total Estimated</b><span>${data.total.toFixed(2)} ${escapeHtml(data.currency)}</span></div>
          <div class="kv-row"><b>Stated Budget</b><span>${data.stated_budget ? data.stated_budget.toFixed(2) + " " + escapeHtml(data.currency) : "Not specified"}</span></div>
          <div class="kv-row"><b>Remaining</b><span>${data.remaining !== null ? data.remaining.toFixed(2) + " " + escapeHtml(data.currency) : "-"}</span></div>
          <div class="kv-row"><b>Per Person</b><span>${data.per_person.toFixed(2)} ${escapeHtml(data.currency)}</span></div>
        </div>`;

      const max = Math.max(...data.items.map((i) => i.amount), 1);
      chartEl.innerHTML = data.items.map((i) => `
        <div class="budget-bar-row">
          <div class="budget-bar-label">${escapeHtml(i.category.replace("_", " "))}</div>
          <div class="budget-bar-track"><div class="budget-bar-fill" style="width:${(i.amount / max) * 100}%"></div></div>
          <div class="budget-bar-value">${i.amount.toFixed(0)} ${escapeHtml(i.currency)}</div>
        </div>`).join("");
    } catch (e) {
      summaryEl.innerHTML = `<div class="empty-state">Failed to load budget: ${escapeHtml(e.message)}</div>`;
    }
  }

  document.getElementById("recalculate-btn").addEventListener("click", async () => {
    const btn = document.getElementById("recalculate-btn");
    btn.disabled = true;
    btn.textContent = "Calculating...";
    try {
      await Api.post(`/api/trips/${TRIP_ID}/budget`, {});
      Toast.success("Budget recalculated.");
      load();
    } catch (e) {
      Toast.error("Recalculation failed: " + e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "↻ Recalculate Budget";
    }
  });

  load();
})();
