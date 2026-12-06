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
    console.log("[GuardNexa-safety Emergency] Dialing Father (+91 7010569306) directly...");
    window.showToast("📞 Dialing Father (+91 7010569306)...", "info", 3000);
    window.location.href = "tel:+917010569306";
};

class SafeGridApp {
    constructor() {
        this.currentTab = "split"; // split, child (or mobile), parent, scenarios, admin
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
        } else if (path.includes("parent") || hash === "#parent") {
            this.switchTab("parent");
        } else if (hash === "#scenarios") {
            this.switchTab("scenarios");
        } else if (hash === "#admin") {
            this.switchTab("admin");
        } else if (window.innerWidth < 768) {
            // On mobile phones by default, start cleanly in Child Portal if USER, or Parent Portal if PARENT
            try {
                const session = JSON.parse(localStorage.getItem("safegrid_session") || "null");
                if (session && session.role === "PARENT") {
                    this.switchTab("parent");
                } else {
                    this.switchTab("mobile");
                }
            } catch (e) {
                this.switchTab("mobile");
            }
        } else {
            this.switchTab("split");
        }
    }

    handleHashRoute() {
        const hash = window.location.hash.toLowerCase();
        if (hash === "#child" || hash === "#mobile") {
            this.switchTab("mobile");
        } else if (hash === "#parent") {
            this.switchTab("parent");
        } else if (hash === "#split") {
            this.switchTab("split");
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
        // Normalize alias
        if (tabName === "child") tabName = "mobile";
        this.currentTab = tabName;

        // Update active hash
        try {
            if (tabName === "mobile") window.location.hash = "child";
            else if (tabName === "parent") window.location.hash = "parent";
            else if (tabName === "split") window.location.hash = "split";
            else if (tabName === "scenarios") window.location.hash = "scenarios";
            else if (tabName === "admin") window.location.hash = "admin";
        } catch (e) {}

        // Update nav button styles (both desktop header and mobile bar)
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
        });

        const splitView = document.getElementById("view-split");
        const scenariosView = document.getElementById("view-scenarios");
        const adminView = document.getElementById("view-admin");
        const mobileCol = document.getElementById("col-mobile-simulator");
        const parentCol = document.getElementById("col-parent-dashboard");

        if (tabName === "split") {
            if (splitView) splitView.classList.remove("hidden");
            if (scenariosView) scenariosView.classList.add("hidden");
            if (adminView) adminView.classList.add("hidden");
            if (mobileCol) {
                mobileCol.classList.remove("hidden");
                mobileCol.className = "lg:col-span-4 flex flex-col items-center";
            }
            if (parentCol) {
                parentCol.classList.remove("hidden");
                parentCol.className = "lg:col-span-8 space-y-4";
            }
        } else if (tabName === "parent") {
            // DEDICATED FULL PARENT MONITORING DASHBOARD (NO CHILD PHONE SIMULATOR)
            if (splitView) splitView.classList.remove("hidden");
            if (scenariosView) scenariosView.classList.add("hidden");
            if (adminView) adminView.classList.add("hidden");
            if (mobileCol) mobileCol.classList.add("hidden");
            if (parentCol) {
                parentCol.classList.remove("hidden");
                parentCol.className = "col-span-12 w-full space-y-4";
            }
        } else if (tabName === "mobile") {
            // DEDICATED USER / CHILD MOBILE APP (NO PARENT DASHBOARD / MAPS)
            if (splitView) splitView.classList.remove("hidden");
            if (scenariosView) scenariosView.classList.add("hidden");
            if (adminView) adminView.classList.add("hidden");
            if (mobileCol) {
                mobileCol.classList.remove("hidden");
                mobileCol.className = "col-span-12 flex flex-col items-center justify-center w-full max-w-md mx-auto";
            }
            if (parentCol) parentCol.classList.add("hidden");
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
            if (window.sgMap && window.sgMap.map) {
                window.sgMap.map.invalidateSize();
                window.sgMap.recenter();
            }
        }, 120);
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
