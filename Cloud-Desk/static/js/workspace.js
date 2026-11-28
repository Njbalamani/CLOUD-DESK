/* Workspace settings and membership management. */
(function () {
  "use strict";
  let workspace = null;

  async function loadWorkspace() {
    const data = await CD.api("/api/v1/workspaces/?page_size=100");
    workspace = (data.results || [])[0] || null;
    if (!workspace) {
      document.getElementById("workspace-details").innerHTML = `<div class="empty">No workspace found.</div>`;
      return;
    }
    document.getElementById("ws-name").value = workspace.name;
    document.getElementById("ws-description").value = workspace.description || "";
    document.getElementById("ws-quota").value = Math.round(workspace.quota_bytes / (1024 ** 3));
    document.getElementById("workspace-details").innerHTML = `
      <div class="notification-item"><span class="badge gold">${CD.escapeHtml(workspace.role || "member")}</span>
        <div style="flex:1"><strong>${CD.escapeHtml(workspace.name)}</strong><br><span class="meta">${CD.humanBytes(workspace.used_bytes)} used · ${CD.humanBytes(workspace.available_bytes)} available</span></div></div>`;
    await loadMembers();
  }

  async function loadMembers() {
    const list = document.getElementById("member-list");
    const data = await CD.api(`/api/v1/workspaces/${workspace.id}/members/?page_size=100`);
    const members = data.results || [];
    list.innerHTML = members.length ? members.map((member) => {
      const isSelf = member.user_email === window.CLOUDDESK.userEmail;
      return `<div class="notification-item">
        <span class="avatar">${CD.escapeHtml(member.display_name.slice(0, 1).toUpperCase())}</span>
        <div style="flex:1;min-width:0"><strong>${CD.escapeHtml(member.display_name)}</strong><br><span class="meta">${CD.escapeHtml(member.user_email)}</span></div>
        <select class="btn btn-sm" data-role="${member.id}" ${isSelf && member.role === "owner" ? "disabled" : ""}>
          ${["viewer", "editor", "admin", "owner"].map((role) => `<option value="${role}" ${member.role === role ? "selected" : ""}>${role}</option>`).join("")}
        </select>
        ${isSelf && member.role === "owner" ? "" : `<button class="btn btn-sm btn-danger" data-remove="${member.id}">Remove</button>`}
      </div>`;
    }).join("") : `<div class="empty">No members found.</div>`;
    list.querySelectorAll("[data-role]").forEach((select) => select.onchange = async () => {
      try {
        await CD.api(`/api/v1/workspaces/${workspace.id}/members/${select.dataset.role}/`, { method: "PATCH", body: { role: select.value } });
        CD.toast("Member role updated", "success");
      } catch (error) { CD.toast(error.message, "error"); loadMembers(); }
    });
    list.querySelectorAll("[data-remove]").forEach((button) => button.onclick = async () => {
      if (!confirm("Remove this member from the workspace?")) return;
      try {
        await CD.api(`/api/v1/workspaces/${workspace.id}/members/${button.dataset.remove}/`, { method: "DELETE" });
        CD.toast("Member removed", "success"); loadMembers();
      } catch (error) { CD.toast(error.message, "error"); }
    });
  }

  document.getElementById("save-workspace").onclick = async () => {
    if (!workspace) return;
    try {
      await CD.api(`/api/v1/workspaces/${workspace.id}/`, { method: "PATCH", body: {
        name: document.getElementById("ws-name").value,
        description: document.getElementById("ws-description").value,
        quota_bytes: Math.max(1, Number(document.getElementById("ws-quota").value)) * (1024 ** 3),
      }});
      CD.toast("Workspace updated", "success"); loadWorkspace();
    } catch (error) { CD.toast(error.message, "error"); }
  };

  document.getElementById("add-member").onclick = async () => {
    if (!workspace) return;
    try {
      await CD.api(`/api/v1/workspaces/${workspace.id}/members/`, { method: "POST", body: {
        email: document.getElementById("member-email").value,
        role: document.getElementById("member-role").value,
      }});
      document.getElementById("member-email").value = "";
      CD.toast("Member added", "success"); loadMembers();
    } catch (error) { CD.toast(error.message, "error"); }
  };

  document.getElementById("create-workspace").onclick = async () => {
    try {
      const created = await CD.api("/api/v1/workspaces/", { method: "POST", body: {
        name: document.getElementById("new-workspace-name").value,
        description: document.getElementById("new-workspace-description").value,
        quota_bytes: Math.max(1, Number(document.getElementById("new-workspace-quota").value)) * (1024 ** 3),
      }});
      workspace = created;
      document.getElementById("new-workspace-name").value = "";
      document.getElementById("new-workspace-description").value = "";
      CD.toast("Workspace created", "success"); loadWorkspace();
    } catch (error) { CD.toast(error.message, "error"); }
  };

  document.addEventListener("DOMContentLoaded", () => loadWorkspace().catch((error) => CD.toast(error.message, "error")));
})();
