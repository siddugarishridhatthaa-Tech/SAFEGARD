/**
 * GuardNexa-safety - Demo Controller & 9-Scenario Switchboard
 */
class SafeGridDemoController {
    constructor() {
        this.scenarios = [
            { id: 1, title: "1. Safe at Home", tag: "SAFE_ZONE", icon: "🏠", desc: "User is inside configured Home zone with 85% battery and WiFi.", color: "border-emerald-500" },
            { id: 2, title: "2. Leaves Home", tag: "TRANSIT", icon: "🚗", desc: "User departs safe zone and travels along 2nd Avenue.", color: "border-blue-500" },
            { id: 3, title: "3. Enters Danger Zone", tag: "HIGH_RISK", icon: "⚠️", desc: "User enters Industrial Transit Hub. Elevated risk alert sent to parent.", color: "border-red-500" },
            { id: 4, title: "4. Battery Drops to 5%", tag: "LOW_BATTERY", icon: "🔋", desc: "Critical battery warning transmitted before potential shutdown.", color: "border-amber-500" },
            { id: 5, title: "5. Battery Shutdown / Offline", tag: "UNREACHABLE", icon: "💀", desc: "Phone stops transmitting. System displays 'Possible Battery Shutdown' with Last Known Data.", color: "border-orange-500" },
            { id: 6, title: "6. Panic Mode Activated", tag: "EMERGENCY", icon: "🔴", desc: "3-second deliberate hold activates Emergency Mode with pulse HUD & Stage 1 escalation.", color: "border-red-600" },
            { id: 7, title: "7. Crowd Confirmation", tag: "CROWD_MESH", icon: "📡", desc: "Anonymized GuardNexa-safety mesh detects 3 nearby participating beacons in sector.", color: "border-indigo-500" },
            { id: 8, title: "8. Phone Reconnects & Syncs", tag: "ONLINE_SYNC", icon: "⚡", desc: "Phone charges to 45%, returns online, and flushes queued offline events.", color: "border-emerald-500" },
            { id: 9, title: "9. 'I\\'m Safe' Check-in", tag: "USER_CHECKIN", icon: "🟢", desc: "User checks in at college library. Parent receives instant green badge.", color: "border-teal-500" }
        ];
        this.activeScenarioId = 1;
        this.init();
    }

    init() {
        this.renderScenarioList();
    }

    renderScenarioList() {
        const container = document.getElementById("demo-scenarios-grid");
        if (!container) return;

        container.innerHTML = this.scenarios.map(s => {
            const isActive = s.id === this.activeScenarioId;
            return `
                <div class="p-3 rounded-xl border ${isActive ? `${s.color} bg-gray-800/80 shadow-lg ring-1 ring-white/20` : 'border-gray-800 bg-gray-900/50 hover:bg-gray-800/40'} cursor-pointer transition-all flex flex-col justify-between" onclick="window.sgDemo.runScenario(${s.id})">
                    <div>
                        <div class="flex items-center justify-between mb-1.5">
                            <span class="font-bold text-xs text-white flex items-center"><span class="mr-1.5 text-base">${s.icon}</span> ${s.title}</span>
                            <span class="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-gray-800 text-gray-300">${s.tag}</span>
                        </div>
                        <p class="text-[11px] text-gray-400 leading-snug">${s.desc}</p>
                    </div>
                    <div class="mt-3 flex items-center justify-between pt-2 border-t border-gray-800/50">
                        <span class="text-[10px] text-indigo-400 font-semibold">${isActive ? '● ACTIVE STATE' : 'Tap to Trigger'}</span>
                        <button class="px-2.5 py-1 text-[11px] font-bold rounded-lg ${isActive ? 'bg-indigo-600 text-white' : 'bg-gray-800 text-gray-300 hover:bg-gray-700'}">Run ▶</button>
                    </div>
                </div>
            `;
        }).join('');
    }

    async runScenario(id) {
        this.activeScenarioId = id;
        this.renderScenarioList();

        const descBadge = document.getElementById("scenario-narrative-banner");
        const found = this.scenarios.find(s => s.id === id);
        if (descBadge && found) {
            descBadge.classList.remove("hidden");
            descBadge.innerHTML = `<span class="font-bold text-white mr-1">${found.icon} ${found.title}:</span> <span class="text-gray-300">${found.desc}</span>`;
        }

        try {
            const res = await fetch(`/api/demo/trigger/${id}`, { method: "POST" });
            const data = await res.json();
            console.log(`[GuardNexa-safety Demo] Scenario ${id} executed successfully.`, data);
        } catch (e) {
            console.error("Failed to run demo scenario:", e);
        }
    }
}

window.sgDemo = new SafeGridDemoController();
