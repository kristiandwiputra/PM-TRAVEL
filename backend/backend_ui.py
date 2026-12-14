"""Antarmuka web backend NEXUS — Admin Portal dengan dark/light theme, motion, warna selaras frontend."""

import json
import os
from html import escape
from urllib.parse import quote

from fastapi import FastAPI
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse, Response

CSS_VERSION = "11"


def _portal_home() -> str:
    """Return the Overview/portal URL path (e.g. '/backend' behind Nginx, '/' locally)."""
    base = (os.environ.get("PMTRAVEL_PORTAL_BASE") or "").strip().rstrip("/")
    return base if base else "/"

# ─── Favicon — ikon navigasi selaras dengan frontend PM-TRAVEL ───────────────
BRAND_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" fill="none">'
    '<rect width="48" height="48" rx="11" fill="#183e32"/>'
    # Panah navigasi rotate 45° → mengarah kanan-atas (northeast), sama seperti frontend
    '<g transform="rotate(45 24 24)">'
    '<polygon points="24,8 40,40 24,32 8,40" fill="#d8ee9b"/>'
    '<line x1="24" y1="8" x2="24" y2="32" stroke="#183e32" stroke-width="2.5" stroke-linecap="round"/>'
    '</g>'
    '</svg>'
)

# ─── Tag info ─────────────────────────────────────────────────────────────────
TAG_META: dict[str, tuple[str, str]] = {
    "Health":         ("/health",             "Probe liveness dan verifikasi koneksi PostgreSQL/PostGIS."),
    "Authentication": ("/api/auth/*",         "Login JWT Bearer 30 menit dan profil akun admin/operator."),
    "Vehicles":       ("/api/vehicles/*",     "Pengelolaan armada, penugasan operator, dan posisi GPS terakhir."),
    "Devices":        ("/api/devices/*",      "Registrasi perangkat ESP32 dan pemetaan ke kendaraan."),
    "Route Targets":  ("/api/route-targets/*","Konfigurasi titik target koridor Hajimena & Kotabumi."),
    "Trips":          ("/api/trips/*",        "Siklus trip, snapshot target, jarak GPS, dan histori lokasi."),
    "Passenger":      ("/api/public/*",       "Ringkasan perjalanan aktif untuk penumpang via kode publik."),
}

