/* TripPilot AI - Trip Planner page logic */
(function () {
  function buildRawRequest() {
    const manual = document.getElementById("raw-request").value.trim();
    if (manual) return manual;

    const origin = document.getElementById("f-origin").value.trim();
    const destination = document.getElementById("f-destination").value.trim();
    const start = document.getElementById("f-start-date").value;
    const end = document.getElementById("f-end-date").value;
    const adults = document.getElementById("f-adults").value || "1";
    const children = document.getElementById("f-children").value || "0";
    const budget = document.getElementById("f-budget").value;
    const currency = document.getElementById("f-currency").value;
    const style = document.getElementById("f-style").value;
    const accommodation = document.getElementById("f-accommodation").value;
    const transport = document.getElementById("f-transport").value;
    const interests = document.getElementById("f-interests").value.trim();
    const instructions = document.getElementById("f-instructions").value.trim();

    let parts = [];
    if (origin && destination) parts.push(`I want to travel from ${origin} to ${destination}.`);
    else if (destination) parts.push(`I want to travel to ${destination}.`);
    if (start && end) parts.push(`From ${start} to ${end}.`);
    parts.push(`${adults} adult(s)${children !== "0" ? ` and ${children} child(ren)` : ""} travelling.`);
    if (budget) parts.push(`Budget is ${budget} ${currency}.`);
    parts.push(`Travel style: ${style}.`);
    if (accommodation) parts.push(`Accommodation preference: ${accommodation}.`);
    if (transport) parts.push(`Transportation preference: ${transport}.`);
    if (interests) parts.push(`Interests: ${interests}.`);
    if (instructions) parts.push(instructions);
    return parts.join(" ");
  }

  function structuredFields() {
    return {
      origin: document.getElementById("f-origin").value.trim(),
      destination: document.getElementById("f-destination").value.trim(),
      start_date: document.getElementById("f-start-date").value,
      end_date: document.getElementById("f-end-date").value,
      adults: parseInt(document.getElementById("f-adults").value || "1", 10),
      children: parseInt(document.getElementById("f-children").value || "0", 10),
      budget: parseFloat(document.getElementById("f-budget").value || "0"),
      currency: document.getElementById("f-currency").value,
      travel_style: document.getElementById("f-style").value,
      accommodation_preference: document.getElementById("f-accommodation").value,
      transportation_preference: document.getElementById("f-transport").value,
      interests: document.getElementById("f-interests").value.split(",").map((s) => s.trim()).filter(Boolean),
      special_requests: document.getElementById("f-instructions").value.trim(),
    };
  }

  async function planTrip() {
    const rawRequest = buildRawRequest();
    if (!rawRequest) { Toast.warning("Tell us at least a little about your trip."); return; }

    const btn = document.getElementById("plan-trip-btn");
    btn.disabled = true;
    btn.textContent = "Planning...";
    const progressBox = document.getElementById("agent-progress");
    const resultBox = document.getElementById("agent-result");
    progressBox.classList.remove("hidden");
    progressBox.innerHTML = `<div class="step">Creating trip...</div>`;
    resultBox.classList.add("hidden");

    try {
      // Create the trip record first with any structured fields, then let
      // the agent extract/merge the rest from the raw request.
      const fields = structuredFields();
      const createPayload = { raw_request: rawRequest };
      Object.entries(fields).forEach(([k, v]) => {
        if (v !== "" && v !== 0 && !(Array.isArray(v) && v.length === 0)) createPayload[k] = v;
      });
      const trip = await Api.post("/api/trips", createPayload);

      const result = await Api.post("/api/agent/run", { request: rawRequest, trip_id: trip.id });
      renderAgentProgress(progressBox, result.progress);
      resultBox.classList.remove("hidden");

      if (result.status === "completed") {
        if (result.trip_status === "needs_info") {
          resultBox.innerHTML = `<strong>❓ ${escapeHtml(result.summary)}</strong><p class="muted">Add more detail above and try again, or open the trip to continue.</p>`;
        } else {
          resultBox.innerHTML = `<strong>✓ Trip ready!</strong><p>${escapeHtml(result.summary)}</p>`;
          Toast.success("Your trip is ready.");
        }
        setTimeout(() => { window.location.href = `/trip/${trip.id}`; }, result.trip_status === "needs_info" ? 0 : 1200);
      } else {
        resultBox.innerHTML = `<strong>⚠ ${escapeHtml(result.error || "Trip planning failed.")}</strong>`;
        Toast.error(result.error || "Trip planning failed.");
      }
    } catch (e) {
      Toast.error("Failed to plan trip: " + e.message);
      document.getElementById("agent-progress").classList.add("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "✈ Plan My Trip";
    }
  }

  document.getElementById("plan-trip-btn").addEventListener("click", planTrip);
})();
