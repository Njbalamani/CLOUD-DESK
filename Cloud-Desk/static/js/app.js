/* CloudDesk shared browser utilities. */
(function () {
  "use strict";

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  async function api(path, options = {}) {
    const opts = Object.assign({ credentials: "same-origin", headers: {} }, options);
    opts.headers = Object.assign({}, opts.headers);
    const token = (window.CLOUDDESK && window.CLOUDDESK.csrfToken) || getCookie("csrftoken");
    if (token) opts.headers["X-CSRFToken"] = token;
    if (opts.body && !(opts.body instanceof FormData) && typeof opts.body !== "string") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(path, opts);
    const contentType = response.headers.get("Content-Type") || "";
    let data = null;
    if (contentType.includes("json")) {
      data = await response.json();
    } else if (response.status !== 204) {
      data = await response.blob();
    }
    if (!response.ok) {
      const message = (data && data.error && data.error.message) ||
        (data && data.detail) || `Request failed (${response.status})`;
      throw new Error(typeof message === "string" ? message : JSON.stringify(message));
    }
    return data;
  }

  function toast(message, type = "success", title = "CloudDesk") {
    window.dispatchEvent(new CustomEvent("clouddesk:toast", { detail: { message, type, title } }));
  }

  function humanBytes(bytes) {
    const value = Number(bytes || 0);
    if (!value) return "0 B";
    const units = ["B", "KB", "MB", "GB", "TB"];
    const index = Math.min(units.length - 1, Math.floor(Math.log(value) / Math.log(1024)));
    return `${(value / Math.pow(1024, index)).toFixed(index ? 1 : 0)} ${units[index]}`;
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;",
    })[char]);
  }

  function formatDate(value) {
    if (!value) return "—";
    return new Date(value).toLocaleString();
  }

  async function download(path, filename, options = {}) {
    let blob = await api(path, options);
    if (!(blob instanceof Blob)) {
      blob = new Blob([JSON.stringify(blob, null, 2)], { type: "application/json" });
    }
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename || "download";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  }

  function mountToasts() {
    const container = document.getElementById("toast-stack");
    if (!container) return;
    window.addEventListener("clouddesk:toast", (event) => {
      const detail = event.detail || {};
      const node = document.createElement("div");
      node.className = `toast ${detail.type || "success"}`;
      const title = document.createElement("strong");
      title.textContent = detail.title || "CloudDesk";
      const message = document.createElement("span");
      message.textContent = detail.message || "";
      node.append(title, message);
      container.appendChild(node);
      setTimeout(() => node.remove(), 4800);
    });
  }

  window.CD = { api, toast, humanBytes, escapeHtml, formatDate, download };

  document.addEventListener("DOMContentLoaded", () => {
    mountToasts();
    document.addEventListener("keydown", (event) => {
      if (event.key === "/" && !/input|textarea/i.test(document.activeElement.tagName)) {
        const search = document.querySelector(".top-search input");
        if (search) { event.preventDefault(); search.focus(); }
      }
    });
    api("/api/v1/notifications/?page_size=1").then((data) => {
      const badge = document.getElementById("nav-unread");
      if (badge && data.unread_count != null) badge.textContent = data.unread_count;
    }).catch(() => {});
  });
})();