# ─── Main stylesheet ──────────────────────────────────────────────────────────
BACKEND_UI_CSS = r"""
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

/* ══════════════════════════════════════════════
   DESIGN TOKENS — warna selaras frontend PM-TRAVEL
   dark  : latar gelap berbasis forest-green
   light : latar terang #f5f7f5 seperti frontend
   ══════════════════════════════════════════════ */
:root {
  /* shared */
  --forest:     #183e32;
  --forest-md:  #2e6b55;
  --forest-lt:  #3d8c6e;
  --lime:       #d8ee9b;
  --lime-dk:    #bcd87a;
  --lime-dim:   rgba(216,238,155,.15);

  /* dark defaults */
  --bg:         #0d1a14;
  --bg-alt:     #111f18;
  --surface:    #162a20;
  --surface2:   #1e3829;
  --surface3:   #264535;
  --border:     #2a4537;
  --border2:    #366050;
  --ink:        #e8f5e9;
  --ink2:       #a7c5b0;
  --ink3:       #6b9880;
  --ok:         #4ade80;
  --ok-lt:      rgba(74,222,128,.12);
  --ok-bd:      rgba(74,222,128,.3);
  --warn:       #facc15;
  --warn-lt:    rgba(250,204,21,.12);
  --warn-bd:    rgba(250,204,21,.3);
  --err:        #f87171;
  --err-lt:     rgba(248,113,113,.12);
  --err-bd:     rgba(248,113,113,.3);
  --accent:     var(--lime);
  --accent-btn: var(--forest-md);
  --shadow-sm:  0 2px 8px rgba(0,0,0,.35);
  --shadow-md:  0 4px 24px rgba(0,0,0,.45);
  color-scheme: dark;
}

[data-theme="light"] {
  --bg:         #f5f7f5;
  --bg-alt:     #edf2ee;
  --surface:    #ffffff;
  --surface2:   #f0f5f1;
  --surface3:   #e4ede6;
  --border:     #d1e0d5;
  --border2:    #b3ceb9;
  --ink:        #183e32;
  --ink2:       #3d6650;
  --ink3:       #6b9880;
  --ok:         #15803d;
  --ok-lt:      rgba(21,128,61,.1);
  --ok-bd:      rgba(21,128,61,.28);
  --warn:       #b45309;
  --warn-lt:    rgba(180,83,9,.1);
  --warn-bd:    rgba(180,83,9,.28);
  --err:        #dc2626;
  --err-lt:     rgba(220,38,38,.1);
  --err-bd:     rgba(220,38,38,.28);
  --accent:     var(--forest);
  --accent-btn: var(--forest);
  --shadow-sm:  0 2px 8px rgba(24,62,50,.08);
  --shadow-md:  0 4px 24px rgba(24,62,50,.12);
  color-scheme: light;
}

/* ══════════════════════════════════════════════
   BASE
   ══════════════════════════════════════════════ */
*{box-sizing:border-box;margin:0;padding:0;}
html,body{
  min-height:100vh;
  min-height:100dvh;
  background:var(--bg);
  color:var(--ink);
  font-family:'DM Sans',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
  font-size:14px;
  -webkit-font-smoothing:antialiased;
  -webkit-tap-highlight-color:transparent;
  -webkit-text-size-adjust:100%;
  overscroll-behavior-x:none;
  transition:background .35s,color .35s;
}
a{color:inherit;text-decoration:none;touch-action:manipulation;}
button,[role="button"],.btn,.btn-sm,.theme-btn,.topbar-nav a,.mod-link,.ql-item{
  touch-action:manipulation;
  user-select:none;
  -webkit-user-select:none;
}
@media(pointer:coarse){
  input,select,textarea{font-size:16px!important;}
}
code,.mono{font-family:'JetBrains Mono',ui-monospace,monospace;}

/* ══════════════════════════════════════════════
   KEYFRAME ANIMATIONS
   ══════════════════════════════════════════════ */
@keyframes fadeUp {
  from { opacity:0; transform:translateY(18px); }
  to   { opacity:1; transform:translateY(0);    }
}
@keyframes fadeIn {
  from { opacity:0; }
  to   { opacity:1; }
}
@keyframes pulse-ring {
  0%   { box-shadow:0 0 0 0   rgba(74,222,128,.5); }
  70%  { box-shadow:0 0 0 7px rgba(74,222,128,0);  }
  100% { box-shadow:0 0 0 0   rgba(74,222,128,0);  }
}
@keyframes shimmer {
  0%   { background-position: -200% center; }
  100% { background-position:  200% center; }
}
@keyframes spin {
  to { transform:rotate(360deg); }
}

/* animate-on-load helpers */
.anim-1 { animation:fadeUp .5s cubic-bezier(.22,.68,0,1.2) both; }
.anim-2 { animation:fadeUp .5s .08s cubic-bezier(.22,.68,0,1.2) both; }
.anim-3 { animation:fadeUp .5s .16s cubic-bezier(.22,.68,0,1.2) both; }
.anim-4 { animation:fadeUp .5s .24s cubic-bezier(.22,.68,0,1.2) both; }
.anim-5 { animation:fadeUp .5s .32s cubic-bezier(.22,.68,0,1.2) both; }

/* ══════════════════════════════════════════════
   TOPBAR
   ══════════════════════════════════════════════ */
.topbar {
  position: sticky; top:0; z-index:999;
  min-height: 56px; padding: env(safe-area-inset-top, 0px) max(24px, env(safe-area-inset-right, 0px)) 0 max(24px, env(safe-area-inset-left, 0px));
  display: flex; align-items: center; justify-content: space-between; gap:12px;
  background: rgba(13,26,20,.88);
  backdrop-filter: blur(14px); -webkit-backdrop-filter:blur(14px);
  border-bottom: 1px solid var(--border);
  transition: background .35s, border-color .35s;
  animation: fadeIn .4s ease both;
}
[data-theme="light"] .topbar {
  background: rgba(245,247,245,.92);
}

.topbar-brand { display:flex; align-items:center; gap:10px; }
.topbar-logo {
  width:32px; height:32px; border-radius:9px;
  background: var(--forest);
  display:grid; place-items:center; color:var(--lime); flex:none;
  transition: transform .2s, box-shadow .2s;
}
.topbar-logo:active { transform:scale(.95); }
.topbar-logo svg { width:17px; height:17px; }
.topbar-name { font-size:14.5px; font-weight:700; letter-spacing:-.025em; color:var(--ink); }
.topbar-tag {
  padding:2px 9px; border-radius:5px;
  background:var(--lime-dim); border:1px solid rgba(216,238,155,.3);
  color:var(--lime); font-family:'JetBrains Mono',monospace;
  font-size:10px; font-weight:600;
}
[data-theme="light"] .topbar-tag {
  background:rgba(24,62,50,.08); border-color:rgba(24,62,50,.2);
  color:var(--forest);
}

.topbar-right { display:flex; align-items:center; gap:6px; min-width:0; }
.topbar-nav { display:flex; gap:4px; overflow-x:auto; -webkit-overflow-scrolling:touch; scrollbar-width:none; }
.topbar-nav::-webkit-scrollbar { display:none; }
.topbar-nav a {
  padding: 6px 11px; border-radius:7px; border:1px solid transparent;
  color: var(--ink2); font-size:13px; font-weight:500;
  white-space:nowrap; flex:none;
  transition: color .15s, background .15s, border-color .15s;
  position:relative; overflow:hidden;
}
.topbar-nav a::after {
  content:''; position:absolute; inset:0; opacity:0;
  background:radial-gradient(circle at center, rgba(216,238,155,.12), transparent 70%);
  transition:opacity .2s;
}
.topbar-nav a:active { transform:scale(.97); background:var(--surface2); }
.topbar-nav a.active {
  color:var(--ink); background:var(--lime-dim); border-color:rgba(216,238,155,.28);
}
[data-theme="light"] .topbar-nav a.active {
  background:rgba(24,62,50,.08); border-color:rgba(24,62,50,.2);
}

/* Theme toggle button */
.theme-btn {
  width:36px; height:36px; border-radius:8px;
  display:grid; place-items:center; cursor:pointer;
  border:1px solid var(--border2); background:var(--surface2);
  color:var(--ink2); transition:all .2s;
  user-select:none;
}
.theme-btn:active { transform:scale(.93); background:var(--surface3); }
.theme-btn svg { width:16px; height:16px; }

/* ══════════════════════════════════════════════
   PAGE WRAPPER
   ══════════════════════════════════════════════ */
.wrap { max-width:1100px; width:100%; min-width:0; margin:0 auto; padding:36px max(24px, env(safe-area-inset-right, 0px)) calc(72px + env(safe-area-inset-bottom, 0px)) max(24px, env(safe-area-inset-left, 0px)); }

/* ══════════════════════════════════════════════
   PAGE HEADER
   ══════════════════════════════════════════════ */
.page-head { margin-bottom:30px; }
.page-kicker {
  display:inline-flex; align-items:center; gap:7px;
  font-family:'JetBrains Mono',monospace; font-size:11px;
  color:var(--lime); margin-bottom:12px;
}
[data-theme="light"] .page-kicker { color:var(--forest-md); }
.kicker-dot {
  width:8px; height:8px; border-radius:50%; background:var(--ok);
  animation: pulse-ring 2.4s ease infinite;
}
[data-theme="light"] .kicker-dot { background:var(--forest-md); }
.page-head h1 {
  font-size:28px; font-weight:700; letter-spacing:-.03em; color:var(--ink);
  margin-bottom:10px;
  background: linear-gradient(120deg, var(--ink) 0%, var(--ink2) 100%);
  -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text;
}
[data-theme="light"] .page-head h1 {
  background: linear-gradient(120deg, var(--forest) 0%, var(--forest-lt) 100%);
  -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text;
}
.page-head p { font-size:13.5px; color:var(--ink2); line-height:1.65; max-width:600px; }
.page-actions { margin-top:18px; display:flex; gap:10px; flex-wrap:wrap; }

/* ══════════════════════════════════════════════
   BUTTONS
   ══════════════════════════════════════════════ */
.btn {
  display:inline-flex; align-items:center; gap:7px;
  padding:9px 18px; border-radius:8px; border:1px solid transparent;
  font-size:13px; font-weight:600; cursor:pointer;
  transition: all .18s cubic-bezier(.22,.68,0,1.2);
  position:relative; overflow:hidden;
}
.btn::before {
  content:''; position:absolute; inset:0; opacity:0;
  background:linear-gradient(to bottom,rgba(255,255,255,.1),transparent);
  transition:opacity .18s;
}
.btn:active { transform:translateY(1px) scale(.98); }

.btn-primary {
  background: var(--forest);
  color: var(--lime);
  box-shadow: 0 2px 10px rgba(24,62,50,.35);
}
.btn-ghost {
  background:var(--surface2); border-color:var(--border2); color:var(--ink);
}

/* ══════════════════════════════════════════════
   STATUS CARDS
   ══════════════════════════════════════════════ */
.status-grid {
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:14px; margin-bottom:28px;
}
.status-card {
  background:var(--surface); border:1px solid var(--border);
  border-radius:12px; padding:18px 20px;
  box-shadow:var(--shadow-sm);
  transition:border-color .2s, box-shadow .2s, transform .2s, background .35s;
  cursor:default; position:relative; overflow:hidden;
}
.status-card::before {
  content:''; position:absolute; top:0; left:0; right:0; height:2px;
  background:linear-gradient(90deg,var(--forest-md),var(--lime));
  opacity:0; transition:opacity .2s;
}

.sc-label {
  font-size:11px; font-weight:600; text-transform:uppercase; letter-spacing:.06em;
  color:var(--ink3); margin-bottom:12px;
  display:flex; align-items:center; justify-content:space-between;
}
.sc-val {
  font-size:17px; font-weight:700; letter-spacing:-.02em; color:var(--ink);
  margin-bottom:6px;
}
.sc-sub {
  font-family:'JetBrains Mono',monospace; font-size:11px; color:var(--ink2);
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
}

/* pill */
.pill {
  display:inline-flex; align-items:center; gap:5px;
  padding:2px 8px; border-radius:999px;
  font-family:'JetBrains Mono',monospace; font-size:10px; font-weight:600;
}
.pill::before { content:''; width:5px; height:5px; border-radius:50%; background:currentColor; }
.pill-ok   { background:var(--ok-lt);   color:var(--ok);   border:1px solid var(--ok-bd);   }
.pill-warn { background:var(--warn-lt); color:var(--warn); border:1px solid var(--warn-bd); }
.pill-err  { background:var(--err-lt);  color:var(--err);  border:1px solid var(--err-bd);  }

/* loading shimmer on pill-warn */
.pill-warn {
  background-image:linear-gradient(90deg,var(--warn-lt) 25%,rgba(250,204,21,.22) 50%,var(--warn-lt) 75%);
  background-size:200%;
  animation:shimmer 1.6s linear infinite;
}

/* ══════════════════════════════════════════════
   MAIN GRID
   ══════════════════════════════════════════════ */
.main-grid {
  display:grid;
  grid-template-columns:minmax(0,1fr) 300px;
  gap:18px; align-items:start;
}

/* ══════════════════════════════════════════════
   PANEL
   ══════════════════════════════════════════════ */
.panel {
  background:var(--surface); border:1px solid var(--border);
  border-radius:12px; overflow:hidden;
  box-shadow:var(--shadow-sm);
  transition:border-color .2s, background .35s;
}
.panel-head {
  padding:14px 20px; background:var(--surface2);
  border-bottom:1px solid var(--border);
  display:flex; align-items:center; justify-content:space-between;
  transition:background .35s;
}
.panel-head h2 { font-size:13.5px; font-weight:600; color:var(--ink); }
.panel-head span { font-size:12px; color:var(--ink2); }

/* ══════════════════════════════════════════════
   MODULE TABLE
   ══════════════════════════════════════════════ */
.mod-table { width:100%; border-collapse:collapse; }
.mod-table tr {
  border-bottom:1px solid var(--border);
  transition:background .15s;
}
.mod-table tr:last-child { border-bottom:none; }
.mod-table td { padding:14px 20px; vertical-align:middle; }
.mod-name { font-size:13.5px; font-weight:600; color:var(--ink); }
.mod-desc { font-size:12px; color:var(--ink2); margin-top:3px; line-height:1.45; }
.mod-path {
  font-family:'JetBrains Mono',monospace; font-size:11px;
  color:var(--lime); white-space:nowrap;
}
[data-theme="light"] .mod-path { color:var(--forest-md); }
.mod-link {
  display:inline-flex; align-items:center; gap:5px;
  padding:6px 12px; min-height:34px; border-radius:7px; border:1px solid var(--border2);
  font-size:12px; font-weight:500; color:var(--ink2);
  transition: all .18s cubic-bezier(.22,.68,0,1.2);
  white-space:nowrap;
}
.mod-link:active { transform:scale(.97); background:var(--lime-dim); }
.mod-link svg { width:12px; height:12px; flex:none; }

/* ══════════════════════════════════════════════
   QUICK LINKS SIDEBAR
   ══════════════════════════════════════════════ */
.quick-links { display:flex; flex-direction:column; }
.ql-item {
  display:flex; align-items:center; justify-content:space-between; gap:10px;
  padding:13px 18px; border-bottom:1px solid var(--border);
  transition:background .15s, padding-left .18s;
  cursor:pointer;
}
.ql-item:active { background:var(--surface2); }
.ql-item:last-child { border-bottom:none; }
.ql-label { font-size:13px; font-weight:500; color:var(--ink); }
.ql-sub   { font-size:11px; color:var(--ink2); margin-top:2px; }
.ql-badge {
  font-family:'JetBrains Mono',monospace; font-size:10px;
  padding:2px 7px; border-radius:5px;
  background:var(--surface2); border:1px solid var(--border2);
  color:var(--ink2); white-space:nowrap; flex:none;
  transition:background .15s;
}

/* ══════════════════════════════════════════════
   INFO NOTE FOOTER
   ══════════════════════════════════════════════ */
.info-note {
  margin-top:18px; padding:15px 20px; border-radius:12px;
  background:var(--lime-dim); border:1px solid rgba(216,238,155,.2);
  font-size:12.5px; color:var(--ink2); line-height:1.65;
}
[data-theme="light"] .info-note {
  background:rgba(24,62,50,.06); border-color:rgba(24,62,50,.18);
}
.info-note strong { color:var(--lime); }
[data-theme="light"] .info-note strong { color:var(--forest); }

/* ══════════════════════════════════════════════
   SCROLL-REVEAL (via IntersectionObserver)
   ══════════════════════════════════════════════ */
.reveal {
  opacity:0; transform:translateY(20px);
  transition:opacity .5s cubic-bezier(.22,.68,0,1.2),
              transform .5s cubic-bezier(.22,.68,0,1.2);
}
.reveal.visible { opacity:1; transform:translateY(0); }

/* ══════════════════════════════════════════════
   DARK-MODE SWAGGER / REDOC OVERRIDES
   ══════════════════════════════════════════════ */
.swagger-ui .topbar{display:none!important;}
.swagger-ui{font-family:'DM Sans',-apple-system,sans-serif!important;color:var(--ink)!important;}
.swagger-ui .wrapper{max-width:1100px;padding:0 24px;}
.swagger-ui .info{
  margin:22px 0 16px;padding:20px 24px;
  background:var(--surface);border:1px solid var(--border);border-radius:12px;
}
.swagger-ui .info .title{color:var(--ink)!important;font-weight:700!important;letter-spacing:-.02em;}
.swagger-ui .info .title small{background:var(--surface2)!important;border:1px solid var(--border2);color:var(--lime)!important;}
.swagger-ui .info .title small.version-stamp{background:var(--lime-dim)!important;border-color:rgba(216,238,155,.35);color:var(--lime-dk)!important;}
.swagger-ui .info p,.swagger-ui .info li,.swagger-ui .opblock-description-wrapper p,
.swagger-ui .parameter__name,.swagger-ui .parameter__type,
.swagger-ui table thead tr th,.swagger-ui table thead tr td,
.swagger-ui .response-col_status,.swagger-ui .response-col_description,
.swagger-ui .model-title,.swagger-ui .model{color:var(--ink2)!important;}
.swagger-ui .scheme-container{
  background:var(--surface)!important;border:1px solid var(--border);border-radius:12px;
  box-shadow:none!important;margin:0 auto 16px;max-width:1052px;padding:12px 20px!important;
}
.swagger-ui .btn.authorize{
  background:var(--forest)!important;border-color:var(--forest)!important;
  color:var(--lime)!important;border-radius:8px!important;font-weight:600!important;
}
.swagger-ui .btn.authorize svg{fill:var(--lime)!important;}
.swagger-ui .filter-container{margin:0 0 14px!important;padding:0!important;}
.swagger-ui .filter-container .operation-filter-input{
  background:var(--surface)!important;border:1px solid var(--border2)!important;
  border-radius:8px!important;color:var(--ink)!important;padding:9px 13px!important;margin:0!important;
}
.swagger-ui .opblock-tag-section{
  background:var(--surface);border:1px solid var(--border);border-radius:12px;
  margin-bottom:10px;padding:2px 14px;
}
.swagger-ui .opblock-tag{border-bottom:0!important;color:var(--ink)!important;font-family:'DM Sans',sans-serif!important;}
.swagger-ui .opblock-tag small{color:var(--ink2)!important;}
.swagger-ui .opblock-tag svg{fill:var(--ink2)!important;}
.swagger-ui .opblock{border-radius:8px!important;box-shadow:none!important;}
.swagger-ui .opblock .opblock-summary-path{font-family:'JetBrains Mono',monospace!important;font-size:12.5px!important;color:var(--ink)!important;}
.swagger-ui .opblock .opblock-summary-description{color:var(--ink)!important;}
.swagger-ui .opblock.opblock-get{background:rgba(74,222,128,.06)!important;border-color:rgba(74,222,128,.25)!important;}
.swagger-ui .opblock.opblock-get .opblock-summary-method{background:#15803d!important;}
.swagger-ui .opblock.opblock-post{background:rgba(216,238,155,.06)!important;border-color:rgba(216,238,155,.25)!important;}
.swagger-ui .opblock.opblock-post .opblock-summary-method{background:#2e6b55!important;}
.swagger-ui .opblock.opblock-put,.swagger-ui .opblock.opblock-patch{background:rgba(250,204,21,.06)!important;border-color:rgba(250,204,21,.25)!important;}
.swagger-ui .opblock.opblock-put .opblock-summary-method,.swagger-ui .opblock.opblock-patch .opblock-summary-method{background:#b45309!important;}
.swagger-ui .opblock.opblock-delete{background:rgba(248,113,113,.06)!important;border-color:rgba(248,113,113,.25)!important;}
.swagger-ui .opblock.opblock-delete .opblock-summary-method{background:#dc2626!important;}
.swagger-ui .opblock-section-header{background:var(--surface2)!important;box-shadow:none!important;}
.swagger-ui .opblock-section-header h4{color:var(--ink)!important;}
.swagger-ui .btn,.swagger-ui select,.swagger-ui input[type=text],.swagger-ui input[type=password],.swagger-ui textarea{
  background:var(--bg)!important;color:var(--ink)!important;border-color:var(--border2)!important;
}
.swagger-ui .btn.execute{background:var(--forest-md)!important;border-color:var(--forest-md)!important;color:var(--lime)!important;}
.swagger-ui .dialog-ux .modal-ux{background:var(--surface)!important;border:1px solid var(--border2)!important;color:var(--ink)!important;}
.swagger-ui .dialog-ux .modal-ux-header h3,.swagger-ui .dialog-ux .modal-ux-content p,.swagger-ui .dialog-ux .modal-ux-content label{color:var(--ink)!important;}
.swagger-ui section.models{background:var(--surface)!important;border:1px solid var(--border)!important;border-radius:12px!important;}
.swagger-ui section.models h4{color:var(--ink)!important;}
redoc{display:block;background:#ffffff;color:#1f2937;}

/* ══════════════════════════════════════════════
   LIVE MQTT TELEMETRY PANEL (ADMIN)
   ══════════════════════════════════════════════ */
.mqtt-panel { margin-bottom:22px; }
.mqtt-head-actions { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.btn-sm {
  padding:7px 12px; min-height:34px; border-radius:7px; font-size:12px; font-weight:600;
  border:1px solid var(--border2); background:var(--surface); color:var(--ink2);
  cursor:pointer; transition:all .16s; white-space:nowrap;
}
.btn-sm:active { transform:scale(.96); opacity:.9; }
.mqtt-login-box {
  padding:20px; display:flex; flex-wrap:wrap; align-items:flex-end; gap:12px;
}
.mqtt-field { display:flex; flex-direction:column; gap:5px; min-width:0; flex:1 1 210px; }
.mqtt-field label { font-size:11px; font-weight:600; color:var(--ink2); text-transform:uppercase; letter-spacing:.05em; }
.mqtt-field input {
  width:100%; min-width:0; min-height:42px;
  padding:9px 12px; border-radius:8px; border:1px solid var(--border2);
  background:var(--bg); color:var(--ink); font-size:13px; outline:none;
}
.mqtt-field input:focus { border-color:var(--lime); }
[data-theme="light"] .mqtt-field input:focus { border-color:var(--forest); }
.mqtt-err {
  width:100%; padding:9px 12px; border-radius:8px; font-size:12px;
  background:var(--err-lt); color:var(--err); border:1px solid var(--err-bd);
}
.mqtt-body { padding:18px 20px; display:flex; flex-direction:column; gap:16px; min-width:0; }
.mqtt-devices { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr)); gap:12px; }
.mqtt-dev-card {
  background:var(--surface2); border:1px solid var(--border); border-radius:10px; padding:14px 16px;
}
.mqtt-dev-top { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:10px; flex-wrap:wrap; }
.mqtt-dev-title { font-size:13.5px; font-weight:700; color:var(--ink); }
.mqtt-dev-badges { display:flex; align-items:center; gap:6px; flex-wrap:wrap; }
.mqtt-dev-kv {
  display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px 12px;
  font-size:12px; color:var(--ink2);
}
.mqtt-dev-kv strong { display:block; color:var(--ink); font-family:'JetBrains Mono',monospace; font-size:11.5px; margin-top:2px; }
.mqtt-sub-note { display:block; margin-top:2px; font-size:10.5px; color:var(--ink3); font-family:'DM Sans',sans-serif; }
.mqtt-signal-note {
  background:var(--bg-alt); border:1px solid var(--border); border-radius:10px;
  padding:12px 14px; font-size:11.5px; line-height:1.55; color:var(--ink2);
}
.mqtt-signal-note-title { font-weight:700; color:var(--ink); margin-bottom:6px; font-size:12px; }
.mqtt-signal-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr)); gap:8px 14px; }
.mqtt-signal-item strong { color:var(--ink); }
.mqtt-table-wrap { width:100%; max-width:100%; overflow-x:auto; -webkit-overflow-scrolling:touch; overscroll-behavior-x:contain; border:1px solid var(--border); border-radius:10px; }
.mqtt-table { width:100%; border-collapse:collapse; font-size:12px; }
.mqtt-table th {
  text-align:left; padding:10px 12px; background:var(--surface2); color:var(--ink3);
  font-size:10.5px; text-transform:uppercase; letter-spacing:.05em; border-bottom:1px solid var(--border);
  white-space:nowrap;
}
.mqtt-table td {
  padding:9px 12px; border-bottom:1px solid var(--border); color:var(--ink2);
  font-family:'JetBrains Mono',monospace; font-size:11.5px; white-space:nowrap;
}
.mqtt-table tbody tr { cursor:pointer; transition:background .12s; }
.mqtt-table tbody tr.is-selected td { background:var(--lime-dim); color:var(--ink); }
[data-theme="light"] .mqtt-table tbody tr.is-selected td { background:rgba(24,62,50,.06); color:var(--ink); }
.mqtt-table tbody tr:last-child td { border-bottom:none; }
.mqtt-json-wrap {
  background:var(--bg-alt); border:1px solid var(--border); border-radius:10px; padding:12px 14px;
}
.mqtt-json-head {
  display:flex; align-items:center; justify-content:space-between; gap:8px;
  font-size:11.5px; color:var(--ink2); margin-bottom:8px;
}
.mqtt-json-pre {
  margin:0; font-family:'JetBrains Mono',monospace; font-size:11.5px; line-height:1.55;
  color:var(--lime); overflow-x:auto; white-space:pre-wrap; word-break:break-word;
}
[data-theme="light"] .mqtt-json-pre { color:var(--forest); }

/* ══════════════════════════════════════════════
   RESPONSIVE
   ══════════════════════════════════════════════ */
@media(hover:hover) and (pointer:fine){
  .topbar-logo:hover{transform:scale(1.08);box-shadow:var(--shadow-sm);}
  .topbar-nav a:hover{color:var(--ink);background:var(--surface2);}
  .topbar-nav a:hover::after{opacity:1;}
  .theme-btn:hover{color:var(--ink);background:var(--surface3);transform:rotate(20deg);}
  .btn:hover::before{opacity:1;}
  .btn-primary:hover{background:var(--forest-md);box-shadow:0 4px 18px rgba(24,62,50,.5);transform:translateY(-1px);}
  .btn-ghost:hover{background:var(--surface3);border-color:var(--border2);transform:translateY(-1px);}
  .status-card:hover{border-color:var(--border2);box-shadow:var(--shadow-md);transform:translateY(-2px);}
  .status-card:hover::before{opacity:1;}
  .mod-table tr:hover td{background:rgba(216,238,155,.04);}
  [data-theme="light"] .mod-table tr:hover td{background:rgba(24,62,50,.04);}
  .mod-link:hover{color:var(--lime);border-color:var(--forest-md);background:var(--lime-dim);transform:translateX(3px);}
  [data-theme="light"] .mod-link:hover{color:var(--forest);border-color:var(--forest);background:rgba(24,62,50,.07);transform:translateX(3px);}
  .ql-item:hover{background:var(--surface2);padding-left:22px;}
  .ql-item:hover .ql-badge{background:var(--lime-dim);border-color:rgba(216,238,155,.3);color:var(--lime);}
  [data-theme="light"] .ql-item:hover .ql-badge{background:rgba(24,62,50,.08);border-color:var(--forest-md);color:var(--forest);}
  .btn-sm:hover{color:var(--lime);border-color:var(--forest-md);background:var(--lime-dim);}
  [data-theme="light"] .btn-sm:hover{color:var(--forest);border-color:var(--forest);background:rgba(24,62,50,.08);}
  .mqtt-table tbody tr:hover td{background:var(--lime-dim);color:var(--ink);}
  [data-theme="light"] .mqtt-table tbody tr:hover td{background:rgba(24,62,50,.06);color:var(--ink);}
}

@media(max-width:900px){
  .status-grid{grid-template-columns:repeat(2,minmax(0,1fr));}
  .main-grid{grid-template-columns:1fr;}
}
@media(max-width:680px){
  .topbar{height:auto;padding:calc(10px + env(safe-area-inset-top,0px)) max(14px,env(safe-area-inset-right,0px)) 10px max(14px,env(safe-area-inset-left,0px));flex-wrap:wrap;gap:8px;}
  .topbar-brand{width:100%;justify-content:space-between;}
  .topbar-right{width:100%;justify-content:space-between;}
  .topbar-nav{flex:1;min-width:0;}
  .topbar-nav a{font-size:12px;padding:6px 9px;}
  .wrap{padding:22px max(14px,env(safe-area-inset-right,0px)) calc(48px + env(safe-area-inset-bottom,0px)) max(14px,env(safe-area-inset-left,0px));}
  .page-head h1{font-size:22px;}
  .page-actions .btn{white-space:nowrap;padding:9px 14px;font-size:12.5px;}
  .panel-head{padding:13px 15px;flex-wrap:wrap;gap:8px;}
  .mqtt-login-box{padding:15px;flex-direction:column;align-items:stretch;}
  .mqtt-field{flex:1 1 auto;width:100%;}
  .mqtt-login-box .btn{width:100%;justify-content:center;min-height:44px;}
  .mqtt-body{padding:14px;}
  .mqtt-json-head{flex-wrap:wrap;}
  .mod-table,.mod-table tbody{display:block;width:100%;}
  .mod-table tr{display:grid;grid-template-columns:1fr auto;gap:8px 10px;padding:13px 15px;align-items:center;}
  .mod-table td{display:block;padding:0;min-width:0;}
  .mod-table td:first-child{grid-column:1 / -1;}
  .mod-table td:last-child{text-align:right!important;}
  .swagger-ui .wrapper{padding:0 12px!important;}
  .swagger-ui .info{padding:16px!important;margin:14px 0!important;}
  .swagger-ui .scheme-container{padding:12px 14px!important;}
  .swagger-ui .opblock .opblock-summary{flex-wrap:wrap;gap:6px;}
}
@media(max-width:460px){
  .status-grid{grid-template-columns:1fr;}
  .topbar-tag{display:none;}
  .page-actions .btn{flex:1 1 auto;justify-content:center;min-height:42px;}
  .ql-item{padding:12px 14px;}
}
"""

