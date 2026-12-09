/**
 * GuardNexa-safety - Admin Panel & Anti-Stalking Audit Dashboard
 */
class SafeGridAdminDashboard {
    constructor() {
        this.init();
    }

    init() {
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) {
            this.fetchDangerZones();
            return;
        }
        this.fetchMetrics();
        this.fetchAuditLogs();
        this.fetchDangerZones();
    }

    async fetchMetrics() {
        try {
            const res = await fetch("/api/admin/metrics");
            if (!res.ok) return;
            const data = await res.json();
            this.renderMetrics(data);
        } catch (e) {
            console.error("Failed to fetch admin metrics:", e);
        }
    }

    async fetchAuditLogs() {
        try {
            const res = await fetch("/api/admin/audit-logs?limit=30");
            if (!res.ok) return;
            const data = await res.json();
            this.renderAuditLogs(data.audit_logs || []);
        } catch (e) {
            console.error("Failed to fetch audit logs:", e);
        }
    }

    async fetchDangerZones() {
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
        try {
            const res = await fetch("/api/zones/danger");
            if (!res.ok) return;
            const data = await res.json();
            this.renderDangerZones(data.danger_zones || []);
        } catch (e) {
            console.error("Failed to fetch danger zones:", e);
        }
    }

    renderMetrics(metrics) {
        const setVal = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.innerText = val;
        };

        setVal("admin-metric-users", metrics.total_registered_users || 4);
        setVal("admin-metric-devices", metrics.active_monitored_devices || 1);
        setVal("admin-metric-panics", metrics.active_panic_events || 0);
        setVal("admin-metric-audits", metrics.audit_trail_events || 12);
    }

    renderAuditLogs(logs) {
        const listEl = document.getElementById("admin-audit-table-body");
        if (!listEl) return;

        if (logs.length === 0) {
            listEl.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-xs text-gray-500">No audit events recorded yet.</td></tr>`;
            return;
        }

        listEl.innerHTML = logs.map(l => {
            const timeStr = new Date(l.timestamp).toLocaleString();
            return `
                <tr class="border-b border-gray-800/60 hover:bg-gray-800/30 text-xs">
                    <td class="py-2.5 px-3 font-mono text-gray-400">${timeStr}</td>
                    <td class="py-2.5 px-3 font-bold text-gray-200">${l.actor_name || l.actor_id}</td>
                    <td class="py-2.5 px-3 text-indigo-400 font-mono text-[11px]">${l.action}</td>
                    <td class="py-2.5 px-3 text-gray-300">${l.target_user_name || l.target_user_id}</td>
                    <td class="py-2.5 px-3 text-gray-400 text-[11px]">${l.details || '—'}</td>
                </tr>
            `;
        }).join('');
    }

    renderDangerZones(zones) {
        const listEl = document.getElementById("admin-danger-zones-list");
        if (!listEl) return;

        listEl.innerHTML = zones.map(z => `
            <div class="p-3 bg-gray-800/40 rounded-lg border border-gray-700/60 text-xs mb-2">
                <div class="flex items-center justify-between mb-1">
                    <span class="font-bold text-red-400 flex items-center">⚠️ ${z.name}</span>
                    <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-red-950 text-red-300 border border-red-800">${z.risk_level}</span>
                </div>
                <div class="text-gray-300 mb-1">${z.reason}</div>
                <div class="text-[10px] text-gray-500 font-mono flex items-center justify-between">
                    <span>Radius: ${z.radius_meters}m</span>
                    <span>Source: ${z.source}</span>
                </div>
            </div>
        `).join('');
    }
}

window.sgAdmin = new SafeGridAdminDashboard();
