/**
 * GuardNexa-safety - Main SPA Router, Portal Coordinator & Toast Notification System
 */

// Global Non-Blocking Toast Notification System (Replaces disruptive browser alert() popups)
window.showToast = function(message, type = 'info', duration = 3500) {
    let container = document.getElementById('sg-toast-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'sg-toast-container';
        container.className = 'fixed top-4 right-4 z-[9999] flex flex-col gap-2 pointer-events-none max-w-sm w-full px-3';
        document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    const borderStyles = {
        success: 'border-emerald-500 bg-gray-900/95 text-emerald-300 shadow-emerald-900/30',
        error: 'border-red-500 bg-gray-900/95 text-red-300 shadow-red-900/30',
        warning: 'border-amber-500 bg-gray-900/95 text-amber-300 shadow-amber-900/30',
        info: 'border-indigo-500 bg-gray-900/95 text-indigo-200 shadow-indigo-900/30'
    };
    const icons = {
        success: '✅',
        error: '🚨',
        warning: '⚠️',
        info: '🛡️'
    };
    const styleClass = borderStyles[type] || borderStyles.info;
    const icon = icons[type] || '🛡️';

    toast.className = `pointer-events-auto flex items-start gap-2.5 p-3.5 rounded-2xl border-2 shadow-2xl backdrop-blur-md text-xs font-semibold transform transition-all duration-300 translate-y-[-10px] opacity-0 ${styleClass}`;
    toast.innerHTML = `
        <span class="text-base flex-shrink-0">${icon}</span>
        <div class="flex-1 leading-snug break-words">${message}</div>
        <button onclick="this.parentElement.remove()" class="text-gray-400 hover:text-white text-xs ml-1 flex-shrink-0">✕</button>
    `;

    container.appendChild(toast);
    requestAnimationFrame(() => {
        toast.classList.remove('translate-y-[-10px]', 'opacity-0');
        toast.classList.add('translate-y-0', 'opacity-100');
    });

    setTimeout(() => {
        toast.classList.add('opacity-0', 'translate-y-[-10px]');
        setTimeout(() => toast.remove(), 300);
    }, duration);
};

// 1-Click Direct Cellular Dialers (Zero modals, direct tel URI)
window.callPoliceEmergency = function() {
    console.log("[GuardNexa-safety Emergency] Dialing Police 100 directly...");
    window.showToast("🚨 Dialing Police Emergency: 100...", "error", 3000);
    window.location.href = "tel:100";
};

window.callFatherEmergency = function() {
    let parentNum = "+917010569306";
    try {
        const u = JSON.parse(localStorage.getItem("safegrid_custom_user") || localStorage.getItem("safegrid_session") || "null");
        if (u && (u.parent_whatsapp || u.primary_phone)) {
            parentNum = u.parent_whatsapp || u.primary_phone;
        }
    } catch (e) {}
    const clean = parentNum.replace(/[^0-9+]/g, "");
    console.log(`[GuardNexa-safety Emergency] Dialing Parent (${clean}) directly...`);
    window.showToast(`📞 Dialing Parent (${parentNum})...`, "info", 3000);
    window.location.href = `tel:${clean}`;
};

class SafeGridApp {
    constructor() {
        this.currentTab = "mobile"; // mobile (child), parent, map, scenarios, admin
        this.init();
    }

    init() {
        document.addEventListener("DOMContentLoaded", () => {
            this.setupTabNavigation();
            this.detectInitialRoute();
            this.checkDatabaseConnection();
            setInterval(() => this.checkDatabaseConnection(), 20000);

            setTimeout(() => {
                if (window.sgMap) window.sgMap.init();
            }, 300);
        });

        window.addEventListener("hashchange", () => {
            this.handleHashRoute();
        });
    }

    detectInitialRoute() {
        const path = window.location.pathname.toLowerCase();
        const hash = window.location.hash.toLowerCase();

        if (path.includes("child") || hash === "#child" || hash === "#mobile") {
            this.switchTab("mobile");
        } else if (path.includes("parent") || hash === "#parent" || hash === "#split") {
            this.switchTab("parent");
        } else if (hash === "#map") {
            this.switchTab("map");
        } else if (hash === "#scenarios") {
            this.switchTab("scenarios");
        } else if (hash === "#admin") {
            this.switchTab("admin");
        } else {
            try {
                const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || localStorage.getItem("safegrid_session") || "null");
                if (session && session.role === "PARENT") {
                    this.switchTab("parent");
                } else {
                    this.switchTab("mobile");
                }
            } catch (e) {
                this.switchTab("mobile");
            }
        }
    }

    handleHashRoute() {
        const hash = window.location.hash.toLowerCase();
        if (hash === "#child" || hash === "#mobile") {
            this.switchTab("mobile");
        } else if (hash === "#parent" || hash === "#split") {
            this.switchTab("parent");
        } else if (hash === "#map") {
            this.switchTab("map");
        } else if (hash === "#scenarios") {
            this.switchTab("scenarios");
        } else if (hash === "#admin") {
            this.switchTab("admin");
        }
    }

    setupTabNavigation() {
        const tabs = document.querySelectorAll(".nav-tab-btn");
        tabs.forEach(btn => {
            btn.addEventListener("click", () => {
                const target = btn.getAttribute("data-tab");
                this.switchTab(target);
            });
        });
    }

    switchTab(tabName) {
        if (tabName === "child") tabName = "mobile";
        if (tabName === "split") tabName = "parent";
        this.currentTab = tabName;

        try {
            if (tabName === "mobile") window.location.hash = "child";
            else if (tabName === "parent") window.location.hash = "parent";
            else if (tabName === "map") window.location.hash = "map";
            else if (tabName === "scenarios") window.location.hash = "scenarios";
            else if (tabName === "admin") window.location.hash = "admin";
        } catch (e) {}

        document.querySelectorAll(".nav-tab-btn").forEach(btn => {
            const btnTarget = btn.getAttribute("data-tab");
            const isMatch = btnTarget === tabName || (tabName === "mobile" && btnTarget === "child");
            btn.classList.toggle("bg-indigo-600", isMatch);
            btn.classList.toggle("text-white", isMatch);
            btn.classList.toggle("text-gray-400", !isMatch);
            btn.classList.toggle("hover:bg-gray-800", !isMatch);
            if (btnTarget === "child" || btnTarget === "mobile") {
                btn.classList.toggle("ring-2", isMatch);
                btn.classList.toggle("ring-emerald-400/50", isMatch);
            }
            if (btnTarget === "parent") {
                btn.classList.toggle("ring-2", isMatch);
                btn.classList.toggle("ring-sky-400/50", isMatch);
            }
            if (btnTarget === "map") {
                btn.classList.toggle("ring-2", isMatch);
                btn.classList.toggle("ring-indigo-400/50", isMatch);
            }
        });

        const splitView = document.getElementById("view-split");
        const scenariosView = document.getElementById("view-scenarios");
        const adminView = document.getElementById("view-admin");
        const mobileCol = document.getElementById("col-mobile-simulator");
        const parentCol = document.getElementById("col-parent-dashboard");
        const observerBadge = document.getElementById("child-observer-badge");
        const parentSections = document.querySelectorAll(".parent-only-section");
        const mapCard = document.getElementById("map-card-container");
        const mapCanvas = document.getElementById("safegrid-map");
        const sirenHud = document.getElementById("parent-siren-hud");

        if (tabName === "mobile") {
            // STRICT CHILD PORTAL ONLY: No Parent Portal, No Map, No Parent Alarm
            if (splitView) splitView.classList.remove("hidden");
            if (scenariosView) scenariosView.classList.add("hidden");
            if (adminView) adminView.classList.add("hidden");
            if (mobileCol) {
                mobileCol.classList.remove("hidden");
                mobileCol.className = "col-span-12 flex flex-col items-center justify-center w-full max-w-md mx-auto";
            }
            if (parentCol) parentCol.classList.add("hidden");
            if (observerBadge) observerBadge.classList.add("hidden");
            if (sirenHud) sirenHud.classList.add("hidden");
            if (window.sgParent) window.sgParent.stopContinuousSiren();
        } else if (tabName === "parent") {
            // PARENT OBSERVER PORTAL: Shows BOTH separated Child Observer View & Parent Dashboard
            if (splitView) splitView.classList.remove("hidden");
            if (scenariosView) scenariosView.classList.add("hidden");
            if (adminView) adminView.classList.add("hidden");
            if (mobileCol) {
                mobileCol.classList.remove("hidden");
                mobileCol.className = "lg:col-span-4 flex flex-col items-center";
            }
            if (observerBadge) observerBadge.classList.remove("hidden");
            if (parentCol) {
                parentCol.classList.remove("hidden");
                parentCol.className = "lg:col-span-8 space-y-4";
            }
            parentSections.forEach(el => {
                if (el.id !== "emergency-mode-hud" && el.id !== "parent-unreachable-drawer") {
                    el.classList.remove("hidden");
                }
            });
            if (mapCard) mapCard.classList.remove("hidden");
            if (mapCanvas) {
                mapCanvas.classList.remove("h-[580px]");
                mapCanvas.classList.add("h-[400px]");
            }
            if (window.sgParent) window.sgParent.fetchFullStatus();
            if (window.sgMap) window.sgMap.locateParentDevice(true);
        } else if (tabName === "map") {
            // DEDICATED FULL-WIDTH MAP NAVIGATION VIEW (Child, Parent & All Nearby Police Stations)
            if (splitView) splitView.classList.remove("hidden");
            if (scenariosView) scenariosView.classList.add("hidden");
            if (adminView) adminView.classList.add("hidden");
            if (mobileCol) mobileCol.classList.add("hidden");
            if (observerBadge) observerBadge.classList.add("hidden");
            if (parentCol) {
                parentCol.classList.remove("hidden");
                parentCol.className = "col-span-12 w-full space-y-4";
            }
            parentSections.forEach(el => el.classList.add("hidden"));
            if (mapCard) mapCard.classList.remove("hidden");
            if (mapCanvas) {
                mapCanvas.classList.remove("h-[400px]");
                mapCanvas.classList.add("h-[580px]");
            }
            if (window.sgMap) {
                window.sgMap.init();
                window.sgMap.locateParentDevice(true);
                window.sgMap.loadNearbyPoliceStations();
            }
        } else if (tabName === "scenarios") {
            if (splitView) splitView.classList.add("hidden");
            if (scenariosView) scenariosView.classList.remove("hidden");
            if (adminView) adminView.classList.add("hidden");
        } else if (tabName === "admin") {
            if (splitView) splitView.classList.add("hidden");
            if (scenariosView) scenariosView.classList.add("hidden");
            if (adminView) adminView.classList.remove("hidden");
        }

        // Trigger Leaflet map resize fix when switching tabs
        setTimeout(() => {
            if (window.sgMap && window.sgMap.map && (tabName === "parent" || tabName === "map")) {
                window.sgMap.map.invalidateSize();
                window.sgMap.recenter();
            }
        }, 150);
    }

    async checkDatabaseConnection() {
        try {
            const res = await fetch("/api/admin/database-status");
            if (!res.ok) return;
            const data = await res.json();
            const badge = document.getElementById("header-db-status-badge");
            if (badge) {
                const isSupabaseOk = data.supabase && data.supabase.connected;
                const statusDot = isSupabaseOk ? "🟢" : "🟡";
                const text = isSupabaseOk ? "SQLite & Supabase Cloud Connected" : "SQLite Active (Supabase Standby)";
                badge.innerHTML = `
                    <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
                    <span class="text-[10px] font-bold text-emerald-300">${statusDot} ${text}</span>
                `;
                badge.title = `SQLite: ${data.sqlite?.table_count} tables (${data.sqlite?.mode}) | Supabase Cloud: ${data.supabase?.project_id} (5 Synced Tables)`;
            }
        } catch (e) {
            console.warn("DB status check:", e);
        }
    }
}

window.sgApp = new SafeGridApp();
