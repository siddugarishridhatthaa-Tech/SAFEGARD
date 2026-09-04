/**
 * SafeGrid - Main SPA Router & Tab Coordinator
 */
class SafeGridApp {
    constructor() {
        this.currentTab = "split"; // split, mobile, parent, admin, scenarios
        this.init();
    }

    init() {
        document.addEventListener("DOMContentLoaded", () => {
            this.setupTabNavigation();
            setTimeout(() => {
                if (window.sgMap) window.sgMap.init();
            }, 300);
        });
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
        this.currentTab = tabName;

        // Update nav button styles
        document.querySelectorAll(".nav-tab-btn").forEach(btn => {
            const isMatch = btn.getAttribute("data-tab") === tabName;
            btn.classList.toggle("bg-indigo-600", isMatch);
            btn.classList.toggle("text-white", isMatch);
            btn.classList.toggle("text-gray-400", !isMatch);
            btn.classList.toggle("hover:bg-gray-800", !isMatch);
        });

        // Toggle view containers
        const views = ["split", "mobile", "parent", "admin", "scenarios"];
        views.forEach(v => {
            const el = document.getElementById(`view-${v}`);
            if (el) el.classList.toggle("hidden", v !== tabName);
        });

        // Trigger Leaflet map resize fix when switching tabs
        setTimeout(() => {
            if (window.sgMap && window.sgMap.map) {
                window.sgMap.map.invalidateSize();
                window.sgMap.recenter();
            }
        }, 150);
    }
}

window.sgApp = new SafeGridApp();
