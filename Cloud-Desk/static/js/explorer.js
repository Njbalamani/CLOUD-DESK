/* CloudDesk file explorer interactions. */
(function () {
  "use strict";

  const state = {
    workspaces: [], workspaceId: null, folders: [], folderId: null, files: [], query: "",
    selected: new Set(), favoritesOnly: false,
  };

  const dialog = document.getElementById("app-dialog");
  const titleNode = document.getElementById("dialog-title");
  const contentNode = document.getElementById("dialog-content");

  function openDialog(title, content, ready) {
    titleNode.textContent = title;
    contentNode.innerHTML = content;
    dialog.showModal();
    if (ready) ready(contentNode);
  }

  function closeDialog() { if (dialog.open) dialog.close(); }
  document.getElementById("dialog-close").addEventListener("click", closeDialog);

  function workspaceSelector() {
    return document.getElementById("workspace-selector");
  }

  async function loadWorkspaces() {
    const data = await CD.api("/api/v1/workspaces/?page_size=100");
    state.workspaces = data.results || [];
    const selector = workspaceSelector();
    selector.innerHTML = state.workspaces.map((w) => `<option value="${w.id}">${CD.escapeHtml(w.name)}</option>`).join("");
    if (state.workspaces.length) {
      state.workspaceId = state.workspaces[0].id;
      selector.value = state.workspaceId;
    }
    selector.onchange = () => { state.workspaceId = selector.value; state.folderId = null; state.selected.clear(); updateBulkBar(); refresh(); };
  }

  async function loadFolders() {
    const suffix = state.workspaceId ? `?workspace_id=${state.workspaceId}` : "";
    const data = await CD.api(`/api/v1/files/folders/${suffix}`);
    state.folders = data || [];
    document.getElementById("bulk-folder").innerHTML = `<option value="">Workspace root</option>${state.folders.map((folder) => `<option value="${folder.id}">${CD.escapeHtml(folder.path)}</option>`).join("")}`;
    renderTree();
    renderBreadcrumb();
  }

  function folderChildren(parentId) {
    return state.folders.filter((folder) => folder.parent === parentId);
  }

  function renderTree() {
    const root = document.getElementById("folder-tree");
    let html = `<div class="tree-item ${state.folderId ? "" : "active"}" data-folder="">▤ All files</div>`;
    function branch(parent, depth) {
      folderChildren(parent).forEach((folder) => {
        html += `<div class="tree-item ${state.folderId === folder.id ? "active" : ""}" data-folder="${folder.id}" style="padding-left:${10 + depth * 14}px">▸ ${CD.escapeHtml(folder.name)}</div>`;
        branch(folder.id, depth + 1);
      });
    }
    branch(null, 0);
    root.innerHTML = html;
    root.querySelectorAll("[data-folder]").forEach((node) => {
      node.onclick = () => {
        state.folderId = node.dataset.folder || null;
        state.query = "";
        state.selected.clear(); updateBulkBar();
        document.getElementById("search-input").value = "";
        renderTree(); renderBreadcrumb(); loadFiles();
      };
    });
  }

  function renderBreadcrumb() {
    const node = document.getElementById("breadcrumb");
    const parts = [`<button data-folder="">All files</button>`];
    let current = state.folders.find((folder) => folder.id === state.folderId);
    const chain = [];
    while (current) { chain.unshift(current); current = state.folders.find((f) => f.id === current.parent); }
    chain.forEach((folder) => parts.push(`<span>/</span><button data-folder="${folder.id}">${CD.escapeHtml(folder.name)}</button>`));
    node.innerHTML = parts.join(" ");
    node.querySelectorAll("button").forEach((button) => {
      button.onclick = () => { state.folderId = button.dataset.folder || null; state.selected.clear(); updateBulkBar(); renderTree(); renderBreadcrumb(); loadFiles(); };
    });
  }

  function rowHtml(file, aiResult) {
    const ext = (file.extension || (file.name || "").split(".").pop() || "?").replace(".", "").toUpperCase().slice(0, 4);
    const detail = aiResult && aiResult.snippet ? `<br><span class="meta truncate" style="display:block">✦ ${CD.escapeHtml(aiResult.snippet)}</span>` : "";
    return `<tr>
      <td><input type="checkbox" data-select="${file.id}" ${state.selected.has(file.id) ? "checked" : ""} aria-label="Select ${CD.escapeHtml(file.name)}"></td>
      <td><div class="file-name"><span class="file-icon">${CD.escapeHtml(ext)}</span><span><strong>${CD.escapeHtml(file.name)}</strong>${detail}</span></div></td>
      <td>${CD.humanBytes(file.size_bytes)}</td>
      <td><span class="badge">${CD.escapeHtml(ext)}</span></td>
      <td class="meta">${CD.formatDate(file.created_at || file.updated_at)}</td>
      <td><div class="row-actions" style="justify-content:flex-end">
        <button class="btn btn-sm ${file.is_favorite ? "btn-primary" : ""}" data-action="favorite" data-id="${file.id}" title="Toggle favorite">${file.is_favorite ? "★" : "☆"}</button>
        <button class="btn btn-sm" data-action="preview" data-id="${file.id}">Preview</button>
        <button class="btn btn-sm" data-action="download" data-id="${file.id}">Download</button>
        <button class="btn btn-sm" data-action="share" data-id="${file.id}">Share</button>
        <button class="btn btn-sm" data-action="versions" data-id="${file.id}">Versions</button>
        <button class="btn btn-sm" data-action="ai" data-id="${file.id}">✦ AI</button>
        <button class="btn btn-sm" data-action="comments" data-id="${file.id}">Comments</button>
        <button class="btn btn-sm" data-action="more" data-id="${file.id}">•••</button>
      </div></td>
    </tr>`;
  }

  async function loadFiles(ai = false) {
    const body = document.getElementById("file-rows");
    try {
      let results;
      const query = state.query;
      if (ai) {
        const params = new URLSearchParams({ q: query });
        if (state.workspaceId) params.set("workspace_id", state.workspaceId);
        const data = await CD.api(`/api/v1/ai/search/?${params}`);
        results = data.results || [];
      } else if (state.favoritesOnly) {
        const data = await CD.api(`/api/v1/files/favorites/${query ? `?search=${encodeURIComponent(query)}` : ""}`);
        results = data.results || [];
      } else {
        const params = new URLSearchParams();
        if (state.workspaceId) params.set("workspace_id", state.workspaceId);
        if (state.folderId && !query) params.set("folder_id", state.folderId);
        if (query) params.set("search", query);
        const type = document.getElementById("type-filter").value;
        if (type) params.set("file_type", type);
        const data = await CD.api(`/api/v1/files/?${params}`);
        results = data.results || [];
      }
      state.files = results;
      body.innerHTML = results.length ? results.map((file) => rowHtml(file, file)).join("") : `<tr><td colspan="6" class="empty">No documents found.</td></tr>`;
      document.getElementById("result-summary").textContent = `${results.length} document${results.length === 1 ? "" : "s"}${ai ? " · AI ranked" : ""}`;
      bindRowActions();
    } catch (error) {
      body.innerHTML = `<tr><td colspan="6" class="empty">${CD.escapeHtml(error.message)}</td></tr>`;
    }
  }

  function bindRowActions() {
    document.querySelectorAll("#file-rows input[data-select]").forEach((checkbox) => checkbox.onchange = () => {
      if (checkbox.checked) state.selected.add(checkbox.dataset.select);
      else state.selected.delete(checkbox.dataset.select);
      updateBulkBar();
    });
    document.querySelectorAll("#file-rows button[data-action]").forEach((button) => {
      button.onclick = () => {
        const id = button.dataset.id;
        const file = state.files.find((item) => item.id === id) || { id };
        const action = button.dataset.action;
        if (action === "favorite") toggleFavorite(file);
        if (action === "preview") window.open(`/api/v1/files/${id}/preview/`, "_blank", "noopener");
        if (action === "download") CD.download(`/api/v1/files/${id}/download/`, file.name).catch((e) => CD.toast(e.message, "error"));
        if (action === "share") shareDialog(file);
        if (action === "versions") versionsDialog(file);
        if (action === "ai") aiDialog(file);
        if (action === "comments") commentsDialog(file);
        if (action === "more") moreDialog(file);
      };
    });
  }

  async function toggleFavorite(file) {
    try {
      const result = await CD.api(`/api/v1/files/${file.id}/favorite/`, { method: "POST" });
      CD.toast(result.favorite ? "Added to favorites" : "Removed from favorites", "success");
      loadFiles();
    } catch (error) { CD.toast(error.message, "error"); }
  }

  function updateBulkBar() {
    const bar = document.getElementById("bulk-bar");
    bar.style.display = state.selected.size ? "flex" : "none";
    document.getElementById("bulk-count").textContent = `${state.selected.size} selected`;
    const selector = document.getElementById("bulk-folder");
    if (selector.options.length <= 1 && state.folders.length) {
      selector.innerHTML = `<option value="">Workspace root</option>${state.folders.map((folder) => `<option value="${folder.id}">${CD.escapeHtml(folder.path)}</option>`).join("")}`;
    }
  }

  async function bulkAction(action) {
    if (!state.selected.size) return;
    const ids = Array.from(state.selected);
    try {
      if (action === "download") {
        await CD.download("/api/v1/files/bulk-download/", "clouddesk-files.zip", { method: "POST", body: { ids } });
      } else {
        const body = { ids, action };
        if (action === "move") body.folder_id = document.getElementById("bulk-folder").value || null;
        const result = await CD.api("/api/v1/files/bulk/", { method: "POST", body });
        CD.toast(`${result.updated} files updated`, "success");
        state.selected.clear();
        updateBulkBar();
        loadFolders();
      }
      if (action !== "download") loadFiles();
    } catch (error) { CD.toast(error.message, "error"); }
  }

  async function uploadFiles(files) {
    for (const file of files) {
      const form = new FormData();
      form.append("file", file);
      form.append("workspace_id", state.workspaceId || "");
      if (state.folderId) form.append("folder_id", state.folderId);
      try {
        await CD.api("/api/v1/files/", { method: "POST", body: form });
        CD.toast(`${file.name} uploaded`, "success", "Upload complete");
      } catch (error) {
        const existing = state.files.find((item) => item.name.toLowerCase() === file.name.toLowerCase());
        if (error.message.toLowerCase().includes("already exists") && existing && confirm(`${file.name} already exists. Upload it as a new version?`)) {
          const retry = new FormData();
          retry.append("file", file);
          retry.append("workspace_id", state.workspaceId || "");
          retry.append("file_id", existing.id);
          retry.append("change_note", "Uploaded from explorer");
          try { await CD.api("/api/v1/files/", { method: "POST", body: retry }); CD.toast(`New version of ${file.name} uploaded`, "success"); }
          catch (nested) { CD.toast(nested.message, "error", "Upload failed"); }
        } else {
          CD.toast(error.message, "error", "Upload failed");
        }
      }
    }
    loadFiles();
  }

  async function shareDialog(file) {
    openDialog(`Share ${file.name}`, `
      <div class="field"><label>Create controlled link</label><small>The token is shown only once. Store it securely.</small></div>
      <div class="grid grid-2">
        <div class="field"><label>Label</label><input id="link-label" placeholder="Client review"></div>
        <div class="field"><label>Permission</label><select id="link-permission"><option value="view">Read only</option><option value="comment">Comment</option><option value="edit">Edit</option></select></div>
        <div class="field"><label>Password (optional)</label><input id="link-password" type="password"></div>
        <div class="field"><label>Expires in hours</label><input id="link-expiry" type="number" min="1" placeholder="24"></div>
        <div class="field"><label>Max views (0 = unlimited)</label><input id="link-views" type="number" min="0" value="0"></div>
        <div class="field"><label>Max downloads (0 = unlimited)</label><input id="link-downloads" type="number" min="0" value="0"></div>
      </div>
      <button class="btn btn-primary" id="create-link">Generate link</button>
      <div id="new-token"></div>
      <hr style="border:0;border-top:1px solid var(--line);margin:22px 0">
      <h3>Grant direct access</h3>
      <div class="grid grid-2">
        <div class="field"><label>User email</label><input id="grant-email" type="email" placeholder="teammate@example.com"></div>
        <div class="field"><label>Permission</label><select id="grant-permission"><option value="view">View</option><option value="comment">Comment</option><option value="edit">Edit</option><option value="manage">Manage</option></select></div>
      </div>
      <button class="btn" id="grant-btn">Grant access</button>
      <div id="link-list" style="margin-top:18px"></div>
      <div id="permission-list" style="margin-top:18px"></div>`, async (root) => {
      async function refreshLists() {
        const links = await CD.api(`/api/v1/sharing/links/?file_id=${file.id}`);
        root.querySelector("#link-list").innerHTML = `<h3>Active links</h3>` + (links.length ? links.map((link) => `
          <div class="notification-item">
            <span class="badge ${link.is_valid ? "good" : "bad"}">${link.permission}</span>
            <div style="flex:1"><strong>${CD.escapeHtml(link.label)}</strong><br><span class="meta">${link.view_count} views · ${link.download_count} downloads · ${link.expires_at ? "expires " + CD.formatDate(link.expires_at) : "no expiry"}</span></div>
            ${link.revoked ? "" : `<button class="btn btn-sm btn-danger" data-revoke="${link.id}">Revoke</button>`}
          </div>`).join("") : `<div class="empty">No links yet.</div>`);
        root.querySelectorAll("[data-revoke]").forEach((button) => button.onclick = async () => {
          await CD.api(`/api/v1/sharing/links/${button.dataset.revoke}/`, { method: "DELETE" });
          CD.toast("Sharing link revoked", "success"); refreshLists();
        });
        const grants = await CD.api(`/api/v1/sharing/permissions/?file_id=${file.id}`);
        root.querySelector("#permission-list").innerHTML = `<h3>User permissions</h3>` + (grants.length ? grants.map((grant) => `
          <div class="notification-item"><span class="badge">${grant.permission}</span><span style="flex:1">${CD.escapeHtml(grant.user_email)}</span>
          ${grant.revoked ? `<span class="badge bad">revoked</span>` : `<button class="btn btn-sm btn-danger" data-revoke-grant="${grant.id}">Revoke</button>`}</div>`).join("") : `<div class="empty">No direct grants.</div>`);
        root.querySelectorAll("[data-revoke-grant]").forEach((button) => button.onclick = async () => {
          await CD.api(`/api/v1/sharing/permissions/${button.dataset.revokeGrant}/`, { method: "DELETE" });
          CD.toast("Permission revoked", "success"); refreshLists();
        });
      }
      root.querySelector("#create-link").onclick = async () => {
        try {
          const payload = {
            file_id: file.id,
            label: root.querySelector("#link-label").value,
            permission: root.querySelector("#link-permission").value,
            password: root.querySelector("#link-password").value || null,
            expires_in_hours: root.querySelector("#link-expiry").value || null,
            max_views: root.querySelector("#link-views").value || 0,
            max_downloads: root.querySelector("#link-downloads").value || 0,
          };
          const link = await CD.api("/api/v1/sharing/links/", { method: "POST", body: payload });
          root.querySelector("#new-token").innerHTML = `<div class="field" style="margin-top:16px"><label>Secure token (copy now)</label><div class="token-box" id="token-text">${CD.escapeHtml(link.token)}</div><button class="btn btn-sm" id="copy-token">Copy token</button></div>`;
          root.querySelector("#copy-token").onclick = () => navigator.clipboard.writeText(link.token).then(() => CD.toast("Token copied"));
          refreshLists();
        } catch (error) { CD.toast(error.message, "error"); }
      };
      root.querySelector("#grant-btn").onclick = async () => {
        try {
          await CD.api("/api/v1/sharing/permissions/", { method: "POST", body: {
            file_id: file.id, email: root.querySelector("#grant-email").value,
            permission: root.querySelector("#grant-permission").value,
          }});
          CD.toast("Access granted", "success"); refreshLists();
        } catch (error) { CD.toast(error.message, "error"); }
      };
      refreshLists().catch((error) => CD.toast(error.message, "error"));
    });
  }

  async function versionsDialog(file) {
    openDialog(`Version history · ${file.name}`, `<div id="versions-list"><div class="empty">Loading…</div></div>`, async (root) => {
      const versions = await CD.api(`/api/v1/files/${file.id}/versions/`);
      root.querySelector("#versions-list").innerHTML = versions.length ? versions.map((version) => `
        <div class="notification-item">
          <span class="badge gold">v${version.version_number}</span>
          <div style="flex:1"><strong>${CD.humanBytes(version.size_bytes)}</strong><br><span class="meta">${CD.formatDate(version.created_at)} · ${CD.escapeHtml(version.change_note || "No note")}</span></div>
          ${version.id === file.current_version ? `<span class="badge good">current</span>` : `<button class="btn btn-sm" data-restore="${version.id}">Restore</button>`}
        </div>`).join("") : `<div class="empty">No versions found.</div>`;
      root.querySelectorAll("[data-restore]").forEach((button) => button.onclick = async () => {
        try {
          await CD.api(`/api/v1/files/${file.id}/versions/${button.dataset.restore}/restore/`, { method: "POST" });
          CD.toast("Version restored as a new version", "success"); versionsDialog(file); loadFiles();
        } catch (error) { CD.toast(error.message, "error"); }
      });
    });
  }

  function aiDialog(file) {
    openDialog(`AI assistant · ${file.name}`, `
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button class="btn btn-sm" data-analysis="summary">Summarize</button>
        <button class="btn btn-sm" data-analysis="topics">Key topics</button>
        <button class="btn btn-sm" data-analysis="description">Description</button>
      </div>
      <div class="field" style="margin-top:18px"><label>Ask a grounded question</label><textarea id="ai-question" rows="2" placeholder="What decisions were made?"></textarea></div>
      <button class="btn btn-primary" id="ai-ask">Ask from this document</button>
      <div id="ai-result" class="result-box" style="margin-top:16px">Choose an action. Answers are generated only from extracted document text.</div>`, (root) => {
      async function analyze(type, question) {
        root.querySelector("#ai-result").textContent = "Analyzing…";
        try {
          const result = await CD.api("/api/v1/ai/analyze/", { method: "POST", body: {
            file_id: file.id, analysis_type: type, question: question || "",
          }});
          const sources = (result.sources || []).map((source) => `<div class="source">“${CD.escapeHtml(source.text)}”</div>`).join("");
          const topics = (result.topics || []).map((topic) => `<span class="badge gold">${CD.escapeHtml(topic.term)} · ${topic.weight}</span>`).join(" ");
          root.querySelector("#ai-result").innerHTML = `<strong>${CD.escapeHtml(result.content)}</strong><div style="margin-top:12px">${topics}</div><div style="margin-top:12px">${sources}</div>`;
        } catch (error) { root.querySelector("#ai-result").textContent = error.message; }
      }
      root.querySelectorAll("[data-analysis]").forEach((button) => button.onclick = () => analyze(button.dataset.analysis));
      root.querySelector("#ai-ask").onclick = () => analyze("answer", root.querySelector("#ai-question").value);
    });
  }

  function commentsDialog(file) {
    openDialog(`Comments · ${file.name}`, `
      <div id="comments-list"><div class="empty">Loading…</div></div>
      <div class="field" style="margin-top:18px"><label>Add a comment</label><textarea id="comment-body" rows="3" maxlength="5000" placeholder="Share context with collaborators"></textarea></div>
      <button class="btn btn-primary" id="post-comment">Post comment</button>`, async (root) => {
      async function load() {
        const comments = await CD.api(`/api/v1/files/${file.id}/comments/`);
        root.querySelector("#comments-list").innerHTML = comments.length ? comments.map((comment) => `
          <div class="notification-item">
            <span class="avatar">${CD.escapeHtml((comment.author_name || comment.author_email || "?").slice(0, 1).toUpperCase())}</span>
            <div style="flex:1;min-width:0"><strong>${CD.escapeHtml(comment.author_name || comment.author_email || "Unknown")}</strong><br><span class="meta">${CD.formatDate(comment.created_at)}</span><p>${CD.escapeHtml(comment.body)}</p></div>
            ${comment.author_email === window.CLOUDDESK.userEmail ? `<button class="btn btn-sm btn-danger" data-delete="${comment.id}">Delete</button>` : ""}
          </div>`).join("") : `<div class="empty">No comments yet.</div>`;
        root.querySelectorAll("[data-delete]").forEach((button) => button.onclick = async () => {
          try {
            await CD.api(`/api/v1/files/${file.id}/comments/${button.dataset.delete}/`, { method: "DELETE" });
            CD.toast("Comment deleted", "success"); load();
          } catch (error) { CD.toast(error.message, "error"); }
        });
      }
      root.querySelector("#post-comment").onclick = async () => {
        const body = root.querySelector("#comment-body").value.trim();
        if (!body) { CD.toast("Comment cannot be empty", "error"); return; }
        try {
          await CD.api(`/api/v1/files/${file.id}/comments/`, { method: "POST", body: { body } });
          root.querySelector("#comment-body").value = "";
          CD.toast("Comment posted", "success"); load();
        } catch (error) { CD.toast(error.message, "error"); }
      };
      await load();
    });
  }

  function moreDialog(file) {
    openDialog(`Manage ${file.name}`, `
      <div class="field"><label>Rename</label><input id="rename-value" value="${CD.escapeHtml(file.name)}"></div>
      <button class="btn" id="rename-btn">Save name</button>
      <div class="field" style="margin-top:18px"><label>Move to folder</label><select id="move-folder"><option value="">Workspace root</option>${state.folders.map((f) => `<option value="${f.id}">${CD.escapeHtml(f.path)}</option>`).join("")}</select></div>
      <button class="btn" id="move-btn">Move file</button>
      <div style="margin-top:24px"><button class="btn btn-danger" id="delete-btn">Move to trash</button></div>`, (root) => {
      root.querySelector("#rename-btn").onclick = async () => {
        try {
          await CD.api(`/api/v1/files/${file.id}/`, { method: "PATCH", body: { name: root.querySelector("#rename-value").value } });
          CD.toast("File renamed", "success"); closeDialog(); loadFiles();
        } catch (error) { CD.toast(error.message, "error"); }
      };
      root.querySelector("#move-btn").onclick = async () => {
        try {
          await CD.api(`/api/v1/files/${file.id}/`, { method: "PATCH", body: { folder_id: root.querySelector("#move-folder").value || null } });
          CD.toast("File moved", "success"); closeDialog(); loadFiles();
        } catch (error) { CD.toast(error.message, "error"); }
      };
      root.querySelector("#delete-btn").onclick = async () => {
        if (!confirm(`Move ${file.name} to trash?`)) return;
        try {
          await CD.api(`/api/v1/files/${file.id}/`, { method: "DELETE" });
          CD.toast("File moved to trash", "success"); closeDialog(); loadFiles();
        } catch (error) { CD.toast(error.message, "error"); }
      };
    });
  }

  async function trashDialog() {
    openDialog("Trash and recovery", `<div id="trash-list"><div class="empty">Loading…</div></div>`, async (root) => {
      const data = await CD.api(`/api/v1/files/trash/${state.workspaceId ? `?workspace_id=${state.workspaceId}` : ""}`);
      const files = data.files || [];
      root.querySelector("#trash-list").innerHTML = files.length ? files.map((file) => `
        <div class="notification-item"><span class="file-icon">${CD.escapeHtml(file.extension || "?")}</span>
          <div style="flex:1"><strong>${CD.escapeHtml(file.name)}</strong><br><span class="meta">Deleted ${CD.formatDate(file.deleted_at)}</span></div>
          <button class="btn btn-sm" data-restore-file="${file.id}">Restore</button>
          <button class="btn btn-sm btn-danger" data-purge-file="${file.id}">Delete forever</button></div>`).join("") : `<div class="empty">Trash is empty.</div>`;
      root.querySelectorAll("[data-restore-file]").forEach((button) => button.onclick = async () => {
        await CD.api("/api/v1/files/trash/restore/", { method: "POST", body: { item_type: "file", id: button.dataset.restoreFile } });
        CD.toast("File restored", "success"); trashDialog(); loadFiles();
      });
      root.querySelectorAll("[data-purge-file]").forEach((button) => button.onclick = async () => {
        if (!confirm("Permanently delete this file and all its versions?")) return;
        await CD.api(`/api/v1/files/${button.dataset.purgeFile}/purge/`, { method: "DELETE" });
        CD.toast("File permanently deleted", "success"); trashDialog();
      });
    });
  }

  document.getElementById("new-folder-btn").onclick = async () => {
    const name = prompt("Folder name");
    if (!name) return;
    try {
      await CD.api("/api/v1/files/folders/", { method: "POST", body: { name, parent_id: state.folderId, workspace_id: state.workspaceId } });
      CD.toast("Folder created", "success"); loadFolders();
    } catch (error) { CD.toast(error.message, "error"); }
  };
  document.getElementById("trash-btn").onclick = trashDialog;
  document.getElementById("favorites-btn").onclick = () => {
    state.favoritesOnly = !state.favoritesOnly;
    document.getElementById("favorites-btn").classList.toggle("btn-primary", state.favoritesOnly);
    state.selected.clear(); updateBulkBar(); loadFiles();
  };
  document.getElementById("select-all").onchange = (event) => {
    state.selected = new Set(event.target.checked ? state.files.map((file) => file.id) : []);
    document.querySelectorAll("#file-rows input[data-select]").forEach((checkbox) => { checkbox.checked = event.target.checked; });
    updateBulkBar();
  };
  document.getElementById("bulk-move").onclick = () => bulkAction("move");
  document.getElementById("bulk-download").onclick = () => bulkAction("download");
  document.getElementById("bulk-trash").onclick = () => {
    if (confirm(`Move ${state.selected.size} selected file(s) to trash?`)) bulkAction("trash");
  };
  document.getElementById("upload-btn").onclick = () => document.getElementById("file-input").click();
  document.getElementById("file-input").onchange = (event) => uploadFiles(event.target.files);
  document.getElementById("search-btn").onclick = () => { state.query = document.getElementById("search-input").value.trim(); loadFiles(false); };
  document.getElementById("ai-search-btn").onclick = () => { state.query = document.getElementById("search-input").value.trim(); loadFiles(true); };
  document.getElementById("search-input").onkeydown = (event) => { if (event.key === "Enter") { state.query = event.target.value.trim(); loadFiles(false); } };
  document.getElementById("type-filter").onchange = () => loadFiles(false);

  const dropzone = document.getElementById("dropzone");
  ["dragenter", "dragover"].forEach((event) => dropzone.addEventListener(event, (e) => { e.preventDefault(); dropzone.classList.add("drag"); }));
  ["dragleave", "drop"].forEach((event) => dropzone.addEventListener(event, (e) => { e.preventDefault(); dropzone.classList.remove("drag"); }));
  dropzone.addEventListener("drop", (e) => uploadFiles(e.dataTransfer.files));

  async function refresh() { await loadFolders(); await loadFiles(); }
  document.addEventListener("DOMContentLoaded", async () => {
    try { await loadWorkspaces(); await refresh(); }
    catch (error) { CD.toast(error.message, "error", "Explorer unavailable"); }
  });
})();