# ─── SVG icons ────────────────────────────────────────────────────────────────
_ICO_CODE = (
    # Navigation arrow rotate 45° → northeast, sama dengan frontend PM-TRAVEL
    '<svg viewBox="0 0 24 24" fill="none">'
    '<g transform="rotate(45 12 12)">'
    '<polygon points="12,2 22,22 12,17 2,22" fill="currentColor"/>'
    '<line x1="12" y1="2" x2="12" y2="17" stroke="#183e32" stroke-width="1.6" stroke-linecap="round"/>'
    '</g>'
    '</svg>'
)
_ICO_EXT = (
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"'
    ' stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M14 4h2v2m0-2-6 6M8 4H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-3"/></svg>'
)
_ICO_SUN = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"'
    ' stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42'
    'M2 12h2M20 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/></svg>'
)
_ICO_MOON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"'
    ' stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>'
)
_ICO_ARR = (
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"'
    ' stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M4 10h12m-5-5 5 5-5 5"/></svg>'
)


def _topbar(active: str) -> str:
    portal_home = _portal_home()
    links = [
        (portal_home,     "Overview",    "portal"),
        ("/docs",         "Swagger UI",  "docs"),
        ("/redoc",        "ReDoc",       "redoc"),
        ("/openapi.json", "OpenAPI JSON","openapi"),
    ]
    nav = "".join(
        f'<a class="{"active" if key == active else ""}" href="{href}">{label}</a>'
        for href, label, key in links
    )
    return f"""
<header class="topbar">
  <div class="topbar-brand">
    <a class="topbar-logo" href="{portal_home}" aria-label="Overview Backend NEXUS">{_ICO_CODE}</a>
    <span class="topbar-name">NEXUS</span>
    <span class="topbar-tag">Backend · :8001</span>
  </div>
  <div class="topbar-right">
    <nav class="topbar-nav" aria-label="Navigasi portal backend">{nav}</nav>
    <button class="theme-btn" id="theme-toggle" aria-label="Toggle tema" title="Ganti tema">
      <span id="theme-icon">{_ICO_SUN}</span>
    </button>
  </div>
</header>"""


