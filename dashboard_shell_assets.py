"""Static HTML assets injected into rendered dashboard pages."""

PWA_HEAD_HTML = """
<link rel="manifest" href="/manifest.webmanifest">
<meta name="application-name" content="Sana-Chan">
<meta name="apple-mobile-web-app-title" content="Sana-Chan">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#0d6efd">
<link rel="icon" href="/app-icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/app-icon.svg">
<link rel="stylesheet" href="/static/professional.css">
"""

PWA_INSTALL_HTML = """
<style id="sdac-pwa-style">
.sdac-install-app-button {
    align-items: center;
    background: linear-gradient(90deg, var(--sdac-primary, #4f46e5), var(--sdac-secondary, #06b6d4));
    border: 0;
    border-radius: 8px;
    bottom: 16px;
    box-shadow: 0 16px 42px rgba(2, 6, 23, .34);
    color: #fff;
    cursor: pointer;
    display: none;
    font-weight: 850;
    gap: 8px;
    justify-content: center;
    line-height: 1;
    margin: 0;
    max-width: calc(100vw - 32px);
    min-height: 42px;
    padding: 11px 14px;
    position: fixed;
    right: 16px;
    width: auto;
    z-index: 1003;
}
.sdac-install-app-button.is-visible { display: inline-flex; }
@media (max-width: 56rem) {
    .sdac-install-app-button { bottom: 12px; right: 12px; }
}
</style>
<button class="sdac-install-app-button" id="sdac-install-app-button" type="button">Install App</button>
<script id="sdac-pwa-script">
(() => {
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('/sw.js').catch(() => {});
        });
    }
    let deferredInstallPrompt = null;
    const installButton = document.getElementById('sdac-install-app-button');
    if (!installButton) return;
    window.addEventListener('beforeinstallprompt', (event) => {
        event.preventDefault();
        deferredInstallPrompt = event;
        installButton.classList.add('is-visible');
    });
    installButton.addEventListener('click', async () => {
        if (!deferredInstallPrompt) return;
        installButton.classList.remove('is-visible');
        deferredInstallPrompt.prompt();
        try { await deferredInstallPrompt.userChoice; } catch (error) {}
        deferredInstallPrompt = null;
    });
    window.addEventListener('appinstalled', () => {
        installButton.classList.remove('is-visible');
        deferredInstallPrompt = null;
    });
})();
</script>
"""
SIDEBAR_STYLE = """
<style id="sdac-sidebar-style">
:root {
    --sdac-primary: #8b5cf6;
    --sdac-secondary: #18d9ff;
    --sdac-accent: #b45cff;
    --sdac-success: #34d399;
    --sdac-danger: #fb7185;
    --sdac-bg: #030713;
    --sdac-surface: #080f20;
    --sdac-surface-strong: #11182b;
    --sdac-sidebar-bg: #050a17;
    --sdac-text: #f8fbff;
    --sdac-muted: #a6b0ca;
    --sdac-border: rgba(126, 151, 255, 0.24);
    --sdac-glow-cyan: rgba(24, 217, 255, 0.34);
    --sdac-glow-violet: rgba(139, 92, 246, 0.38);
    --sdac-content-width: min(96%, 76rem);
    --sdac-sidebar-width: clamp(13.75rem, 17vw, 17.5rem);
    --sdac-card-radius: 0.75rem;
    --sdac-panel-padding: clamp(0.75rem, 1.4vw, 1.15rem);
    --sdac-grid-min: min(100%, 12rem);
    --sdac-layout-gap: clamp(0.6rem, 1.2vw, 1rem);
    --sdac-bg-position: center;
    --sdac-sidebar-gap: clamp(0.75rem, 1.5vw, 1.5rem);
    --sdac-sidebar-toggle-left: clamp(0.6rem, 1.1vw, 1rem);
    --sdac-collapsed-sidebar-gutter: clamp(4.5rem, 7vw, 7rem);
}
html { max-width: 100%; min-height: 100%; overflow-x: hidden !important; width: 100%; }
body.sdac-theme {
    background-color: var(--sdac-bg) !important;
    background-image:
        radial-gradient(circle at 9% 8%, rgba(139, 92, 246, 0.24), transparent 24rem),
        radial-gradient(circle at 76% 10%, rgba(24, 217, 255, 0.12), transparent 28rem),
        radial-gradient(circle at 86% 80%, rgba(180, 92, 255, 0.13), transparent 24rem),
        linear-gradient(135deg, #030713 0%, #081126 48%, #050b18 100%) !important;
    color: var(--sdac-text) !important;
    max-width: 100%;
    min-height: 100dvh;
    overflow-x: hidden !important;
    position: relative;
    width: 100%;
}
body.sdac-theme::before {
    content: "";
    position: fixed;
    inset: 0;
    background-image: var(--sdac-theme-image, linear-gradient(135deg, rgba(139,92,246,.16), rgba(24,217,255,.10) 45%, rgba(180,92,255,.12)));
    background-size: cover;
    background-position: var(--sdac-bg-position, center);
    opacity: var(--sdac-theme-image-opacity, .16);
    pointer-events: none;
    z-index: -2;
}
body.sdac-theme::after {
    content: "";
    position: fixed;
    inset: 0;
    background-image:
        radial-gradient(circle, rgba(139, 92, 246, .42) 0 1.5px, transparent 1.8px),
        linear-gradient(135deg, transparent 0 72%, rgba(139, 92, 246, .16) 72.3%, transparent 74.5%),
        linear-gradient(145deg, transparent 0 78%, rgba(24, 217, 255, .12) 78.2%, transparent 80%);
    background-position: right 3rem top 2rem, left bottom, right bottom;
    background-repeat: repeat, no-repeat, no-repeat;
    background-size: 1.6rem 1.6rem, 38rem 18rem, 44rem 24rem;
    opacity: .18;
    pointer-events: none;
    z-index: -1;
}
body.sdac-has-sidebar {
    box-sizing: border-box;
    max-width: 100vw;
    overflow-x: hidden !important;
    padding-left: calc(var(--sdac-sidebar-width) + var(--sdac-sidebar-gap)) !important;
    transition: padding-left .18s ease;
    width: 100%;
}
body.sdac-has-sidebar.sdac-sidebar-collapsed { padding-left: var(--sdac-collapsed-sidebar-gutter) !important; }
body.sdac-has-sidebar main {
    box-sizing: border-box !important;
    margin-left: auto !important;
    margin-right: auto !important;
    max-width: var(--sdac-content-width) !important;
    min-width: 0 !important;
    width: min(100%, var(--sdac-content-width)) !important;
}
body.sdac-has-sidebar h1, body.sdac-has-sidebar h2 { text-align: left !important; }
body.sdac-has-sidebar main, body.sdac-has-sidebar main * { box-sizing: border-box; }
body.sdac-has-sidebar a { color: var(--sdac-secondary) !important; }
body.sdac-has-sidebar .panel, body.sdac-has-sidebar .post, body.sdac-has-sidebar .audit-row,
body.sdac-has-sidebar .section, body.sdac-has-sidebar table, body.sdac-has-sidebar .notice,
.sdac-dashboard-card, .sdac-dashboard-panel {
    backdrop-filter: blur(16px) saturate(1.15);
    background: linear-gradient(180deg, rgba(17, 24, 43, .86), rgba(8, 15, 32, .92)) !important;
    border: 1px solid var(--sdac-border) !important;
    border-radius: var(--sdac-card-radius) !important;
    box-shadow: 0 24px 64px rgba(0, 0, 0, .44), 0 0 0 1px rgba(24, 217, 255, .05) inset, 0 0 34px rgba(139, 92, 246, .08);
}
.sdac-sidebar-controls {
    align-items: center !important;
    display: flex !important;
    gap: 8px !important;
    left: var(--sdac-sidebar-toggle-left) !important;
    position: fixed !important;
    top: 14px !important;
    z-index: 1002 !important;
}
body.sdac-menu-page-left .sdac-sidebar-controls,
body.sdac-menu-viewport-left .sdac-sidebar-controls,
body.sdac-sidebar-collapsed .sdac-sidebar-controls { left: 16px !important; }
.sdac-sidebar-toggle,
.sdac-sidebar-home {
    appearance: none !important;
    align-items: center !important;
    border: 1px solid var(--sdac-border) !important;
    border-radius: 8px !important;
    cursor: pointer !important;
    display: inline-flex !important;
    font-weight: 850 !important;
    justify-content: center !important;
    line-height: 1 !important;
    margin: 0 !important;
    min-height: 36px !important;
    padding: 8px 12px !important;
    text-align: center !important;
    text-decoration: none !important;
    width: auto !important;
}
.sdac-sidebar-toggle {
    background: linear-gradient(100deg, #7c5cff, #18d9ff) !important;
    box-shadow: 0 0 24px rgba(24, 217, 255, .30), 0 10px 28px rgba(124, 92, 255, .18);
    color: #fff !important;
}
.sdac-sidebar-home { background: color-mix(in srgb, var(--sdac-surface) 82%, transparent); color: var(--sdac-text) !important; }
.sdac-sidebar-home:hover, .sdac-sidebar-home.active { color: #fff !important; background: linear-gradient(90deg, var(--sdac-primary), var(--sdac-secondary)); }
.sdac-sidebar {
    backdrop-filter: blur(18px) saturate(1.12);
    background:
        linear-gradient(180deg, rgba(5, 10, 23, .96), rgba(8, 15, 32, .93)),
        radial-gradient(circle at 45% 4%, rgba(139, 92, 246, .24), transparent 14rem);
    border-right: 1px solid rgba(126, 151, 255, .18);
    box-shadow: 18px 0 54px rgba(0, 0, 0, 0.52), 0 0 42px rgba(24, 217, 255, .08);
    box-sizing: border-box;
    color: var(--sdac-text);
    height: 100dvh;
    inset: 0 auto 0 0;
    max-width: min(82vw, calc(100dvw - clamp(1rem, 3vw, 1.5rem)));
    overflow: hidden;
    padding: clamp(3.75rem, 8dvh, 4.5rem) 0 clamp(0.75rem, 1.6vw, 1rem);
    position: fixed;
    transform: translateX(0);
    transition: transform .18s ease;
    width: min(var(--sdac-sidebar-width), 82dvw);
    z-index: 1001;
}
.sdac-sidebar * { box-sizing: border-box; max-width: 100%; min-width: 0; }
body.sdac-sidebar-collapsed .sdac-sidebar { transform: translateX(-105%); }
.sdac-sidebar-scroll {
    display: flex;
    flex-direction: column;
    gap: 0;
    height: 100%;
    overflow-x: hidden;
    overflow-y: auto;
    padding: 0 clamp(0.75rem, 1.6vw, 1rem);
    width: 100%;
}
.sdac-sidebar-scroll::-webkit-scrollbar { width: 0.5rem; }
.sdac-sidebar-scroll::-webkit-scrollbar-thumb { background: rgba(148, 163, 184, .35); border-radius: 999px; }
.sdac-sidebar-brand { flex: 0 0 auto; font-size: clamp(1.05rem, 1.4vw, 1.25rem); font-weight: 900; margin-bottom: 0.625rem; }
.sdac-sidebar-user { color: var(--sdac-muted); flex: 0 0 auto; font-size: clamp(0.82rem, 1vw, 0.9rem); line-height: 1.35; margin-bottom: clamp(0.75rem, 1.4vw, 1.125rem); }
.sdac-sidebar-user span { color: var(--sdac-secondary); }
.sdac-sidebar-warning { border: 1px solid #f59e0b; border-radius: 8px; color: #fde68a; flex: 0 0 auto; font-size: .82rem; line-height: 1.35; margin: 0 0 14px; padding: 9px 10px; }
.sdac-sidebar-health { border: 1px solid var(--sdac-border); border-radius: 999px; box-sizing: border-box; color: var(--sdac-text) !important; display: inline-flex; flex: 0 0 auto; font-size: .78rem; font-weight: 850; justify-content: center; margin: 0 0 12px; max-width: 100%; padding: 6px 9px; text-decoration: none; width: 100%; }
.sdac-sidebar-health.ok { border-color: rgba(52, 211, 153, .55); color: #bbf7d0 !important; }
.sdac-sidebar-health.warn { border-color: rgba(245, 158, 11, .55); color: #fde68a !important; }
.sdac-sidebar-health.bad { border-color: rgba(251, 113, 133, .65); color: #fecdd3 !important; }
.sdac-server-switcher { align-items: stretch !important; border: 1px solid var(--sdac-border); border-radius: 8px; box-sizing: border-box !important; display: grid !important; flex: 0 0 auto; gap: 6px; grid-template-columns: minmax(0, 1fr); inline-size: 100% !important; margin: 0 0 14px !important; max-inline-size: 100% !important; max-width: 100% !important; min-inline-size: 0 !important; min-width: 0 !important; overflow: hidden; padding: 10px !important; width: 100% !important; }
.sdac-server-switcher label { box-sizing: border-box !important; color: var(--sdac-muted); display: block !important; font-size: .72rem; font-weight: 800; margin: 0 !important; max-width: 100%; min-width: 0; overflow: hidden; text-overflow: ellipsis; text-transform: uppercase; white-space: nowrap; }
.sdac-sidebar .sdac-server-switcher select, .sdac-sidebar .sdac-server-switcher button { align-self: stretch !important; box-sizing: border-box !important; display: block !important; font-size: .86rem !important; inline-size: 100% !important; line-height: 1.2 !important; margin: 0 !important; max-inline-size: 100% !important; max-width: 100% !important; min-inline-size: 0 !important; min-width: 0 !important; overflow: hidden !important; padding: 8px 10px !important; text-overflow: ellipsis; white-space: nowrap; width: 100% !important; }
.sdac-sidebar-nav { align-items: stretch !important; display: flex !important; flex: 0 0 auto; flex-direction: column !important; flex-wrap: nowrap !important; gap: 10px !important; inline-size: 100% !important; margin: 0 !important; min-height: 0; overflow: visible; padding: 0; text-align: left !important; width: 100% !important; }
.sdac-sidebar-section { align-self: stretch !important; background: linear-gradient(180deg, rgba(17,24,43,.74), rgba(8,15,32,.78)); border: 1px solid var(--sdac-border); border-radius: 10px; display: block !important; flex: 0 0 auto; inline-size: 100% !important; margin: 0 !important; max-inline-size: 100% !important; min-height: 0; overflow: hidden; width: 100% !important; box-shadow: 0 14px 32px rgba(0,0,0,.22); }
.sdac-sidebar-main-section { display: block !important; width: 100% !important; }
.sdac-sidebar-section-title { align-items: center; background: linear-gradient(90deg, rgba(139,92,246,.20), rgba(24,217,255,.08)); color: var(--sdac-text); cursor: pointer; display: flex !important; font-size: .75rem; font-weight: 900; gap: 8px; inline-size: 100% !important; justify-content: space-between; letter-spacing: 0; line-height: 1.2; list-style: none; margin: 0 !important; min-height: 2.25rem; padding: 8px 10px; text-transform: uppercase; user-select: none; width: 100% !important; }
.sdac-sidebar-section-title::-webkit-details-marker { display: none; }
.sdac-sidebar-section-title::marker { content: ""; }
.sdac-sidebar-section.active .sdac-sidebar-section-title { background: linear-gradient(100deg, rgba(124,92,255,.86), rgba(24,217,255,.74)); color: #fff; box-shadow: 0 0 22px rgba(24,217,255,.18); }
.sdac-sidebar-section-caret { align-items: center; border: 1px solid color-mix(in srgb, var(--sdac-muted) 35%, transparent); border-radius: 999px; display: inline-flex; flex: 0 0 auto; font-size: .85rem; height: 1.15rem; justify-content: center; line-height: 1; width: 1.15rem; }
.sdac-sidebar-section[open] .sdac-sidebar-section-caret { transform: rotate(45deg); }
.sdac-sidebar-section-title span:first-child { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sdac-sidebar details, .sdac-sidebar summary { box-sizing: border-box !important; max-width: 100% !important; }

.sdac-sidebar-section-links { min-height: 0; overflow: visible; padding: 7px 6px 8px; width: 100% !important; }
.sdac-sidebar-subsection { border: 1px solid rgba(148,163,184,.16); border-radius: 7px; margin: 3px 0; overflow: hidden; }
.sdac-sidebar-subsection-title { align-items: center; color: var(--sdac-muted); cursor: pointer; display: flex; font-size: .78rem; font-weight: 800; justify-content: space-between; list-style: none; min-height: 1.9rem; padding: 6px 9px; user-select: none; }
.sdac-sidebar-subsection-title::-webkit-details-marker { display: none; }
.sdac-sidebar-subsection-title::marker { content: ""; }
.sdac-sidebar-subsection.active > .sdac-sidebar-subsection-title { color: var(--sdac-secondary); }
.sdac-sidebar-subsection-caret { align-items: center; border: 1px solid color-mix(in srgb, var(--sdac-muted) 30%, transparent); border-radius: 999px; display: inline-flex; flex: 0 0 auto; font-size: .75rem; height: 1rem; justify-content: center; line-height: 1; width: 1rem; }
.sdac-sidebar-subsection[open] > .sdac-sidebar-subsection-title .sdac-sidebar-subsection-caret { transform: rotate(45deg); }
.sdac-sidebar-subsection-links { padding: 2px 5px 6px; }
.sdac-sidebar-link { border-radius: 7px; color: var(--sdac-text) !important; display: block !important; font-weight: 650; inline-size: 100% !important; line-height: 1.25; margin: 2px 0; max-inline-size: 100% !important; max-width: 100%; overflow-wrap: anywhere; padding: 9px 11px; text-align: left !important; text-decoration: none; white-space: normal; width: 100% !important; }
.sdac-sidebar-link:hover, .sdac-sidebar-link.active { color: #fff !important; background: linear-gradient(100deg, rgba(124,92,255,.92), rgba(24,217,255,.82)); box-shadow: 0 0 20px rgba(24, 217, 255, .24); }
.sdac-sidebar-invite { align-items: center; background: linear-gradient(100deg, #7c5cff, #18d9ff); box-shadow: 0 0 24px rgba(24,217,255,.22); border-radius: 8px; color: #fff !important; display: inline-flex; font-weight: 850; justify-content: center; line-height: 1.2; margin: 0 0 12px; min-height: 38px; overflow-wrap: anywhere; padding: 9px 12px; text-align: center; text-decoration: none; white-space: normal; width: 100%; }
.sdac-sidebar-invite:hover { color: #fff !important; filter: brightness(1.08); }
.sdac-sidebar-footer { border-top: 1px solid var(--sdac-border); flex: 0 0 auto; margin-top: 12px; overflow: visible; padding-top: 12px; width: 100% !important; }
body.sdac-has-sidebar > nav, body.sdac-has-sidebar main > nav:not(.pagination), body.sdac-has-sidebar .admin-nav { display: none !important; }
body.sdac-has-sidebar table { border-collapse: separate !important; border-radius: max(var(--sdac-card-radius), 12px) !important; border-spacing: 0 !important; display: block; max-width: 100%; overflow-x: auto; overflow-y: hidden; width: 100%; }
body.sdac-theme table { border-collapse: separate !important; border-radius: max(var(--sdac-card-radius), 12px) !important; border-spacing: 0 !important; overflow: hidden; }
body.sdac-theme thead tr:first-child th:first-child { border-top-left-radius: max(var(--sdac-card-radius), 12px) !important; }
body.sdac-theme thead tr:first-child th:last-child { border-top-right-radius: max(var(--sdac-card-radius), 12px) !important; }
body.sdac-theme tbody tr:last-child td:first-child { border-bottom-left-radius: max(var(--sdac-card-radius), 12px) !important; }
body.sdac-theme tbody tr:last-child td:last-child { border-bottom-right-radius: max(var(--sdac-card-radius), 12px) !important; }
body.sdac-has-sidebar form { max-width: 100%; }
body.sdac-has-sidebar input, body.sdac-has-sidebar select, body.sdac-has-sidebar textarea, body.sdac-has-sidebar button { max-width: 100%; min-width: 0; }
.sdac-dashboard-grid { display: grid; gap: var(--sdac-layout-gap); grid-template-columns: repeat(auto-fit, minmax(var(--sdac-grid-min), 1fr)); margin: clamp(0.75rem, 1.6vw, 1.25rem) 0; }
.sdac-dashboard-card { border: 1px solid var(--sdac-border); border-radius: var(--sdac-card-radius); padding: var(--sdac-panel-padding); }
.sdac-dashboard-card strong { display: block; font-size: clamp(1.35rem, 2.2vw, 1.8rem); line-height: 1.1; }
body.sdac-theme .sdac-dashboard-card strong,
body.sdac-theme .sdac-dashboard-panel .card strong,
body.sdac-theme .card strong,
body.sdac-theme .metric strong,
body.sdac-theme .preview-card strong {
    color: #f8fbff !important;
    font-family: "Segoe UI Variable Display", "Aptos Display", "Inter", "Segoe UI", system-ui, sans-serif !important;
    font-feature-settings: "tnum" 1, "ss01" 1;
    font-variant-numeric: tabular-nums lining-nums;
    font-weight: 850 !important;
    letter-spacing: .01em !important;
    line-height: .98 !important;
    text-shadow: 0 0 22px rgba(24, 217, 255, .16), 0 8px 26px rgba(0, 0, 0, .30);
}
.sdac-dashboard-card span { color: var(--sdac-muted); display: block; font-size: .82rem; font-weight: 750; margin-top: 6px; text-transform: uppercase; }
.sdac-dashboard-panel { border: 1px solid var(--sdac-border); border-radius: var(--sdac-card-radius); margin: clamp(0.75rem, 1.4vw, 1.125rem) 0; padding: var(--sdac-panel-padding); }
.sdac-range-tabs { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0; }
.sdac-range-tabs a { border: 1px solid var(--sdac-border); border-radius: 7px; padding: 8px 10px; text-decoration: none; }
.sdac-range-tabs a.active { background: var(--sdac-primary); color: #fff !important; }

body.sdac-theme .grid {
    align-items: stretch;
    display: grid !important;
    gap: var(--sdac-layout-gap);
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 13.5rem), 1fr)) !important;
}
body.sdac-theme .grid > .card {
    align-items: flex-start;
    border-radius: 12px !important;
    display: flex !important;
    flex-direction: column;
    gap: .48rem;
    justify-content: flex-start;
    min-height: 7.4rem;
    min-width: 0;
    overflow: hidden;
    padding: clamp(.85rem, 1.4vw, 1.1rem) !important;
}
body.sdac-theme .grid > .card.status {
    border-left: .22rem solid var(--sdac-secondary) !important;
}
body.sdac-theme .grid > .card > strong {
    display: block;
    font-size: clamp(1.35rem, 1.8vw, 1.7rem) !important;
    line-height: 1.08 !important;
    max-width: 100%;
    overflow-wrap: anywhere;
    white-space: normal;
}
body.sdac-theme .grid > .card > span {
    color: var(--sdac-muted) !important;
    display: block;
    font-size: .74rem !important;
    font-weight: 900 !important;
    letter-spacing: .02em !important;
    line-height: 1.12 !important;
    margin: 0 !important;
    max-width: 100%;
    overflow-wrap: anywhere;
    text-transform: uppercase;
    white-space: normal;
}
body.sdac-theme .grid > .card > p {
    font-size: .84rem !important;
    line-height: 1.28 !important;
    margin: .1rem 0 0 !important;
    max-width: 100%;
    overflow-wrap: anywhere;
    white-space: normal;
}

body.sdac-theme main > h1:first-child {
    background: linear-gradient(100deg, #f8fbff 0%, #18d9ff 45%, #b45cff 88%);
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent !important;
    font-size: clamp(1.85rem, 3vw, 2.7rem) !important;
    letter-spacing: 0 !important;
    margin-bottom: .65rem !important;
    text-shadow: 0 0 30px rgba(24, 217, 255, .18);
}
body.sdac-theme h1, body.sdac-theme h2, body.sdac-theme h3 { color: var(--sdac-text) !important; letter-spacing: 0 !important; }
body.sdac-theme p, body.sdac-theme td, body.sdac-theme th, body.sdac-theme li { color: color-mix(in srgb, var(--sdac-text) 82%, var(--sdac-muted)) !important; }
body.sdac-theme th { color: var(--sdac-text) !important; font-weight: 850 !important; }
body.sdac-theme hr { border-color: var(--sdac-border) !important; }
body.sdac-theme input, body.sdac-theme select, body.sdac-theme textarea {
    background: rgba(248, 251, 255, .075) !important;
    border: 1px solid rgba(126, 151, 255, .24) !important;
    border-radius: 8px !important;
    color: var(--sdac-text) !important;
    min-height: 2.35rem;
}
body.sdac-theme select {
    background-color: color-mix(in srgb, var(--sdac-surface) 88%, #020617) !important;
    color: var(--sdac-text) !important;
    color-scheme: dark;
}
body.sdac-theme select option,
body.sdac-theme select optgroup {
    background-color: #080f20 !important;
    color: #f8fbff !important;
}
body.sdac-theme select option:checked,
body.sdac-theme select option:hover,
body.sdac-theme select option:focus {
    background-color: #12345f !important;
    color: #ffffff !important;
}
body.sdac-theme select option:disabled {
    background-color: #080f20 !important;
    color: #94a3b8 !important;
}
body.sdac-theme input:focus, body.sdac-theme select:focus, body.sdac-theme textarea:focus {
    border-color: var(--sdac-secondary) !important;
    box-shadow: 0 0 0 3px rgba(34, 211, 238, .16) !important;
    outline: none !important;
}
body.sdac-theme button, body.sdac-theme input[type="submit"], body.sdac-theme .button, body.sdac-theme a.button {
    background: linear-gradient(100deg, #7c5cff, #18d9ff) !important;
    border: 1px solid rgba(248, 251, 255, .10) !important;
    border-radius: 10px !important;
    box-shadow: 0 14px 32px rgba(24, 217, 255, .18), 0 0 18px rgba(139, 92, 246, .10) !important;
    color: #fff !important;
    font-weight: 850 !important;
}
body.sdac-theme button:hover, body.sdac-theme input[type="submit"]:hover, body.sdac-theme .button:hover, body.sdac-theme a.button:hover {
    filter: brightness(1.08);
    transform: translateY(-1px);
}
body.sdac-theme img, body.sdac-theme video { border-radius: 8px; }
body.sdac-theme code, body.sdac-theme pre { background: rgba(2, 6, 23, .58) !important; border: 1px solid var(--sdac-border); border-radius: 8px; color: #dbeafe !important; }
body.sdac-theme .badge, body.sdac-theme .pill, body.sdac-theme .status, body.sdac-theme .tag {
    background: rgba(8, 15, 32, .72) !important;
    border-color: rgba(24, 217, 255, .30) !important;
    box-shadow: 0 0 18px rgba(24, 217, 255, .12) inset;
}

/* Sana-Chan shared polish pass */
body.sdac-theme main > section,
body.sdac-theme main > .panel,
body.sdac-theme main > .section,
body.sdac-theme main > .notice,
body.sdac-theme main > form,
body.sdac-theme main > details,
body.sdac-theme .content-panel {
    max-width: 100%;
}
body.sdac-theme h2,
body.sdac-theme h3 {
    align-items: center;
    display: flex;
    gap: .55rem;
}
body.sdac-theme h2::before,
body.sdac-theme h3::before {
    background: linear-gradient(180deg, var(--sdac-secondary), var(--sdac-accent));
    border-radius: 999px;
    box-shadow: 0 0 16px rgba(24, 217, 255, .24);
    content: "";
    display: inline-block;
    flex: 0 0 auto;
    height: 1.15em;
    width: .24rem;
}
.sdac-sidebar-section-title span:first-child::before,
.sdac-sidebar-link::before,
.sdac-sidebar-invite::before {
    display: inline-block;
    margin-right: .45rem;
    opacity: .92;
    text-align: center;
    width: 1.05rem;
}
.sdac-sidebar-section-title span:first-child::before { content: "◇"; }
.sdac-sidebar-link::before { content: "›"; }
.sdac-sidebar-link.active::before { content: "◆"; }
.sdac-sidebar-invite::before { content: "+"; }
body.sdac-theme .empty,
body.sdac-theme .empty-state,
body.sdac-theme .no-results,
body.sdac-theme .placeholder,
body.sdac-theme td[colspan] {
    background: linear-gradient(180deg, rgba(24, 217, 255, .055), rgba(139, 92, 246, .045));
    border: 1px dashed rgba(24, 217, 255, .28);
    border-radius: 10px;
    color: var(--sdac-muted) !important;
    line-height: 1.45;
    padding: .9rem 1rem !important;
    text-align: center;
}
body.sdac-theme .ok,
body.sdac-theme .ready,
body.sdac-theme .active,
body.sdac-theme .posted,
body.sdac-theme .success { color: var(--sdac-success) !important; }
body.sdac-theme .warn,
body.sdac-theme .warning,
body.sdac-theme .needs_review,
body.sdac-theme .pending { color: #fbbf24 !important; }
body.sdac-theme .bad,
body.sdac-theme .error,
body.sdac-theme .failed,
body.sdac-theme .danger,
body.sdac-theme .banned { color: var(--sdac-danger) !important; }
body.sdac-theme .badge,
body.sdac-theme .pill,
body.sdac-theme .status,
body.sdac-theme .tag,
body.sdac-theme .label {
    align-items: center;
    border: 1px solid rgba(126, 151, 255, .24) !important;
    border-radius: 999px !important;
    display: inline-flex;
    font-size: .78rem;
    gap: .38rem;
    line-height: 1;
    min-height: 1.55rem;
    padding: .28rem .55rem !important;
    vertical-align: middle;
}
body.sdac-theme .badge::before,
body.sdac-theme .pill::before,
body.sdac-theme .status::before,
body.sdac-theme .tag::before {
    background: currentColor;
    border-radius: 999px;
    box-shadow: 0 0 10px currentColor;
    content: "";
    flex: 0 0 auto;
    height: .42rem;
    width: .42rem;
}
body.sdac-theme .health-metric,
body.sdac-theme .metric-grid,
body.sdac-theme .bubble-grid {
    align-items: stretch;
    display: grid !important;
    gap: .65rem;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 8.75rem), 1fr)) !important;
    width: 100%;
}
body.sdac-theme .health-pill,
body.sdac-theme .metric-pill,
body.sdac-theme .bubble-card {
    align-items: start;
    background: linear-gradient(180deg, rgba(8, 15, 32, .84), rgba(10, 21, 42, .74)) !important;
    border: 1px solid rgba(24, 217, 255, .25) !important;
    border-radius: 14px !important;
    box-shadow: inset 0 0 22px rgba(24, 217, 255, .08);
    box-sizing: border-box;
    display: grid !important;
    gap: .28rem;
    grid-template-columns: minmax(0, 1fr);
    height: auto !important;
    line-height: 1.18;
    min-height: 4.15rem;
    min-width: 0;
    overflow: hidden;
    padding: .72rem .82rem !important;
    text-align: left;
    white-space: normal !important;
    width: 100%;
}
body.sdac-theme .health-pill::before,
body.sdac-theme .metric-pill::before,
body.sdac-theme .bubble-card::before {
    content: none !important;
}
body.sdac-theme .health-pill strong,
body.sdac-theme .health-pill span,
body.sdac-theme .health-pill .muted,
body.sdac-theme .metric-pill strong,
body.sdac-theme .metric-pill span,
body.sdac-theme .metric-pill .muted,
body.sdac-theme .bubble-card strong,
body.sdac-theme .bubble-card span,
body.sdac-theme .bubble-card .muted {
    display: block;
    max-width: 100%;
    min-width: 0;
    overflow-wrap: anywhere;
    text-wrap: pretty;
    white-space: normal !important;
}
body.sdac-theme .health-pill strong,
body.sdac-theme .metric-pill strong,
body.sdac-theme .bubble-card strong {
    font-size: clamp(.82rem, 1vw, .95rem) !important;
    line-height: 1.1 !important;
}
body.sdac-theme .health-pill .health-value,
body.sdac-theme .metric-pill .metric-value,
body.sdac-theme .bubble-card .bubble-value {
    color: var(--sdac-text) !important;
    font-size: clamp(1rem, 1.25vw, 1.2rem) !important;
    font-weight: 850;
    line-height: 1.1;
}
body.sdac-theme .health-pill .muted,
body.sdac-theme .metric-pill .muted,
body.sdac-theme .bubble-card .muted {
    color: var(--sdac-muted) !important;
    font-size: .78rem !important;
    line-height: 1.18 !important;
}
body.sdac-theme table {
    border-collapse: separate !important;
    border-spacing: 0 .38rem !important;
}
body.sdac-theme thead th {
    background: rgba(8, 15, 32, .88) !important;
    border-bottom: 1px solid var(--sdac-border) !important;
    position: sticky;
    top: 0;
    z-index: 1;
}
body.sdac-theme th,
body.sdac-theme td {
    padding: .7rem .72rem !important;
    vertical-align: top;
}
body.sdac-theme tbody tr {
    transition: background .15s ease, transform .15s ease;
}
body.sdac-theme tbody tr:hover {
    background: rgba(24, 217, 255, .045) !important;
}
body.sdac-theme .actions,
body.sdac-theme .action-row,
body.sdac-theme .button-row,
body.sdac-theme .controls,
body.sdac-theme .toolbar,
body.sdac-theme form.inline {
    align-items: center;
    display: flex !important;
    flex-wrap: wrap;
    gap: .5rem;
    max-width: 100%;
}
body.sdac-theme .actions > *,
body.sdac-theme .action-row > *,
body.sdac-theme .button-row > *,
body.sdac-theme .controls > *,
body.sdac-theme .toolbar > *,
body.sdac-theme form.inline > * {
    flex: 0 1 auto;
}

body.sdac-theme .post,
body.sdac-theme .submission-card {
    max-width: 100%;
    overflow: hidden;
}
body.sdac-theme .post img,
body.sdac-theme .post video,
body.sdac-theme .submission-card img,
body.sdac-theme .submission-card video {
    display: block;
    height: auto;
    max-width: 100%;
    object-fit: contain;
}
body.sdac-theme .post .actions,
body.sdac-theme .post form,
body.sdac-theme .submission-card .button-row {
    min-width: 0;
}
@media (max-width: 760px) {
    body.sdac-theme .post .actions,
    body.sdac-theme .submission-card .button-row,
    body.sdac-theme .toolbar,
    body.sdac-theme .controls {
        align-items: stretch;
    }
    body.sdac-theme .post .actions > *,
    body.sdac-theme .submission-card .button-row > *,
    body.sdac-theme .toolbar > *,
    body.sdac-theme .controls > * {
        flex: 1 1 min(100%, 9rem);
    }
}

body.sdac-theme button:focus-visible,
body.sdac-theme a:focus-visible,
body.sdac-theme input:focus-visible,
body.sdac-theme select:focus-visible,
body.sdac-theme textarea:focus-visible {
    outline: 3px solid rgba(24, 217, 255, .34) !important;
    outline-offset: 2px;
}
body.sdac-theme ::placeholder { color: color-mix(in srgb, var(--sdac-muted) 72%, transparent) !important; }
body.sdac-theme .post,
body.sdac-theme .panel,
body.sdac-theme .section,
body.sdac-theme .notice,
.sdac-dashboard-card,
.sdac-dashboard-panel {
    transition: border-color .16s ease, box-shadow .16s ease, transform .16s ease;
}
body.sdac-theme .post:hover,
body.sdac-theme .panel:hover,
body.sdac-theme .section:hover,
.sdac-dashboard-card:hover,
.sdac-dashboard-panel:hover {
    border-color: rgba(24, 217, 255, .34) !important;
    box-shadow: 0 26px 70px rgba(0, 0, 0, .48), 0 0 38px rgba(24, 217, 255, .09) !important;
}
@media (max-width: 42rem) {
    body.sdac-theme main { width: min(100%, 96%) !important; }
    body.sdac-theme table,
    body.sdac-theme thead,
    body.sdac-theme tbody,
    body.sdac-theme tr,
    body.sdac-theme th,
    body.sdac-theme td { display: block; }
    body.sdac-theme thead { display: none; }
    body.sdac-theme tbody tr {
        border: 1px solid var(--sdac-border);
        border-radius: 10px;
        margin: .65rem 0;
        padding: .35rem;
    }
    body.sdac-theme td {
        border-bottom: 1px solid rgba(126, 151, 255, .12);
        min-height: 2.25rem;
    }
    body.sdac-theme td:last-child { border-bottom: 0; }
    body.sdac-theme .actions,
    body.sdac-theme .action-row,
    body.sdac-theme .button-row,
    body.sdac-theme .controls,
    body.sdac-theme .toolbar,
    body.sdac-theme form.inline { align-items: stretch; }
    body.sdac-theme .actions > *,
    body.sdac-theme .action-row > *,
    body.sdac-theme .button-row > *,
    body.sdac-theme .controls > *,
    body.sdac-theme .toolbar > *,
    body.sdac-theme form.inline > * { flex: 1 1 9rem; }
}

@media (max-width: 56rem) {
    body.sdac-has-sidebar,
    body.sdac-has-sidebar.sdac-sidebar-collapsed { padding-left: 0 !important; }
    body.sdac-has-sidebar main { padding-top: clamp(3rem, 8dvh, 3.75rem) !important; }
    .sdac-sidebar-controls { left: clamp(0.65rem, 2.5vw, 0.85rem) !important; top: clamp(0.65rem, 2.5vw, 0.85rem) !important; }
    .sdac-sidebar { border-radius: 0 0.875rem 0.875rem 0; box-shadow: 1.125rem 0 2.5rem rgba(2, 6, 23, 0.48); max-width: min(88dvw, calc(100dvw - 0.75rem)); transform: translateX(-105%); width: min(20rem, 88dvw); }
    body.sdac-sidebar-open .sdac-sidebar { transform: translateX(0); }
    body.sdac-sidebar-open .sdac-sidebar-controls { left: clamp(0.65rem, 2.5vw, 0.85rem) !important; }
    body.sdac-sidebar-open.sdac-menu-viewport-left .sdac-sidebar-controls { left: clamp(0.65rem, 2.5vw, 0.85rem) !important; }
}
</style>
"""


