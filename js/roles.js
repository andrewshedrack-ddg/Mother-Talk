// roles.js




//




// (gateRole below) before it shows anything.

const ROLES = ["learner", "contributor", "admin"];



function siteRoot() {
  const p = window.location.pathname;
  const i = p.indexOf("/frontend/");
  if (i >= 0) return p.slice(0, i + 1);
  return p.slice(0, p.lastIndexOf("/") + 1);
}

function roleHome(role) {
  if (role === "learner") return siteRoot() + "index.html";
  return siteRoot() + "frontend/" + role + "/index.html";
}

function currentRole() { return store.get("mt_role", ""); }
function currentName() { return store.get("mt_name", ""); }



function loginAs(name, role) {
  store.set("mt_name", name || "Guest");
  store.set("mt_role", role);
  window.location.replace(roleHome(role));
}






// the gate is only reached by the direct link.
function gateRole(role) {
  const gate = document.getElementById("role-gate");
  const app = document.getElementById("app");
  if (currentRole() === role) {
    if (gate) gate.hidden = true;
    renderRoleBadge();
    return true;
  }
  if (app) app.style.display = "none";
  if (gate) {
    gate.hidden = false;
    const form = document.getElementById("gate-form");
    const input = document.getElementById("gate-name");
    const err = document.getElementById("gate-error");
    if (form) form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const name = input ? input.value.trim() : "";
      if (!name) { if (err) err.textContent = "Please type your name."; return; }
      loginAs(name, role);
    });
  }
  return false;
}

function logout() {
  store.set("mt_role", "");
  window.location.replace(siteRoot() + "index.html");
}


function renderRoleBadge() {
  const badge = document.getElementById("role-badge");
  if (badge) badge.textContent = currentRole() + " · " + currentName();
  const out = document.getElementById("btn-logout");
  if (out) out.addEventListener("click", logout);
}





// link between the three sides on the demo site.
function getSubmissions() { return store.get("mt_contrib_submissions", []); }
function saveSubmissions(list) { store.set("mt_contrib_submissions", list); }
function getApprovedStories() { return store.get("mt_approved_stories", []); }
function saveApprovedStories(list) { store.set("mt_approved_stories", list); }