def _inject_chrome(html_str: str, active: str) -> str:
    """Inject dark stylesheet + topbar + theme toggle ke Swagger/ReDoc HTML."""
    head = (
        '<link rel="preconnect" href="https://fonts.googleapis.com" />'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />'
        f'<link rel="stylesheet" href="/backend-ui.css?v={CSS_VERSION}" />'
    )
    if "viewport-fit=cover" not in html_str:
        html_str = html_str.replace(
            'content="width=device-width, initial-scale=1"',
            'content="width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content"',
        )
    theme_script = """<script>
(function(){
  var t=localStorage.getItem('pmtravel-theme')||'dark';
  if(t==='light') document.documentElement.setAttribute('data-theme','light');
})();
</script>"""
    html_str = html_str.replace("</head>", f"{theme_script}{head}</head>", 1)
    topbar_and_toggle = _topbar(active) + """<script>
(function(){
  var btn=document.getElementById('theme-toggle');
  var icon=document.getElementById('theme-icon');
  var SUN=""" + json.dumps(_ICO_SUN) + """;
  var MOON=""" + json.dumps(_ICO_MOON) + """;
  function apply(t){
    if(t==='light'){document.documentElement.setAttribute('data-theme','light');icon.innerHTML=MOON;}
    else{document.documentElement.removeAttribute('data-theme');icon.innerHTML=SUN;}
    localStorage.setItem('pmtravel-theme',t);
  }
  apply(localStorage.getItem('pmtravel-theme')||'dark');
  btn.addEventListener('click',function(){
    var cur=document.documentElement.getAttribute('data-theme')==='light'?'light':'dark';
    apply(cur==='light'?'dark':'light');
  });
})();
</script>"""
    return html_str.replace("<body>", f"<body>{topbar_and_toggle}", 1)