"""Quiet, consistent visual layer for the Sana-Chan dashboard.

Visual direction informed by Unslop by Damir Sokolovsky, CC BY 4.0:
https://github.com/heydamir/unslop
"""

COLOR_MODE_HEAD_HTML = """
<script id="sdac-color-mode">
(function () {
    var saved = null;
    try { saved = localStorage.getItem('sana-color-mode'); } catch (error) {}
    var dark = saved ? saved === 'dark' : !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.classList.toggle('sdac-dark', dark);
})();
</script>
"""

COLOR_MODE_TOGGLE_HTML = """
<div class="sdac-color-mode-toggle">
    <button type="button" id="sdac-color-mode-button" aria-label="Toggle dark mode" title="Toggle dark mode">
        <svg class="sdac-icon-moon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M6 .278a.77.77 0 0 1 .08.858 7.2 7.2 0 0 0-.878 3.46c0 4.021 3.278 7.277 7.318 7.277q.792-.001 1.533-.16a.79.79 0 0 1 .81.316.73.73 0 0 1-.031.893A8.35 8.35 0 0 1 8.344 16C3.734 16 0 12.286 0 7.71 0 4.266 2.114 1.312 5.124.06A.75.75 0 0 1 6 .278"/></svg>
        <svg class="sdac-icon-sun" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M8 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M8 0a.5.5 0 0 1 .5.5v2a.5.5 0 0 1-1 0v-2A.5.5 0 0 1 8 0m0 13a.5.5 0 0 1 .5.5v2a.5.5 0 0 1-1 0v-2A.5.5 0 0 1 8 13m8-5a.5.5 0 0 1-.5.5h-2a.5.5 0 0 1 0-1h2a.5.5 0 0 1 .5.5M3 8a.5.5 0 0 1-.5.5h-2a.5.5 0 0 1 0-1h2A.5.5 0 0 1 3 8m10.657-5.657a.5.5 0 0 1 0 .707l-1.414 1.415a.5.5 0 1 1-.707-.708l1.414-1.414a.5.5 0 0 1 .707 0m-9.193 9.193a.5.5 0 0 1 0 .707L3.05 13.657a.5.5 0 0 1-.707-.707l1.414-1.414a.5.5 0 0 1 .707 0m9.193 2.121a.5.5 0 0 1-.707 0l-1.414-1.414a.5.5 0 0 1 .707-.707l1.414 1.414a.5.5 0 0 1 0 .707M4.464 4.465a.5.5 0 0 1-.707 0L2.343 3.05a.5.5 0 1 1 .707-.707l1.414 1.414a.5.5 0 0 1 0 .708"/></svg>
    </button>
</div>
<script id="sdac-color-mode-script">
(function () {
    var button = document.getElementById('sdac-color-mode-button');
    if (!button) return;
    button.addEventListener('click', function () {
        var dark = !document.documentElement.classList.contains('sdac-dark');
        document.documentElement.classList.toggle('sdac-dark', dark);
        try { localStorage.setItem('sana-color-mode', dark ? 'dark' : 'light'); } catch (error) {}
    });
})();
</script>
"""

