/* Account profile, token and data controls. */
(function () {
  "use strict";

  async function loadProfile() {
    const profile = await CD.api("/api/v1/auth/profile/");
    document.getElementById("profile-email").value = profile.email;
    document.getElementById("profile-first").value = profile.first_name || "";
    document.getElementById("profile-last").value = profile.last_name || "";
    document.getElementById("profile-phone").value = profile.phone_number || "";
    document.getElementById("profile-tz").value = profile.time_zone || "UTC";
    document.getElementById("profile-bio").value = profile.bio || "";
  }

  document.getElementById("save-profile").onclick = async () => {
    try {
      await CD.api("/api/v1/auth/profile/", { method: "PATCH", body: {
        first_name: document.getElementById("profile-first").value,
        last_name: document.getElementById("profile-last").value,
        phone_number: document.getElementById("profile-phone").value,
        time_zone: document.getElementById("profile-tz").value,
        bio: document.getElementById("profile-bio").value,
      }});
      CD.toast("Profile updated", "success");
    } catch (error) { CD.toast(error.message, "error"); }
  };

  document.getElementById("rotate-token").onclick = async () => {
    if (!confirm("Rotate your API token? Existing integrations must be updated.")) return;
    try {
      const result = await CD.api("/api/v1/auth/token/rotate/", { method: "POST" });
      const node = document.getElementById("new-token");
      node.textContent = result.token;
      node.style.display = "block";
      CD.toast("API token rotated", "success");
    } catch (error) { CD.toast(error.message, "error"); }
  };

  document.getElementById("change-password").onclick = async () => {
    try {
      const result = await CD.api("/api/v1/auth/password/change/", { method: "POST", body: {
        old_password: document.getElementById("old-password").value,
        new_password: document.getElementById("new-password").value,
      }});
      CD.toast(result.detail, "success");
      document.getElementById("old-password").value = "";
      document.getElementById("new-password").value = "";
    } catch (error) { CD.toast(error.message, "error"); }
  };

  document.getElementById("export-data").onclick = () => {
    CD.download("/api/v1/auth/data/export/", "clouddesk-data-export.json").catch((error) => CD.toast(error.message, "error"));
  };

  document.addEventListener("DOMContentLoaded", () => loadProfile().catch((error) => CD.toast(error.message, "error")));
})();