def _portal_html(title: str, version: str, tags: list[dict]) -> str:
    """Render halaman / — Admin Portal dark/light dengan motion."""

    # Module rows
    rows = []
    for tag in tags:
        name = tag["name"]
        path, default_desc = TAG_META.get(name, ("/api/*", tag.get("description", "")))
        desc = tag.get("description") or default_desc
        anchor = quote(name.replace(" ", "_"))
        rows.append(
            f'<tr>'
            f'  <td>'
            f'    <div class="mod-name">{escape(name)}</div>'
            f'    <div class="mod-desc">{escape(desc)}</div>'
            f'  </td>'
            f'  <td><span class="mod-path mono">{escape(path)}</span></td>'
            f'  <td style="text-align:right">'
            f'    <a class="mod-link" href="/docs#operations-tag-{anchor}">{_ICO_EXT} Swagger</a>'
            f'  </td>'
            f'</tr>'
        )
    module_rows = "".join(rows)
    n_modules = len(tags)

    # Quick links
    quick = [
        ("/docs",         "Swagger UI",    "Uji endpoint interaktif",    "GET /docs"),
        ("/redoc",        "ReDoc",         "Dokumentasi referensi",      "GET /redoc"),
        ("/health",       "Health Check",  "Liveness probe API",         "GET /health"),
        ("/health/db",    "Database Check","Koneksi PostgreSQL/PostGIS",  "GET /health/db"),
        ("/openapi.json", "OpenAPI JSON",  "Skema kontrak API lengkap",  "GET /openapi.json"),
    ]
    ql_items = "".join(
        f'<a class="ql-item" href="{href}">'
        f'  <div><div class="ql-label">{label}</div><div class="ql-sub">{sub}</div></div>'
        f'  <span class="ql-badge">{badge}</span>'
        f'</a>'
        for href, label, sub, badge in quick
    )

    return f"""<!doctype html>
<html lang="id">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover, interactive-widget=resizes-content" />
    <meta name="theme-color" content="#0d1a14" />
    <link rel="icon" type="image/svg+xml" href="/pm-travel.svg" />
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link rel="stylesheet" href="/backend-ui.css?v={CSS_VERSION}" />
    <title>NEXUS Backend · Admin Portal</title>
    <script>
      (function(){{
        var t=localStorage.getItem('pmtravel-theme')||'dark';
        if(t==='light') document.documentElement.setAttribute('data-theme','light');
      }})();
    </script>
  </head>
  <body>
    {_topbar("portal")}

    <main class="wrap">

      <!-- Page header -->
      <div class="page-head anim-1">
        <div class="page-kicker">
          <span class="kicker-dot" aria-hidden="true"></span>
          <span>NEXUS BACKEND · v{escape(version)} · OAS 3.1</span>
        </div>
        <h1>Backend API — Admin Portal</h1>
        <p>
          Layanan REST API NEXUS untuk operasional armada koridor
          Tanjung Karang &rarr; Hajimena &rarr; Kotabumi.
          Gunakan Swagger UI untuk menguji endpoint. Autentikasi via JWT Bearer dari
          <code class="mono">/api/auth/login</code>.
        </p>
        <div class="page-actions">
          <a class="btn btn-primary" href="/docs">{_ICO_EXT}&nbsp;Swagger UI</a>
          <a class="btn btn-ghost" href="/redoc">ReDoc Reference</a>
          {('<a class="btn btn-ghost" href="/">Buka Web NEXUS</a>' if _portal_home() != '/' else '')}
        </div>
      </div>

      <!-- Status cards -->
      <div class="status-grid" role="region" aria-label="Status Layanan">
        <div class="status-card anim-2">
          <div class="sc-label">
            <span>API Service</span>
            <span id="api-pill" class="pill pill-warn">Checking</span>
          </div>
          <div id="api-latency" class="sc-val">— ms</div>
          <div class="sc-sub">FastAPI · Uvicorn · :8001</div>
        </div>
        <div class="status-card anim-3">
          <div class="sc-label">
            <span>Database</span>
            <span id="db-pill" class="pill pill-warn">Checking</span>
          </div>
          <div id="db-name" class="sc-val">—</div>
          <div id="db-sub" class="sc-sub">PostgreSQL / PostGIS</div>
        </div>
        <div class="status-card anim-4">
          <div class="sc-label">
            <span>Autentikasi</span>
            <span class="pill pill-ok">JWT HS256</span>
          </div>
          <div class="sc-val">Bearer Token</div>
          <div class="sc-sub">TTL 30 menit · UTC</div>
        </div>
        <div class="status-card anim-5">
          <div class="sc-label">
            <span>Cakupan API</span>
            <span class="pill pill-ok">OAS 3.1</span>
          </div>
          <div class="sc-val">{n_modules} Modul</div>
          <div class="sc-sub">Jarak dalam meter · WGS84</div>
        </div>
      </div>

      <!-- Live MQTT Monitor (Admin Only) -->
      <section class="panel mqtt-panel reveal" aria-label="Live Telemetry Stream MQTT">
        <div class="panel-head">
          <div>
            <h2>Live Telemetry Stream (MQTT)</h2>
            <span id="mqtt-subtitle">Pantau paket GPS &amp; payload mentah perangkat langsung di portal backend</span>
          </div>
          <div class="mqtt-head-actions">
            <span id="mqtt-conn-pill" class="pill pill-warn">Login Admin</span>
            <button id="mqtt-pause-btn" type="button" class="btn-sm" style="display:none">Jeda</button>
            <button id="mqtt-refresh-btn" type="button" class="btn-sm" style="display:none">Muat Ulang</button>
            <button id="mqtt-logout-btn" type="button" class="btn-sm" style="display:none">Keluar Admin</button>
          </div>
        </div>

        <form id="mqtt-login-form" class="mqtt-login-box">
          <div class="mqtt-field">
            <label for="mqtt-admin-email">Email Administrator</label>
            <input id="mqtt-admin-email" type="email" inputmode="email" enterkeyhint="next" autocapitalize="none" autocorrect="off" spellcheck="false" placeholder="admin1@nexus-track.id" required />
          </div>
          <div class="mqtt-field">
            <label for="mqtt-admin-pass">Kata Sandi</label>
            <input id="mqtt-admin-pass" type="password" enterkeyhint="go" placeholder="Masukkan kata sandi admin" required />
          </div>
          <button type="submit" class="btn btn-primary">Buka Monitor Live MQTT</button>
          <div id="mqtt-login-err" class="mqtt-err" style="display:none"></div>
        </form>

        <div id="mqtt-stream-body" class="mqtt-body" style="display:none">
          <div id="mqtt-devices-grid" class="mqtt-devices"></div>
          <div class="mqtt-signal-note">
            <div class="mqtt-signal-note-title">Patokan Indikator Sinyal &amp; Laju Data SIM800L (Tanpa Ubah Firmware)</div>
            <div class="mqtt-signal-grid">
              <div class="mqtt-signal-item"><strong>Sinyal GPS (Satelit &amp; HDOP):</strong> <span class="mono">Bagus</span> (&ge;8 satelit &amp; HDOP &le;1.5) &middot; <span class="mono">Sedang</span> (5&ndash;7 satelit &amp; HDOP &le;2.5) &middot; <span class="mono">Lemah</span> (&lt;5 satelit / HDOP &gt;2.5 / No Fix).</div>
              <div class="mqtt-signal-item"><strong>Sinyal Kirim SIM800 (Lag):</strong> <span class="mono">Bagus</span> (lag &le;3 dtk) &middot; <span class="mono">Sedang</span> (4&ndash;15 dtk) &middot; <span class="mono">Lemah</span> (&gt;15 dtk / offline &gt;60 dtk).</div>
              <div class="mqtt-signal-item"><strong>Laju Masuk SIM800 (kbps):</strong> dihitung dari ukuran payload JSON telemetri aktual per detik (SIM800L 2G GPRS normal ~0.15&ndash;0.35 kbps untuk interval 10 dtk).</div>
            </div>
          </div>
          <div class="mqtt-table-wrap">
            <table class="mqtt-table">
              <thead>
                <tr>
                  <th>Terima (WIB)</th>
                  <th>Observed GPS (WIB)</th>
                  <th>Device</th>
                  <th>Boot / Seq</th>
                  <th>Koordinat</th>
                  <th>Speed</th>
                  <th>Sat / HDOP</th>
                  <th>Lag / Sinyal</th>
                  <th>Trip</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody id="mqtt-msg-rows"></tbody>
            </table>
          </div>
          <div class="mqtt-json-wrap">
            <div class="mqtt-json-head">
              <span>Payload JSON Mentah MQTT (<code id="mqtt-json-msg-id" class="mono">—</code>)</span>
              <span id="mqtt-broker-info" class="mono">Broker: —</span>
            </div>
            <pre id="mqtt-json-pre" class="mqtt-json-pre">Menunggu data telemetri...</pre>
          </div>
        </div>
      </section>

      <!-- Main grid -->
      <div class="main-grid">

        <!-- Module directory -->
        <div class="panel reveal">
          <div class="panel-head">
            <h2>Direktori Endpoint API</h2>
            <span>{n_modules} kelompok endpoint</span>
          </div>
          <table class="mod-table">
            <tbody>{module_rows}</tbody>
          </table>
        </div>

        <!-- Quick links sidebar -->
        <div class="panel reveal" style="transition-delay:.08s">
          <div class="panel-head">
            <h2>Akses Cepat</h2>
          </div>
          <div class="quick-links">{ql_items}</div>
        </div>

      </div>

      <!-- Footer note -->
      <div class="info-note reveal" style="transition-delay:.16s">
        <strong>Catatan Admin:</strong>
        Waktu exchange API berzona UTC (tabel monitor di atas dikonversi ke <strong>WIB</strong>).
        Jarak GPS adalah garis lurus dalam <strong>meter</strong>.
        ETA menggunakan model ML (<code class="mono">PM_14/PM_15</code>) dengan guardrail &amp; fallback koridor Lampung.
        Data live GPS mentah hanya terbuka setelah autentikasi akun <strong>admin</strong>.
      </div>
    </main>

    <script>
      /* ── Theme toggle ── */
      (function(){{
        var btn  = document.getElementById('theme-toggle');
        var icon = document.getElementById('theme-icon');
        var SUN  = {repr(_ICO_SUN)};
        var MOON = {repr(_ICO_MOON)};
        function apply(t){{
          if(t==='light'){{document.documentElement.setAttribute('data-theme','light');icon.innerHTML=MOON;}}
          else{{document.documentElement.removeAttribute('data-theme');icon.innerHTML=SUN;}}
          localStorage.setItem('pmtravel-theme',t);
        }}
        apply(localStorage.getItem('pmtravel-theme')||'dark');
        btn.addEventListener('click',function(){{
          var cur=document.documentElement.getAttribute('data-theme')==='light'?'light':'dark';
          apply(cur==='light'?'dark':'light');
        }});
      }})();

      /* ── Health fetch ── */
      (async function checkHealth(){{
        var apiPill    = document.getElementById('api-pill');
        var apiLatency = document.getElementById('api-latency');
        var dbPill     = document.getElementById('db-pill');
        var dbName     = document.getElementById('db-name');
        var dbSub      = document.getElementById('db-sub');

        var t0 = performance.now();
        try {{
          var r = await fetch('/health');
          var ms = Math.max(1, Math.round(performance.now() - t0));
          if (r.ok) {{
            apiPill.className = 'pill pill-ok';
            apiPill.textContent = 'Online';
            apiLatency.textContent = ms + ' ms';
          }} else throw new Error('HTTP ' + r.status);
        }} catch(_) {{
          apiPill.className = 'pill pill-err';
          apiPill.textContent = 'Offline';
          apiLatency.textContent = '—';
        }}

        try {{
          var r2 = await fetch('/health/db');
          var d  = await r2.json();
          if (r2.ok && d.status === 'ok') {{
            dbPill.className = 'pill pill-ok';
            dbPill.textContent = 'Connected';
            dbName.textContent = d.database;
            dbSub.textContent  = 'Role: ' + d.user + ' · PostGIS ' + String(d.postgis).split(' ')[0];
          }} else throw new Error(d.detail || 'Unavailable');
        }} catch(_) {{
          dbPill.className = 'pill pill-err';
          dbPill.textContent = 'Offline';
          dbName.textContent = 'Unavailable';
          dbSub.textContent  = 'Periksa /health/db';
        }}
      }})();

      /* ── Live MQTT Monitor (Admin) ── */
      (function initMqttMonitor(){{
        var TOKEN_KEY = 'pmtravel-admin-jwt';
        var form = document.getElementById('mqtt-login-form');
        var errBox = document.getElementById('mqtt-login-err');
        var bodyBox = document.getElementById('mqtt-stream-body');
        var devGrid = document.getElementById('mqtt-devices-grid');
        var tbody = document.getElementById('mqtt-msg-rows');
        var jsonPre = document.getElementById('mqtt-json-pre');
        var jsonMsgId = document.getElementById('mqtt-json-msg-id');
        var brokerInfo = document.getElementById('mqtt-broker-info');
        var connPill = document.getElementById('mqtt-conn-pill');
        var subTitle = document.getElementById('mqtt-subtitle');
        var pauseBtn = document.getElementById('mqtt-pause-btn');
        var refreshBtn = document.getElementById('mqtt-refresh-btn');
        var logoutBtn = document.getElementById('mqtt-logout-btn');

        var paused = false;
        var selectedMsgId = null;
        var pollTimer = null;

        function esc(v){{
          return String(v == null ? '' : v)
            .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
            .replace(/"/g,'&quot;').replace(/'/g,'&#39;');
        }}
        function fmtWIB(isoStr){{
          if(!isoStr) return '—';
          var d = new Date(isoStr);
          if(isNaN(d.getTime())) return '—';
          return d.toLocaleTimeString('id-ID', {{ timeZone:'Asia/Jakarta', hour12:false }}) + ' (' +
                 d.toLocaleDateString('id-ID', {{ timeZone:'Asia/Jakarta', day:'2-digit', month:'2-digit' }}) + ')';
        }}
        function setAuthedUI(authed){{
          form.style.display = authed ? 'none' : 'flex';
          bodyBox.style.display = authed ? 'flex' : 'none';
          pauseBtn.style.display = authed ? 'inline-block' : 'none';
          refreshBtn.style.display = authed ? 'inline-block' : 'none';
          logoutBtn.style.display = authed ? 'inline-block' : 'none';
          if(!authed){{
            connPill.className = 'pill pill-warn';
            connPill.textContent = 'Login Admin';
            subTitle.textContent = 'Pantau paket GPS & payload mentah perangkat langsung di portal backend';
          }}
        }}
        function showError(msg){{
          errBox.textContent = msg;
          errBox.style.display = msg ? 'block' : 'none';
        }}
        function stopPolling(){{
          if(pollTimer){{ clearInterval(pollTimer); pollTimer = null; }}
        }}
        function calcLagSec(receivedIso, observedIso){{
          if(!receivedIso || !observedIso) return null;
          var r = new Date(receivedIso).getTime();
          var o = new Date(observedIso).getTime();
          if(isNaN(r) || isNaN(o)) return null;
          return Math.max(0, (r - o) / 1000);
        }}
        function classifyGpsSignal(gpsValid, sats, hdop){{
          if(!gpsValid || sats == null || Number(sats) < 5 || (hdop != null && Number(hdop) > 2.5)){{
            return {{ label: 'Lemah', cls: 'pill-err' }};
          }}
          if(Number(sats) >= 8 && (hdop == null || Number(hdop) <= 1.5)){{
            return {{ label: 'Bagus', cls: 'pill-ok' }};
          }}
          return {{ label: 'Sedang', cls: 'pill-warn' }};
        }}
        function formatAgeText(ageSec){{
          if(ageSec == null) return '—';
          if(ageSec < 60) return ageSec + ' dtk';
          if(ageSec < 3600) return Math.floor(ageSec / 60) + ' mnt';
          if(ageSec < 86400) return Math.floor(ageSec / 3600) + ' jam';
          return Math.floor(ageSec / 86400) + ' hari';
        }}
        function classifySim800Link(lagSec, ageSec){{
          if(ageSec == null) return {{ label: 'Belum Ada', cls: 'pill-warn', text: 'Belum ada data' }};
          if(ageSec > 60){{
            return {{
              label: 'Lemah / Offline',
              cls: 'pill-err',
              text: 'Idle ' + formatAgeText(ageSec) + (lagSec != null ? ' · Lag akhir ' + lagSec.toFixed(1) + ' dtk' : '')
            }};
          }}
          if(lagSec == null) return {{ label: 'Sedang', cls: 'pill-warn', text: 'Masuk tanpa waktu GPS' }};
          if(lagSec <= 3) return {{ label: 'Bagus', cls: 'pill-ok', text: 'Lag ' + lagSec.toFixed(1) + ' dtk' }};
          if(lagSec <= 15) return {{ label: 'Sedang', cls: 'pill-warn', text: 'Lag ' + lagSec.toFixed(1) + ' dtk' }};
          return {{ label: 'Lemah', cls: 'pill-err', text: 'Lag ' + lagSec.toFixed(1) + ' dtk' }};
        }}
        function calcSim800Throughput(devId, msgs){{
          var list = (msgs || []).filter(function(m){{ return m.device_id === devId; }});
          if(!list.length) return null;
          var burst = [list[0]];
          for(var i = 1; i < list.length; i++){{
            var prevT = new Date(list[i - 1].received_at).getTime();
            var curT = new Date(list[i].received_at).getTime();
            if(isNaN(prevT) || isNaN(curT) || (prevT - curT) > 120000) break;
            burst.push(list[i]);
          }}
          var totalBytes = 0;
          for(var j = 0; j < burst.length; j++){{
            totalBytes += JSON.stringify(burst[j].raw_payload || {{}}).length;
          }}
          var lastBytes = JSON.stringify(burst[0].raw_payload || {{}}).length;
          var spanSec = 10;
          if(burst.length >= 2){{
            var newest = new Date(burst[0].received_at).getTime();
            var oldest = new Date(burst[burst.length - 1].received_at).getTime();
            if(!isNaN(newest) && !isNaN(oldest) && newest > oldest){{
              spanSec = Math.max(10, (newest - oldest) / 1000);
            }}
          }}
          var bytesPerSec = totalBytes / spanSec;
          var kbps = (bytesPerSec * 8) / 1000;
          var msgPerMin = (burst.length / spanSec) * 60;
          return {{
            kbpsText: kbps.toFixed(2) + ' kbps',
            bytesText: bytesPerSec.toFixed(1) + ' B/dtk',
            detailText: lastBytes + ' B/pesan · ' + msgPerMin.toFixed(1) + ' msg/mnt'
          }};
        }}

        async function fetchStream(){{
          if(paused) return;
          var token = sessionStorage.getItem(TOKEN_KEY);
          if(!token) return;
          try {{
            var res = await fetch('/api/admin/telemetry/live?limit=20', {{
              headers: {{ 'Authorization': 'Bearer ' + token }}
            }});
            if(res.status === 401 || res.status === 403){{
              sessionStorage.removeItem(TOKEN_KEY);
              stopPolling();
              setAuthedUI(false);
              showError(res.status === 403
                ? 'Akses ditolak: gunakan akun role admin untuk melihat log MQTT mentah.'
                : 'Sesi admin berakhir. Silakan login kembali.');
              return;
            }}
            var data = await res.json();
            if(!res.ok) throw new Error(data.detail || 'Gagal memuat stream');

            var etaInfo = null;
            try {{
              var rEta = await fetch('/api/eta/status', {{ headers: {{ 'Authorization': 'Bearer ' + token }} }});
              if(rEta.ok) etaInfo = await rEta.json();
            }} catch(_){{}}

            brokerInfo.textContent = 'Broker: ' + (data.mqtt_broker_host || '—');
            var latestAge = (data.devices && data.devices.length) ? data.devices[0].age_from_received_seconds : null;
            if(latestAge !== null && latestAge <= 25){{
              connPill.className = 'pill pill-ok';
              connPill.textContent = 'Live · ' + latestAge + ' dtk lalu';
            }} else if(latestAge !== null){{
              connPill.className = 'pill pill-warn';
              connPill.textContent = 'Terakhir ' + latestAge + ' dtk lalu';
            }} else {{
              connPill.className = 'pill pill-err';
              connPill.textContent = 'Belum ada data';
            }}
            subTitle.textContent = 'Auto-refresh tiap 2 detik · Model ETA: ' + (etaInfo && etaInfo.model_version ? etaInfo.model_version : '—');

            var msgs = data.messages || [];

            devGrid.innerHTML = (data.devices || []).map(function(dev){{
              var coord = (dev.latitude != null && dev.longitude != null)
                ? Number(dev.latitude).toFixed(6) + ', ' + Number(dev.longitude).toFixed(6)
                : 'Belum fix';
              var badge = dev.age_from_received_seconds != null && dev.age_from_received_seconds <= 25
                ? '<span class="pill pill-ok">Online</span>'
                : '<span class="pill pill-warn">Idle</span>';
              var devLag = calcLagSec(dev.last_seen_at, dev.last_observed_at);
              var gpsSig = classifyGpsSignal(dev.gps_valid, dev.satellites, dev.hdop);
              var netSig = classifySim800Link(devLag, dev.age_from_received_seconds);
              var rate = calcSim800Throughput(dev.device_id, msgs);
              return '<div class="mqtt-dev-card">' +
                '<div class="mqtt-dev-top">' +
                  '<div class="mqtt-dev-title">' + esc(dev.device_id) + ' · ' + esc(dev.plate_number) + '</div>' +
                  '<div class="mqtt-dev-badges">' + badge +
                    '<span class="pill ' + netSig.cls + '">SIM800: ' + esc(netSig.label) + '</span>' +
                  '</div>' +
                '</div>' +
                '<div class="mqtt-dev-kv">' +
                  '<div>Koordinat<strong>' + esc(coord) + '</strong></div>' +
                  '<div>Kecepatan<strong>' + (dev.speed_kmh != null ? Number(dev.speed_kmh).toFixed(2) + ' km/jam' : '—') + '</strong></div>' +
                  '<div>Sinyal GPS<strong><span class="pill ' + gpsSig.cls + '">' + esc(gpsSig.label) + '</span> ' + esc(dev.satellites ?? '—') + ' sat · ' + esc(dev.hdop ?? '—') + '</strong></div>' +
                  '<div>Koneksi SIM800<strong>' + esc(netSig.text) + '</strong></div>' +
                  '<div>Laju Data SIM800<strong>' + (rate ? esc(rate.kbpsText + ' (' + rate.bytesText + ')') : '—') + '</strong>' +
                    (rate ? '<span class="mqtt-sub-note">' + esc(rate.detailText) + '</span>' : '') + '</div>' +
                  '<div>Trip Aktif<strong>' + esc(dev.active_trip_id || 'Belum ada trip') + '</strong></div>' +
                '</div>' +
              '</div>';
            }}).join('') || '<div class="mqtt-dev-card">Belum ada perangkat terdaftar.</div>';

            if(msgs.length && (!selectedMsgId || !msgs.some(function(m){{ return m.message_id === selectedMsgId; }}))){{
              selectedMsgId = msgs[0].message_id;
            }}
            tbody.innerHTML = msgs.map(function(m){{
              var isSel = m.message_id === selectedMsgId;
              var coord = (m.latitude != null && m.longitude != null)
                ? Number(m.latitude).toFixed(5) + ', ' + Number(m.longitude).toFixed(5) : 'null';
              var st = m.gps_valid
                ? '<span class="pill pill-ok">Valid</span>'
                : '<span class="pill pill-warn">No Fix</span>';
              var msgLag = calcLagSec(m.received_at, m.observed_at);
              var msgSig = classifyGpsSignal(m.gps_valid, m.satellites, m.hdop);
              var netTag = msgLag == null ? '—' : (msgLag <= 3 ? 'Bagus' : (msgLag <= 15 ? 'Sedang' : 'Lemah'));
              var lagCell = (msgLag != null ? msgLag.toFixed(1) + ' dtk · ' + netTag : 'No GPS') +
                ' (' + msgSig.label + ')';
              return '<tr data-msgid="' + esc(m.message_id) + '" class="' + (isSel ? 'is-selected' : '') + '">' +
                '<td>' + esc(fmtWIB(m.received_at)) + '</td>' +
                '<td>' + esc(fmtWIB(m.observed_at)) + '</td>' +
                '<td>' + esc(m.device_id) + '</td>' +
                '<td>' + esc(String(m.boot_id).slice(-8)) + ' #' + esc(m.sequence_id) + '</td>' +
                '<td>' + esc(coord) + '</td>' +
                '<td>' + (m.speed_kmh != null ? Number(m.speed_kmh).toFixed(1) + ' km/j' : '—') + '</td>' +
                '<td>' + esc(m.satellites ?? '—') + ' / ' + esc(m.hdop ?? '—') + '</td>' +
                '<td>' + esc(lagCell) + '</td>' +
                '<td>' + esc(m.trip_id || '—') + '</td>' +
                '<td>' + st + '</td>' +
              '</tr>';
            }}).join('') || '<tr><td colspan="10" style="text-align:center;padding:18px;">Belum ada pesan telemetri masuk.</td></tr>';

            var rowsEl = tbody.querySelectorAll('tr[data-msgid]');
            rowsEl.forEach(function(tr){{
              tr.addEventListener('click', function(){{
                selectedMsgId = tr.getAttribute('data-msgid');
                var picked = msgs.find(function(x){{ return x.message_id === selectedMsgId; }});
                if(picked){{
                  jsonMsgId.textContent = picked.message_id;
                  jsonPre.textContent = JSON.stringify(picked.raw_payload, null, 2);
                }}
                rowsEl.forEach(function(r){{ r.classList.toggle('is-selected', r === tr); }});
              }});
            }});

            var activeMsg = msgs.find(function(x){{ return x.message_id === selectedMsgId; }}) || msgs[0];
            if(activeMsg){{
              jsonMsgId.textContent = activeMsg.message_id;
              jsonPre.textContent = JSON.stringify(activeMsg.raw_payload, null, 2);
            }}
          }} catch(err) {{
            connPill.className = 'pill pill-err';
            connPill.textContent = 'Error';
          }}
        }}

        function startPolling(){{
          stopPolling();
          fetchStream();
          pollTimer = setInterval(fetchStream, 2000);
        }}

        form.addEventListener('submit', async function(e){{
          e.preventDefault();
          showError('');
          var email = document.getElementById('mqtt-admin-email').value.trim();
          var password = document.getElementById('mqtt-admin-pass').value;
          try {{
            var resp = await fetch('/api/auth/login', {{
              method: 'POST',
              headers: {{ 'Content-Type': 'application/json' }},
              body: JSON.stringify({{ email: email, password: password }})
            }});
            var body = await resp.json();
            if(!resp.ok) throw new Error(body.detail || 'Login gagal');
            sessionStorage.setItem(TOKEN_KEY, body.access_token);
            setAuthedUI(true);
            startPolling();
          }} catch(err) {{
            showError(err.message || 'Gagal login');
          }}
        }});

        pauseBtn.addEventListener('click', function(){{
          paused = !paused;
          pauseBtn.textContent = paused ? 'Lanjutkan' : 'Jeda';
          if(!paused) fetchStream();
        }});
        refreshBtn.addEventListener('click', function(){{
          var wasPaused = paused;
          paused = false;
          fetchStream().finally(function(){{ paused = wasPaused; }});
        }});
        logoutBtn.addEventListener('click', function(){{
          sessionStorage.removeItem(TOKEN_KEY);
          stopPolling();
          paused = false;
          pauseBtn.textContent = 'Jeda';
          setAuthedUI(false);
        }});

        if(sessionStorage.getItem(TOKEN_KEY)){{
          setAuthedUI(true);
          startPolling();
        }} else {{
          setAuthedUI(false);
        }}
      }})();

      /* ── Scroll-reveal ── */
      (function(){{
        var els = document.querySelectorAll('.reveal');
        var io  = new IntersectionObserver(function(entries){{
          entries.forEach(function(e){{
            if(e.isIntersecting){{ e.target.classList.add('visible'); io.unobserve(e.target); }}
          }});
        }}, {{threshold:0.1}});
        els.forEach(function(el){{ io.observe(el); }});
      }})();
    </script>
  </body>
</html>"""