DASHBOARD_REDESIGN_STYLE = r"""
<style id="sdac-dashboard-redesign">
/* StreamBot-style look: Bootstrap colours, white cards with soft shadows,
   blue buttons, light by default with a dark mode toggle in the top right. */
body.sdac-theme {
  --ui-bg: #f8f9fa;
  --ui-surface: #ffffff;
  --ui-raised: #f1f3f5;
  --ui-border: #dee2e6;
  --ui-text: #212529;
  --ui-muted: #6c757d;
  --ui-primary: #0d6efd;
  --ui-primary-hover: #0b5ed7;
  --ui-on-primary: #ffffff;
  --ui-link: #0d6efd;
  --ui-success-text: #198754;
  --ui-danger: #dc3545;
  --ui-success: #198754;
  --ui-warning: #ffc107;
  --ui-input-bg: #ffffff;
  --ui-head-bg: #f1f3f5;
  --ui-hover: rgba(0, 0, 0, .04);
  --ui-shadow: 0 .5rem 1rem rgba(0, 0, 0, .08);
  --ui-shadow-sm: 0 .125rem .25rem rgba(0, 0, 0, .075);
  --ui-active-bg: rgba(13, 110, 253, .1);
  --ui-radius: .5rem;
  --ui-control-radius: .375rem;
  --ui-font: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", "Noto Sans", "Liberation Sans", Arial, sans-serif;

  /* Older page styles read these names: point them at the same palette */
  --bg: var(--ui-bg);
  --panel: var(--ui-surface);
  --surface: var(--ui-surface);
  --card: var(--ui-surface);
  --border: var(--ui-border);
  --text: var(--ui-text);
  --muted: var(--ui-muted);
  --accent: var(--ui-link);
  --accent2: var(--ui-primary);
  --danger: var(--ui-danger);
  --success: var(--ui-success);
  --sdac-bg: var(--ui-bg);
  --sdac-surface: var(--ui-surface);
  --sdac-surface-strong: var(--ui-raised);
  --sdac-sidebar-bg: var(--ui-surface);
  --sdac-text: var(--ui-text);
  --sdac-muted: var(--ui-muted);
  --sdac-border: var(--ui-border);
  --sdac-primary: var(--ui-primary);
  --sdac-secondary: var(--ui-link);
  --sdac-accent: var(--ui-primary);
  --sdac-success: var(--ui-success);
  --sdac-danger: var(--ui-danger);
  --sdac-card-radius: var(--ui-radius);
  color-scheme: light;
}
html.sdac-dark body.sdac-theme {
  --ui-bg: #212529;
  --ui-surface: #2b3035;
  --ui-raised: #343a40;
  --ui-border: #495057;
  --ui-text: #f8f9fa;
  --ui-muted: #adb5bd;
  --ui-link: #6ea8fe;
  --ui-success-text: #75b798;
  --ui-input-bg: #343a40;
  --ui-head-bg: #343a40;
  --ui-hover: rgba(255, 255, 255, .05);
  --ui-shadow: 0 .5rem 1rem rgba(0, 0, 0, .3);
  --ui-shadow-sm: 0 .125rem .25rem rgba(0, 0, 0, .25);
  --ui-active-bg: rgba(13, 110, 253, .25);
  color-scheme: dark;
}
html { background: #f8f9fa !important; color-scheme: light; }
html.sdac-dark { background: #212529 !important; color-scheme: dark; }
body.sdac-theme {
  background: var(--ui-bg) !important;
  background-image: none !important;
  color: var(--ui-text) !important;
  font-family: var(--ui-font) !important;
  font-size: 1rem;
  line-height: 1.5;
  letter-spacing: 0;
  transition: background-color .3s ease, color .3s ease;
}
body.sdac-theme::before, body.sdac-theme::after { display: none !important; }
body.sdac-theme main { padding-top: 3rem; padding-bottom: 3rem; position: relative; }
body.sdac-has-sidebar main { max-width: min(100%, 1320px) !important; width: min(100%, 1320px) !important; }

/* Page header: title on the left, small grey line under it */
body.sdac-theme h1, body.sdac-theme h2, body.sdac-theme h3,
body.sdac-theme h4, body.sdac-theme h5 {
  color: var(--ui-text) !important;
  font-family: inherit !important;
  font-weight: 500 !important;
  letter-spacing: 0 !important;
  line-height: 1.2;
  text-shadow: none !important;
  background: none !important;
  -webkit-text-fill-color: currentColor !important;
}
body.sdac-theme h1 { font-size: calc(1.375rem + 1.5vw) !important; margin: 0 0 .25rem !important; text-align: left !important; }
@media (min-width: 1200px) { body.sdac-theme h1 { font-size: 2.5rem !important; } }
body.sdac-theme main > h1:first-child { color: var(--ui-text) !important; -webkit-text-fill-color: var(--ui-text) !important; }
body.sdac-theme h2 { font-size: 1.5rem !important; }
body.sdac-theme h3 { font-size: 1.2rem !important; }
body.sdac-theme h2::before, body.sdac-theme h3::before { content: none !important; display: none !important; }
body.sdac-theme main > h1 + .mode, body.sdac-theme main > h1 + p.mode {
  margin: 0 0 1.5rem !important; color: var(--ui-muted) !important;
  text-align: left !important; font-size: .875rem;
}
body.sdac-theme .mode strong { color: var(--ui-text) !important; }
body.sdac-theme p { line-height: 1.5; }
body.sdac-theme small, body.sdac-theme .muted, body.sdac-theme .hint, body.sdac-theme .meta,
body.sdac-theme .sdac-muted, body.sdac-theme .empty, body.sdac-theme label small { color: var(--ui-muted) !important; }
body.sdac-theme a { color: var(--ui-link) !important; text-decoration: none; }
body.sdac-theme a:hover { text-decoration: underline; color: var(--ui-primary-hover) !important; }
html.sdac-dark body.sdac-theme a:hover { color: #9ec5fe !important; }
body.sdac-theme :focus-visible { outline: 0 !important; box-shadow: 0 0 0 .25rem rgba(13, 110, 253, .35) !important; }
body.sdac-theme code, body.sdac-theme kbd {
  color: #d63384 !important; background: transparent !important; padding: 0 !important; border: 0 !important; font-size: .875em;
  font-family: SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
}
html.sdac-dark body.sdac-theme code { color: #e685b5 !important; }
body.sdac-theme pre code { color: inherit !important; }
body.sdac-theme .eyebrow { color: var(--ui-muted) !important; letter-spacing: .04em !important; font-weight: 600 !important; }
body.sdac-theme pre {
  color: var(--ui-text) !important; background: var(--ui-raised) !important;
  border: 1px solid var(--ui-border) !important; border-radius: var(--ui-control-radius) !important;
  padding: .75rem !important;
}
body.sdac-theme hr { border: 0; border-top: 1px solid var(--ui-border); opacity: 1; }

/* Cards */
body.sdac-theme .panel, body.sdac-theme .post, body.sdac-theme .audit-row,
body.sdac-theme .section, body.sdac-theme .notice, body.sdac-theme .card,
body.sdac-theme .sdac-card, body.sdac-theme .modal-content, body.sdac-theme .filter-panel,
body.sdac-theme .metric, body.sdac-theme .preview-card, body.sdac-theme > main > article,
body.sdac-theme .sdac-dashboard-card, body.sdac-theme .sdac-dashboard-panel {
  color: var(--ui-text) !important;
  background: var(--ui-surface) !important;
  background-image: none !important;
  border: 1px solid var(--ui-border) !important;
  border-radius: var(--ui-radius) !important;
  box-shadow: var(--ui-shadow) !important;
  backdrop-filter: none !important;
}
body.sdac-theme .panel, body.sdac-theme .section, body.sdac-theme .notice,
body.sdac-theme .sdac-dashboard-panel { padding: 1.25rem 1.5rem !important; }
body.sdac-theme .post { overflow: hidden; }
body.sdac-theme .grid > .card, body.sdac-theme .sdac-dashboard-card {
  transition: transform .3s ease-in-out, box-shadow .3s ease-in-out !important;
}
body.sdac-theme .grid > .card:hover, body.sdac-theme .sdac-dashboard-card:hover { transform: translateY(-3px); }
body.sdac-theme .sdac-dashboard-card strong,
body.sdac-theme .sdac-dashboard-panel .card strong,
body.sdac-theme .card strong,
body.sdac-theme .metric strong,
body.sdac-theme .preview-card strong {
  color: var(--ui-text) !important;
  font-family: inherit !important;
  font-weight: 500 !important;
  letter-spacing: 0 !important;
  line-height: 1.15 !important;
  text-shadow: none !important;
  font-variant-numeric: tabular-nums;
}
body.sdac-theme .sdac-dashboard-card strong { font-size: 1.75rem !important; }
body.sdac-theme .sdac-dashboard-card span {
  color: var(--ui-muted) !important; font-size: .875rem !important; font-weight: 400 !important;
  text-transform: none !important; letter-spacing: 0 !important;
}

/* Alerts and notices, Bootstrap style */
body.sdac-theme .notice.success, body.sdac-theme .success-notice, body.sdac-theme .notice.ok {
  color: #0f5132 !important; background: #d1e7dd !important; border-color: #badbcc !important; box-shadow: none !important;
}
body.sdac-theme .notice.error, body.sdac-theme .error-notice, body.sdac-theme .notice.danger, body.sdac-theme .notice.bad, body.sdac-theme p.error, body.sdac-theme div.error {
  color: #842029 !important; background: #f8d7da !important; border-color: #f5c2c7 !important; box-shadow: none !important;
}
body.sdac-theme .notice.warning, body.sdac-theme .warning-notice, body.sdac-theme .panel.warning {
  color: #664d03 !important; background: #fff3cd !important; border-color: #ffecb5 !important; box-shadow: none !important;
}
html.sdac-dark body.sdac-theme .notice.success, html.sdac-dark body.sdac-theme .success-notice, html.sdac-dark body.sdac-theme .notice.ok {
  color: #75b798 !important; background: #051b11 !important; border-color: #0f5132 !important;
}
html.sdac-dark body.sdac-theme .notice.error, html.sdac-dark body.sdac-theme .error-notice,
html.sdac-dark body.sdac-theme .notice.danger, html.sdac-dark body.sdac-theme .notice.bad, html.sdac-dark body.sdac-theme p.error, html.sdac-dark body.sdac-theme div.error {
  color: #ea868f !important; background: #2c0b0e !important; border-color: #842029 !important;
}
html.sdac-dark body.sdac-theme .notice.warning, html.sdac-dark body.sdac-theme .warning-notice, html.sdac-dark body.sdac-theme .panel.warning {
  color: #ffda6a !important; background: #332701 !important; border-color: #997404 !important;
}

/* Sidebar: plain white (or dark grey) panel with blue pills, like Bootstrap nav-pills */
body.sdac-theme .sdac-sidebar {
  color: var(--ui-text) !important;
  background: var(--ui-surface) !important;
  background-image: none !important;
  border: 0 !important;
  border-right: 1px solid var(--ui-border) !important;
  border-radius: 0 !important;
  box-shadow: var(--ui-shadow-sm) !important;
  backdrop-filter: none !important;
}
body.sdac-theme .sdac-sidebar-brand { color: var(--ui-text) !important; font-size: 1.25rem !important; font-weight: 500 !important; letter-spacing: 0 !important; }
body.sdac-theme .sdac-sidebar-user { color: var(--ui-muted) !important; font-weight: 400 !important; font-size: .875rem !important; }
body.sdac-theme .sdac-sidebar-user span { color: var(--ui-text) !important; font-weight: 600; }
body.sdac-theme .sdac-sidebar-section {
  border: 0 !important; background: transparent !important; box-shadow: none !important; margin: 2px 0 !important;
}
body.sdac-theme .sdac-sidebar-subsection { border: 0 !important; border-radius: 0 !important; margin: 1px 0 !important; overflow: visible !important; }
body.sdac-theme .sdac-sidebar-section-title,
body.sdac-theme .sdac-sidebar-subsection-title {
  min-height: 34px !important; padding: 6px 10px !important;
  color: var(--ui-muted) !important; background: transparent !important;
  border: 0 !important; border-radius: var(--ui-control-radius) !important;
  font-size: .8rem !important; font-weight: 600 !important;
  letter-spacing: .02em !important; text-transform: uppercase !important;
  box-shadow: none !important;
}
body.sdac-theme .sdac-sidebar-subsection-title { text-transform: none !important; font-size: .875rem !important; font-weight: 500 !important; letter-spacing: 0 !important; }
body.sdac-theme .sdac-sidebar-section-title:hover,
body.sdac-theme .sdac-sidebar-subsection-title:hover { background: var(--ui-hover) !important; color: var(--ui-text) !important; }
body.sdac-theme .sdac-sidebar-section.active > .sdac-sidebar-section-title,
body.sdac-theme .sdac-sidebar-subsection.active > .sdac-sidebar-subsection-title {
  color: var(--ui-link) !important; background: transparent !important; box-shadow: none !important;
}
body.sdac-theme .sdac-sidebar-link {
  min-height: 34px !important; margin: 1px 0 !important; padding: 6px 10px 6px 16px !important;
  color: var(--ui-text) !important; background: transparent !important;
  border: 0 !important; border-radius: var(--ui-control-radius) !important;
  font-size: .9rem !important; font-weight: 400 !important;
  letter-spacing: 0 !important; text-transform: none !important;
  box-shadow: none !important; text-shadow: none !important;
}
body.sdac-theme .sdac-sidebar-link:hover { color: var(--ui-text) !important; background: var(--ui-hover) !important; text-decoration: none !important; transform: none !important; }
body.sdac-theme .sdac-sidebar-link.active { color: #fff !important; background: var(--ui-primary) !important; box-shadow: none !important; }
body.sdac-theme .sdac-sidebar-section-caret,
body.sdac-theme .sdac-sidebar-subsection-caret {
  color: var(--ui-muted) !important; text-shadow: none !important;
  width: 16px !important; height: 16px !important; border: 0 !important; border-radius: 0 !important;
  font-size: 0 !important; transform: none !important;
}
body.sdac-theme .sdac-sidebar-section-caret::before,
body.sdac-theme .sdac-sidebar-subsection-caret::before { content: "+"; font-size: 15px; line-height: 1; }
body.sdac-theme .sdac-sidebar-section[open] > .sdac-sidebar-section-title .sdac-sidebar-section-caret::before,
body.sdac-theme .sdac-sidebar-subsection[open] > .sdac-sidebar-subsection-title .sdac-sidebar-subsection-caret::before { content: "\2212"; }
body.sdac-theme .sdac-sidebar-section-title span:first-child::before,
body.sdac-theme .sdac-sidebar-link::before,
body.sdac-theme .sdac-sidebar-invite::before { content: none !important; display: none !important; }
body.sdac-theme .sdac-sidebar-health {
  color: var(--ui-text) !important; background: var(--ui-raised) !important;
  border: 1px solid var(--ui-border) !important; border-radius: 50rem !important; box-shadow: none !important; font-weight: 500 !important;
}
body.sdac-theme .sdac-sidebar-health.ok { color: var(--ui-success) !important; border-color: var(--ui-success) !important; }
body.sdac-theme .sdac-sidebar-health.warn { color: #997404 !important; border-color: var(--ui-warning) !important; }
html.sdac-dark body.sdac-theme .sdac-sidebar-health.warn { color: #ffda6a !important; }
body.sdac-theme .sdac-sidebar-health.bad { color: var(--ui-danger) !important; border-color: var(--ui-danger) !important; }
body.sdac-theme .sdac-sidebar-warning { color: #664d03 !important; background: #fff3cd !important; border-color: #ffecb5 !important; }
html.sdac-dark body.sdac-theme .sdac-sidebar-warning { color: #ffda6a !important; background: #332701 !important; border-color: #997404 !important; }
body.sdac-theme .sdac-sidebar-invite {
  color: #fff !important; background: var(--ui-primary) !important; border: 1px solid var(--ui-primary) !important;
  border-radius: var(--ui-control-radius) !important; box-shadow: none !important; font-weight: 500 !important;
}
body.sdac-theme .sdac-sidebar-invite:hover { background: var(--ui-primary-hover) !important; filter: none !important; text-decoration: none !important; }
body.sdac-theme .sdac-sidebar-footer { border-top: 1px solid var(--ui-border) !important; }
body.sdac-theme .sdac-server-switcher { background: var(--ui-raised) !important; border: 1px solid var(--ui-border) !important; border-radius: var(--ui-radius) !important; box-shadow: none !important; }
body.sdac-theme .sdac-server-switcher label { color: var(--ui-muted) !important; }
body.sdac-theme .sdac-sidebar-controls button,
body.sdac-theme .sdac-sidebar-controls a { min-height: 36px !important; border-radius: var(--ui-control-radius) !important; }
body.sdac-theme .sdac-sidebar-toggle, body.sdac-theme .sdac-sidebar-home {
  color: var(--ui-link) !important; background: var(--ui-surface) !important;
  border: 1px solid var(--ui-primary) !important; box-shadow: none !important; font-weight: 400 !important;
}
body.sdac-theme .sdac-sidebar-toggle:hover, body.sdac-theme .sdac-sidebar-home:hover, body.sdac-theme .sdac-sidebar-home.active {
  color: #fff !important; background: var(--ui-primary) !important; text-decoration: none !important;
}

/* Old in-page nav bars (pages without the sidebar): a row of small links */
body.sdac-theme .admin-nav, body.sdac-theme main > nav {
  background: transparent !important; border: 0 !important; border-bottom: 1px solid var(--ui-border) !important;
  border-radius: 0 !important; box-shadow: none !important; padding: 0 0 .75rem !important;
  justify-content: flex-start !important; flex-wrap: wrap; gap: 1rem !important; font-size: .875rem;
}
body.sdac-theme .admin-nav a, body.sdac-theme main > nav a { border-radius: 0 !important; background: transparent !important; }

/* Forms */
body.sdac-theme input:not([type="checkbox"]):not([type="radio"]):not([type="file"]):not([type="range"]):not([type="color"]),
body.sdac-theme select, body.sdac-theme textarea {
  min-height: 38px; padding: .375rem .75rem !important;
  color: var(--ui-text) !important; background-color: var(--ui-input-bg) !important; background-image: none;
  border: 1px solid var(--ui-border) !important; border-radius: var(--ui-control-radius) !important;
  box-shadow: none !important; font: inherit !important; font-size: 1rem !important;
  transition: border-color .15s ease-in-out, box-shadow .15s ease-in-out;
}
body.sdac-theme select { padding-right: 2.25rem !important; appearance: none; -webkit-appearance: none;
  background-image: url("data:image/svg+xml,%3csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3e%3cpath fill='none' stroke='%236c757d' stroke-linecap='round' stroke-linejoin='round' stroke-width='2' d='m2 5 6 6 6-6'/%3e%3c/svg%3e") !important;
  background-repeat: no-repeat !important; background-position: right .75rem center !important; background-size: 16px 12px !important; }
body.sdac-theme select[multiple] { background-image: none !important; padding-right: .75rem !important; }
body.sdac-theme input:focus, body.sdac-theme select:focus, body.sdac-theme textarea:focus {
  border-color: #86b7fe !important; outline: 0 !important; box-shadow: 0 0 0 .25rem rgba(13, 110, 253, .25) !important;
}
body.sdac-theme textarea { min-height: 96px; }
body.sdac-theme input::placeholder, body.sdac-theme textarea::placeholder { color: var(--ui-muted) !important; opacity: 1; }
body.sdac-theme input[type="file"] { color: var(--ui-text) !important; }
body.sdac-theme input[type="file"]::file-selector-button {
  color: var(--ui-text); background: var(--ui-raised); border: 1px solid var(--ui-border);
  border-radius: var(--ui-control-radius); padding: .375rem .75rem; margin-right: .75rem; cursor: pointer;
}
body.sdac-theme label { color: var(--ui-text); font-weight: 400; }
body.sdac-theme fieldset { border: 1px solid var(--ui-border) !important; border-radius: var(--ui-radius) !important; }
body.sdac-theme legend { color: var(--ui-text) !important; font-size: 1rem; font-weight: 500; }
body.sdac-theme :is(input, select, textarea, button, a) { accent-color: var(--ui-primary); }

/* Buttons: blue primary, grey outline secondary, red danger */
body.sdac-theme button, body.sdac-theme input[type="submit"],
body.sdac-theme input[type="button"], body.sdac-theme .button,
body.sdac-theme a.button, body.sdac-theme a.btn {
  min-height: 38px; padding: .375rem .75rem !important;
  color: #fff !important; background: var(--ui-primary) !important; background-image: none !important;
  border: 1px solid var(--ui-primary) !important; border-radius: var(--ui-control-radius) !important;
  box-shadow: none !important; font: inherit !important; font-size: 1rem !important; font-weight: 400 !important;
  text-shadow: none !important; letter-spacing: 0 !important; text-decoration: none !important; cursor: pointer;
  transition: color .15s ease-in-out, background-color .15s ease-in-out, border-color .15s ease-in-out, box-shadow .15s ease-in-out !important;
}
body.sdac-theme button:hover, body.sdac-theme input[type="submit"]:hover,
body.sdac-theme input[type="button"]:hover, body.sdac-theme .button:hover,
body.sdac-theme a.button:hover, body.sdac-theme a.btn:hover {
  color: #fff !important; background: var(--ui-primary-hover) !important; border-color: #0a58ca !important;
  transform: none !important; box-shadow: none !important; filter: none !important;
}
body.sdac-theme button:disabled, body.sdac-theme input[type="submit"]:disabled { opacity: .65; cursor: default; }
body.sdac-theme button.secondary, body.sdac-theme .button.secondary, body.sdac-theme a.button.secondary,
body.sdac-theme button.ghost, body.sdac-theme button.link-button, body.sdac-theme button[aria-label="Close"] {
  color: var(--ui-muted) !important; background: transparent !important; border-color: var(--ui-muted) !important;
}
body.sdac-theme button.secondary:hover, body.sdac-theme .button.secondary:hover, body.sdac-theme a.button.secondary:hover,
body.sdac-theme button.ghost:hover, body.sdac-theme button.link-button:hover, body.sdac-theme button[aria-label="Close"]:hover {
  color: #fff !important; background: #6c757d !important; border-color: #6c757d !important;
}
body.sdac-theme button.danger, body.sdac-theme .button.danger, body.sdac-theme a.button.danger,
body.sdac-theme button.delete, body.sdac-theme button.remove, body.sdac-theme .danger-button {
  color: #fff !important; background: var(--ui-danger) !important; border-color: var(--ui-danger) !important;
}
body.sdac-theme button.danger:hover, body.sdac-theme .button.danger:hover, body.sdac-theme a.button.danger:hover,
body.sdac-theme button.delete:hover, body.sdac-theme button.remove:hover, body.sdac-theme .danger-button:hover {
  background: #bb2d3b !important; border-color: #b02a37 !important;
}
body.sdac-theme button.success, body.sdac-theme .button.success { color: #fff !important; background: var(--ui-success) !important; border-color: var(--ui-success) !important; }

/* Tables: plain rows with a light header, like Bootstrap's .table */
body.sdac-theme table {
  color: var(--ui-text) !important; background: var(--ui-surface) !important;
  border: 1px solid var(--ui-border) !important; border-radius: var(--ui-radius) !important;
  border-collapse: separate !important; border-spacing: 0 !important; overflow: hidden;
  box-shadow: var(--ui-shadow-sm) !important; font-size: .875rem;
}
body.sdac-theme th, body.sdac-theme thead th {
  color: var(--ui-text) !important; background: var(--ui-head-bg) !important;
  font-weight: 600 !important; text-align: left; text-transform: none !important; letter-spacing: 0 !important;
}
body.sdac-theme td, body.sdac-theme th {
  border-color: var(--ui-border) !important; border-width: 0 0 1px 0 !important; border-style: solid !important;
  padding: .5rem .75rem !important; overflow-wrap: break-word;
}
body.sdac-theme tbody tr:last-child td { border-bottom-width: 0 !important; }
body.sdac-theme td { background: transparent !important; }
body.sdac-theme tbody tr:nth-of-type(odd) td { background: rgba(0, 0, 0, .02) !important; }
html.sdac-dark body.sdac-theme tbody tr:nth-of-type(odd) td { background: rgba(255, 255, 255, .03) !important; }
body.sdac-theme tbody tr, body.sdac-theme tbody tr:hover { background: transparent !important; transform: none !important; }
body.sdac-theme tbody tr:hover td { background: var(--ui-hover) !important; }

/* Media, badges, status */
body.sdac-theme img { max-width: 100%; }
body.sdac-theme .post img, body.sdac-theme .submission img,
body.sdac-theme .media-preview img { border-radius: var(--ui-control-radius) !important; box-shadow: none !important; }
body.sdac-theme .badge, body.sdac-theme .pill, body.sdac-theme .status-badge, body.sdac-theme .sdac-status {
  display: inline-flex; align-items: center; padding: .35em .65em !important;
  color: #fff !important; background: #6c757d !important;
  border: 0 !important; border-radius: 50rem !important;
  box-shadow: none !important; font-size: .75em !important; font-weight: 700 !important; line-height: 1;
  letter-spacing: 0 !important; text-transform: none !important;
}
body.sdac-theme .stars { color: #f0ad00 !important; }
body.sdac-theme .sdac-range-tabs a { border: 1px solid var(--ui-border) !important; border-radius: var(--ui-control-radius) !important; background: var(--ui-surface) !important; }
body.sdac-theme .sdac-range-tabs a.active { color: #fff !important; background: var(--ui-primary) !important; border-color: var(--ui-primary) !important; }
body.sdac-theme .pagination a, body.sdac-theme .pager a {
  border: 1px solid var(--ui-border) !important; border-radius: var(--ui-control-radius) !important;
  background: var(--ui-surface) !important; padding: .375rem .75rem;
}
body.sdac-theme details > summary { color: var(--ui-text); }

/* Sign-in pages: one narrow card in the middle of the page, like StreamBot's login */
body.sdac-theme main:has(input[type="password"]):not(:has(h2)) {
  max-width: 440px !important; width: 100% !important; margin: 8vh auto 2rem !important;
  padding: 2.5rem 2rem !important;
  background: var(--ui-surface) !important; border: 1px solid var(--ui-border) !important;
  border-radius: var(--ui-radius) !important; box-shadow: 0 1rem 3rem rgba(0, 0, 0, .175) !important;
}
body.sdac-theme main:has(input[type="password"]):not(:has(h2)) h1 { text-align: center !important; font-size: 1.75rem !important; margin-bottom: 1.25rem !important; }
body.sdac-theme main:has(input[type="password"]):not(:has(h2)) label { display: block; margin: .75rem 0 .35rem; }
body.sdac-theme main:has(input[type="password"]):not(:has(h2)) input:not([type="checkbox"]):not([type="radio"]),
body.sdac-theme main:has(input[type="password"]):not(:has(h2)) button[type="submit"],
body.sdac-theme main:has(input[type="password"]):not(:has(h2)) form > button { width: 100%; }
body.sdac-theme main:has(input[type="password"]):not(:has(h2)) button[type="submit"],
body.sdac-theme main:has(input[type="password"]):not(:has(h2)) form > button { margin-top: 1rem; padding: .5rem 1rem !important; font-size: 1.15rem !important; }
body.sdac-theme .oauth { color: #fff !important; background: #5865f2 !important; border-radius: var(--ui-control-radius) !important; }

/* Dark mode toggle in the top right corner, like StreamBot */
.sdac-color-mode-toggle { position: fixed; top: 20px; right: 20px; z-index: 1004; }
body.sdac-theme #sdac-color-mode-button {
  display: inline-flex !important; align-items: center; justify-content: center;
  width: 42px; min-height: 38px; padding: .375rem .75rem !important;
  color: var(--ui-link) !important; background: var(--ui-surface) !important;
  border: 1px solid var(--ui-primary) !important; border-radius: var(--ui-control-radius) !important;
}
body.sdac-theme #sdac-color-mode-button:hover { color: #fff !important; background: var(--ui-primary) !important; }
#sdac-color-mode-button .sdac-icon-sun { display: none; }
html.sdac-dark #sdac-color-mode-button .sdac-icon-sun { display: inline; }
html.sdac-dark #sdac-color-mode-button .sdac-icon-moon { display: none; }

/* Install App button: outlined, like StreamBot's */
body.sdac-theme .sdac-install-app-button {
  color: var(--ui-link) !important; background: var(--ui-surface) !important;
  border: 1px solid var(--ui-primary) !important; border-radius: var(--ui-control-radius) !important;
  box-shadow: var(--ui-shadow) !important; font-weight: 400 !important;
}
body.sdac-theme .sdac-install-app-button:hover { color: #fff !important; background: var(--ui-primary) !important; }

@media (max-width: 900px) {
  body.sdac-theme main { padding-top: 72px !important; padding-left: 16px !important; padding-right: 16px !important; }
  body.sdac-theme h1 { font-size: 1.5rem !important; }
  body.sdac-theme .panel, body.sdac-theme .section, body.sdac-theme .notice { padding: 1rem !important; }
  body.sdac-theme table { display: block; max-width: 100%; overflow-x: auto; }
  .sdac-color-mode-toggle { top: 10px; right: 10px; }
}
@media (prefers-reduced-motion: reduce) {
  body.sdac-theme *, body.sdac-theme *::before, body.sdac-theme *::after { scroll-behavior: auto !important; animation-duration: .01ms !important; transition-duration: .01ms !important; }
}
</style>
"""
