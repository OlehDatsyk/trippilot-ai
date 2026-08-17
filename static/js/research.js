/* TripPilot AI - Research page logic */
(function () {
  const panel = document.getElementById("research-panel");
  const weatherPanel = document.getElementById("weather-panel");

  function researchHtml(r) {
    return `
      <div class="research-header">
        <h3>${escapeHtml(r.destination)}</h3>
        ${dataModeTag(r.data_mode)}
        ${r.provider_used ? `<span class="muted">via ${escapeHtml(r.provider_used)}</span>` : ""}
      </div>
      <p>${escapeHtml(r.overview)}</p>
      <div class="kv-list">
        <div class="kv-row"><b>Best Time to Visit</b><span>${escapeHtml(r.best_time_to_visit)}</span></div>
        <div class="kv-row"><b>Local Transport</b><span>${escapeHtml(r.local_transport)}</span></div>
        <div class="kv-row"><b>Food</b><span>${escapeHtml(r.food)}</span></div>
        <div class="kv-row"><b>Culture</b><span>${escapeHtml(r.culture)}</span></div>
        <div class="kv-row"><b>Safety</b><span>${escapeHtml(r.safety)}</span></div>
      </div>
      ${(r.attractions || []).length ? `<p><b>Attractions:</b> ${r.attractions.map(escapeHtml).join(", ")}</p>` : ""}
      ${(r.neighborhoods || []).length ? `<p><b>Neighborhoods:</b> ${r.neighborhoods.map(escapeHtml).join(", ")}</p>` : ""}
      ${r.typical_costs && Object.keys(r.typical_costs).length ? `<p><b>Typical Costs:</b> ${Object.entries(r.typical_costs).map(([k, v]) => `${escapeHtml(k)}: ${escapeHtml(String(v))}`).join(", ")}</p>` : ""}
      ${(r.tips || []).length ? `<p><b>Tips:</b> ${r.tips.map(escapeHtml).join("; ")}</p>` : ""}
      ${(r.disadvantages || []).length ? `<p><b>Things to consider:</b> ${r.disadvantages.map(escapeHtml).join("; ")}</p>` : ""}
    `;
  }

  async function loadResearch() {
    try {
      const data = await Api.get(`/api/trips/${TRIP_ID}/research`);
      if (!data.research.length) {
        panel.innerHTML = `<div class="loading">No research yet - click "Research Destination".</div>`;
        return;
      }
      panel.innerHTML = researchHtml(data.research[0]);
    } catch (e) {
      panel.innerHTML = `<div class="empty-state">Failed to load research: ${escapeHtml(e.message)}</div>`;
    }
  }

  document.getElementById("research-btn").addEventListener("click", async () => {
    const btn = document.getElementById("research-btn");
    btn.disabled = true;
    btn.textContent = "Researching...";
    panel.innerHTML = `<div class="loading">Researching destination...</div>`;
    try {
      const result = await Api.post(`/api/trips/${TRIP_ID}/research`, {});
      panel.innerHTML = researchHtml(result);
      Toast.success("Destination research updated.");
    } catch (e) {
      panel.innerHTML = `<div class="empty-state">Research failed: ${escapeHtml(e.message)}</div>`;
      Toast.error("Research failed: " + e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "🔎 Research Destination";
    }
  });

  document.getElementById("weather-btn").addEventListener("click", async () => {
    const btn = document.getElementById("weather-btn");
    btn.disabled = true;
    btn.textContent = "Checking...";
    weatherPanel.classList.remove("hidden");
    weatherPanel.innerHTML = `<div class="loading">Checking weather...</div>`;
    try {
      const trip = await Api.get(`/api/trips/${TRIP_ID}`);
      if (!trip.destination) {
        weatherPanel.innerHTML = `<div class="empty-state">Set a destination for this trip first.</div>`;
        return;
      }
      const month = trip.start_date ? new Date(trip.start_date).getMonth() + 1 : undefined;
      const params = new URLSearchParams({ destination: trip.destination });
      if (month) params.set("month", month);
      const weather = await Api.get(`/api/weather?${params.toString()}`);
      if (weather.error) {
        weatherPanel.innerHTML = `<div class="empty-state">${escapeHtml(weather.error)}</div>`;
        return;
      }
      const temp = weather.temperature_c !== undefined
        ? `${escapeHtml(String(weather.temperature_c))}°C (feels like ${escapeHtml(String(weather.feels_like_c ?? "-"))}°C)`
        : (weather.temperature_c_range ? escapeHtml(String(weather.temperature_c_range)) : "-");
      weatherPanel.innerHTML = `
        <h3>Weather - ${escapeHtml(trip.destination)} ${dataModeTag(weather.data_mode)}</h3>
        <div class="kv-list">
          ${weather.season ? `<div class="kv-row"><b>Season</b><span>${escapeHtml(weather.season)}</span></div>` : ""}
          <div class="kv-row"><b>Temperature</b><span>${temp}</span></div>
          <div class="kv-row"><b>Conditions</b><span>${escapeHtml(weather.conditions || "")}</span></div>
          ${weather.humidity_percent !== undefined ? `<div class="kv-row"><b>Humidity</b><span>${escapeHtml(String(weather.humidity_percent))}%</span></div>` : ""}
          ${weather.rain_probability !== undefined ? `<div class="kv-row"><b>Rain Probability</b><span>${escapeHtml(String(weather.rain_probability))}</span></div>` : ""}
        </div>
        ${weather.travel_advice ? `<p class="muted">${escapeHtml(weather.travel_advice)}</p>` : ""}`;
    } catch (e) {
      weatherPanel.innerHTML = `<div class="empty-state">Failed to check weather: ${escapeHtml(e.message)}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = "🌤 Check Weather";
    }
  });

  loadResearch();
})();
