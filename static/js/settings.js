/* TripPilot AI - Settings page logic */
(function () {
  const fields = {
    preferred_provider: document.getElementById("pref-provider"),
    preferred_currency: document.getElementById("pref-currency"),
    preferred_travel_style: document.getElementById("pref-style"),
    preferred_pace: document.getElementById("pref-pace"),
    preferred_accommodation_type: document.getElementById("pref-accommodation"),
    favourite_destinations: document.getElementById("pref-destinations"),
    favourite_activities: document.getElementById("pref-activities"),
    preferred_airlines: document.getElementById("pref-airlines"),
    default_budget: document.getElementById("pref-budget"),
  };

  async function load() {
    try {
      const data = await Api.get("/api/settings");
      const prefs = data.preferences || {};
      Object.keys(fields).forEach((key) => {
        if (fields[key] && prefs[key] !== undefined) {
          fields[key].value = prefs[key];
        }
      });
    } catch (e) {
      Toast.error("Failed to load preferences: " + e.message);
    }
  }

  document.getElementById("save-prefs-btn").addEventListener("click", async () => {
    const btn = document.getElementById("save-prefs-btn");
    const payload = {};
    Object.keys(fields).forEach((key) => {
      if (fields[key]) payload[key] = fields[key].value;
    });
    btn.disabled = true;
    btn.textContent = "Saving...";
    try {
      await Api.post("/api/settings", payload);
      Toast.success("Preferences saved.");
    } catch (e) {
      Toast.error("Failed to save preferences: " + e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "💾 Save Preferences";
    }
  });

  document.getElementById("clear-prefs-btn").addEventListener("click", async () => {
    if (!window.confirm("Clear all saved preferences? This cannot be undone.")) return;
    try {
      await Api.post("/api/settings/clear", {});
      Toast.success("Preferences cleared.");
      load();
    } catch (e) {
      Toast.error("Failed to clear preferences: " + e.message);
    }
  });

  load();
})();
