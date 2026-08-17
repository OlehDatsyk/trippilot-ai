/* TripPilot AI - shared UI chrome: theme toggle, nav highlighting, toasts. */
(function () {
  const THEME_KEY = "trippilot_theme";

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
  }

  function initTheme() {
    const saved = localStorage.getItem(THEME_KEY) || "dark";
    applyTheme(saved);
    const btn = document.getElementById("theme-toggle");
    if (btn) {
      btn.addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme");
        const next = current === "dark" ? "light" : "dark";
        applyTheme(next);
        localStorage.setItem(THEME_KEY, next);
      });
    }
  }

  function highlightNav() {
    const path = window.location.pathname.replace("/", "").split("/")[0];
    document.querySelectorAll(".nav-links a[data-nav]").forEach((a) => {
      if (a.dataset.nav === path || (path === "" && a.dataset.nav === "dashboard")) {
        a.classList.add("active");
      }
    });
  }

  function initSidebarToggle() {
    const toggle = document.getElementById("sidebar-toggle");
    const sidebar = document.getElementById("sidebar");
    if (toggle && sidebar) {
      toggle.addEventListener("click", () => sidebar.classList.toggle("open"));
    }
  }

  async function initProviderBadge() {
    const badge = document.getElementById("provider-badge");
    if (!badge) return;
    try {
      const data = await Api.get("/api/providers");
      const configured = data.configured || [];
      badge.textContent = configured.length
        ? `AI: ${configured.join(", ")}`
        : "AI: not configured";
      badge.title = "Configured providers: " + (configured.join(", ") || "none");
    } catch (e) {
      badge.textContent = "AI: unknown";
    }
  }

  window.Toast = {
    show(message, type = "info") {
      const container = document.getElementById("toast-container");
      if (!container) return;
      const el = document.createElement("div");
      el.className = `toast toast-${type}`;
      el.textContent = message;
      container.appendChild(el);
      setTimeout(() => el.remove(), 5000);
    },
    success: (m) => window.Toast.show(m, "success"),
    error: (m) => window.Toast.show(m, "error"),
    warning: (m) => window.Toast.show(m, "warning"),
    info: (m) => window.Toast.show(m, "info"),
  };

  document.addEventListener("DOMContentLoaded", () => {
    initTheme();
    highlightNav();
    initSidebarToggle();
    initProviderBadge();
  });
})();