def register_backend_ui(app: FastAPI, *, tags: list[dict]) -> None:
    """Daftarkan rute UI backend (di luar skema OpenAPI agar kontrak API bersih)."""
    no_cache = {"Cache-Control": "no-store"}

    @app.get("/pm-travel.svg", include_in_schema=False)
    def brand_favicon():
        return Response(content=BRAND_SVG, media_type="image/svg+xml")

    @app.get("/backend-ui.css", include_in_schema=False)
    def backend_ui_stylesheet():
        return Response(content=BACKEND_UI_CSS, media_type="text/css", headers=no_cache)

    @app.get("/", include_in_schema=False)
    @app.get("/backend", include_in_schema=False)
    def backend_portal():
        return HTMLResponse(_portal_html(app.title, app.version, tags), headers=no_cache)

    @app.get("/docs", include_in_schema=False)
    def styled_swagger_ui():
        response = get_swagger_ui_html(
            openapi_url=app.openapi_url or "/openapi.json",
            title=f"{app.title} — Swagger UI",
            swagger_favicon_url="/pm-travel.svg",
            swagger_ui_parameters=app.swagger_ui_parameters,
        )
        return HTMLResponse(_inject_chrome(response.body.decode("utf-8"), "docs"), headers=no_cache)

    @app.get("/redoc", include_in_schema=False)
    def styled_redoc():
        response = get_redoc_html(
            openapi_url=app.openapi_url or "/openapi.json",
            title=f"{app.title} — ReDoc",
            redoc_favicon_url="/pm-travel.svg",
        )
        return HTMLResponse(_inject_chrome(response.body.decode("utf-8"), "redoc"), headers=no_cache)
