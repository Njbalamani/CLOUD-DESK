/* Dashboard charts and storage visualization without third-party dependencies. */
(function () {
  "use strict";

  const CHART_COLORS = ["#d8b46a", "#6f9dff", "#4fd1a5", "#c084fc", "#ff8f6b", "#94a3b8"];

  function renderList(target, items, emptyText) {
    const node = document.getElementById(target);
    if (!node) return;
    if (!items.length) {
      node.innerHTML = "";
      const empty = document.createElement("div");
      empty.className = "empty empty-state";
      empty.textContent = emptyText;
      node.appendChild(empty);
      return;
    }
    node.innerHTML = items.map((item) => `
      <div class="notification-item">
        <span class="file-icon">${CD.escapeHtml((item.name || "?").split(".").pop().slice(0, 4).toUpperCase())}</span>
        <div style="flex:1;min-width:0">
          <strong class="truncate">${CD.escapeHtml(item.name)}</strong><br>
          <span class="meta">${CD.humanBytes(item.size_bytes)} · ${item.uploaded_by ? CD.escapeHtml(item.uploaded_by) : "shared"}</span>
        </div>
        <span class="meta">${CD.formatDate(item.created_at)}</span>
      </div>`).join("");
  }

  function renderChart(types) {
    const host = document.getElementById("type-chart");
    if (!host) return;
    host.innerHTML = "";
    const rows = types && types.length ? types.slice(0, 6) : [{ extension: "No files", count: 0 }];
    const max = Math.max(...rows.map((item) => Number(item.count) || 0), 1);
    rows.forEach((item, index) => {
      const count = Number(item.count) || 0;
      const row = document.createElement("div");
      row.className = "type-row";
      const label = document.createElement("span");
      label.className = "type-label";
      label.textContent = (item.extension || "—").toUpperCase();
      const bar = document.createElement("div");
      bar.className = "type-bar";
      const fill = document.createElement("span");
      fill.style.width = `${rows.length && types.length ? Math.max(4, (count / max) * 100) : 0}%`;
      fill.style.setProperty("--chart-color", CHART_COLORS[index % CHART_COLORS.length]);
      bar.appendChild(fill);
      const value = document.createElement("span");
      value.className = "type-count";
      value.textContent = types.length ? String(count) : "—";
      row.append(label, bar, value);
      host.appendChild(row);
    });
  }

  function renderStorage(percent) {
    const ring = document.getElementById("storage-core");
    if (!ring) return;
    const value = Math.min(100, Math.max(0, Number(percent) || 0));
    ring.style.setProperty("--percent", value);
    ring.setAttribute("aria-label", `${value}% of workspace quota used`);
  }

  async function load(workspaceId) {
    const suffix = workspaceId ? `?workspace_id=${encodeURIComponent(workspaceId)}` : "";
    try {
      const data = await CD.api(`/api/v1/analytics/dashboard/${suffix}`);
      const totals = data.totals || {};
      document.getElementById("m-used").textContent = CD.humanBytes(totals.used_bytes);
      document.getElementById("m-quota").textContent = `${totals.used_percent || 0}% of ${CD.humanBytes(totals.quota_bytes)}`;
      document.getElementById("m-progress").style.width = `${totals.used_percent || 0}%`;
      document.getElementById("m-available").textContent = CD.humanBytes(totals.available_bytes);
      document.getElementById("m-files").textContent = totals.file_count || 0;
      const onboarding = document.getElementById("onboarding-card");
      if (onboarding) onboarding.hidden = (Number(totals.file_count) || 0) > 0;
      document.getElementById("m-folders").textContent = `${totals.folder_count || 0} folders`;
      document.getElementById("m-shared").textContent = totals.shared_count || 0;
      document.getElementById("core-percent").textContent = `${totals.used_percent || 0}%`;
      renderChart(data.file_types || []);
      renderStorage(totals.used_percent || 0);
      renderList("recent-list", data.recent_uploads || [], "No uploads yet");
      renderList("shared-list", data.shared_documents || [], "No active shares");
      const selector = document.getElementById("workspace-selector");
      selector.innerHTML = (data.workspaces || []).map((w) => `<option value="${w.id}" ${data.workspace && data.workspace.id === w.id ? "selected" : ""}>${CD.escapeHtml(w.name)}</option>`).join("");
      selector.onchange = () => load(selector.value);
    } catch (error) {
      CD.toast(error.message, "error", "Dashboard unavailable");
    }
  }

  document.addEventListener("DOMContentLoaded", () => load(new URLSearchParams(location.search).get("workspace_id")));
})();
