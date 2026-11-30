// storage.js







const store = {
  get(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      if (raw === null) return fallback;
      const value = JSON.parse(raw);
      return (value === null || value === undefined) ? fallback : value;
    } catch (e) { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) {}
  }
};


function dayStr(d) { return d.toISOString().slice(0, 10); }
function todayKey() { return dayStr(new Date()); }
function yesterdayKey() {
  const d = new Date();
  d.setDate(d.getDate() - 1);
  return dayStr(d);
}



function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}


// screen reuses the same picture.
const LOGO_URI = ""; // filled at boot from the header image
function logoUri() {
  const el = document.getElementById("logo-img");
  return (el && el.src) || "";
}
