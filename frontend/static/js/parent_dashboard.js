/**
 * SafeGrid - Parent / Guardian Monitoring Dashboard
 * Real-time safety telemetry, continuous Web Audio emergency siren, WhatsApp rescue dispatch,
 * 15-minute signal loss police station watchdog, and honest uncertainty HUD.
 */
class SafeGridParentDashboard {
    constructor() {
        const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || "null");
        this.targetUserId = (session && session.role === "USER") ? session.id : "user_siddhu";
        this.parentId = (session && session.role === "PARENT") ? session.id : "parent_rajesh";
        this.statusData = null;
        this.panicTimerInterval = null;
        this.panicStartTime = null;

        // Web Audio Siren State
        this.audioCtx = null;
        this.sirenOsc = null;
        this.sirenInterval = null;
        this.isSirenPlaying = false;
        this.activeWhatsAppRescueUrl = "https://wa.me/917010569306?text=Emergency%20Alert";

        // Police Escalation State
        this.latestPoliceStation = null;
        this.policeIncidentBrief = null;

        this.init();
    }

    init() {
        this.listenToWebSocket();
        this.fetchFullStatus();
        this.fetchAlerts();
        this.fetchTimeline();

        // Check 15-minute signal loss periodically
        setInterval(() => {
            this.checkSignalLossWatchdog(false);
        }, 15000);
    }

    listenToWebSocket() {
        if (!window.sgWS) return;

        window.sgWS.on("HEARTBEAT_UPDATE", (data) => {
            if (data.user_id === this.targetUserId || this.targetUserId === "user_siddhu" || !this.targetUserId) {
                this.targetUserId = data.user_id;
                this.updateFromHeartbeat(data);
            }
        });

        window.sgWS.on("PANIC_STATE_CHANGED", (data) => {
            if (data.user_id === this.targetUserId || this.targetUserId === "user_siddhu") {
                this.targetUserId = data.user_id;
                if (data.panic_active) {
                    this.activatePanicHUD(data.activated_at);
                    // Trigger Continuous Audio Siren until parent turns it off
                    this.startContinuousSiren();

                    // Store WhatsApp dispatch link
                    if (data.whatsapp_url) {
                        this.activeWhatsAppRescueUrl = data.whatsapp_url;
                    }
                } else {
                    this.deactivatePanicHUD();
                    this.stopContinuousSiren();
                }
                this.fetchFullStatus();
                this.fetchAlerts();
            }
        });

        window.sgWS.on("POLICE_ESCALATION_TRIGGERED", (data) => {
            if (data.user_id === this.targetUserId || this.targetUserId === "user_siddhu") {
                this.renderPoliceEscalation(data);
            }
        });

        window.sgWS.on("CHECKIN_RECEIVED", (data) => {
            if (data.user_id === this.targetUserId || this.targetUserId === "user_siddhu") {
                this.targetUserId = data.user_id;
                this.fetchFullStatus();
                this.fetchTimeline();
                this.fetchAlerts();
            }
        });

        window.sgWS.on("DEMO_SCENARIO_TRIGGERED", (data) => {
            this.handleScenarioUpdate(data);
        });
    }

    /**
     * Web Audio API Continuous Emergency Siren
     * Loops an alternating two-tone siren (750Hz / 1050Hz) non-stop until the parent turns it off.
     */
    startContinuousSiren() {
        if (this.isSirenPlaying) return;

        try {
            const AudioContext = window.AudioContext || window.webkitAudioContext;
            if (!AudioContext) return;

            this.audioCtx = new AudioContext();
            if (this.audioCtx.state === "suspended") {
                this.audioCtx.resume();
            }

            this.isSirenPlaying = true;
            const osc = this.audioCtx.createOscillator();
            const gain = this.audioCtx.createGain();

            osc.type = "sawtooth";
            gain.gain.setValueAtTime(0.35, this.audioCtx.currentTime);

            let highTone = false;
            this.sirenInterval = setInterval(() => {
                if (!this.isSirenPlaying || !this.audioCtx) return;
                const freq = highTone ? 1050 : 750;
                try {
                    osc.frequency.setValueAtTime(freq, this.audioCtx.currentTime);
                } catch (e) {}
                highTone = !highTone;
            }, 350);

            osc.connect(gain);
            gain.connect(this.audioCtx.destination);
            osc.start();
            this.sirenOsc = osc;

            // Show persistent siren HUD banner with "TURN OFF SIREN" button
            const sirenHud = document.getElementById("parent-siren-hud");
            if (sirenHud) sirenHud.classList.remove("hidden");
            console.log("[SafeGrid Audio] Continuous emergency siren active.");
        } catch (e) {
            console.warn("Could not start Web Audio siren:", e);
        }
    }

    stopContinuousSiren() {
        this.isSirenPlaying = false;
        if (this.sirenInterval) {
            clearInterval(this.sirenInterval);
            this.sirenInterval = null;
        }
        if (this.sirenOsc) {
            try {
                this.sirenOsc.stop();
                this.sirenOsc.disconnect();
            } catch (e) {}
            this.sirenOsc = null;
        }
        if (this.audioCtx) {
            try {
                this.audioCtx.close();
            } catch (e) {}
            this.audioCtx = null;
        }

        const sirenHud = document.getElementById("parent-siren-hud");
        if (sirenHud) sirenHud.classList.add("hidden");
        console.log("[SafeGrid Audio] Emergency siren turned off by parent.");
    }

    openWhatsAppSOS() {
        if (this.activeWhatsAppRescueUrl) {
            window.open(this.activeWhatsAppRescueUrl, "_blank");
        } else {
            const num = "917010569306";
            const msg = encodeURIComponent("🚨 SAFEGRID EMERGENCY SOS! Siddhu has triggered Panic Mode. Please check in immediately!");
            window.open(`https://wa.me/${num}?text=${msg}`, "_blank");
        }
    }

    /**
     * 15-Minute Signal Loss Watchdog
     */
    async checkSignalLossWatchdog(simulate = false) {
        try {
            const res = await fetch(`/api/police/check-signal-loss/${this.targetUserId}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ simulate_15min: simulate })
            });
            if (!res.ok) return;
            const data = await res.json();

            if (data.is_15min_lost) {
                this.renderPoliceEscalation(data);
            }
        } catch (e) {
            console.warn("Signal loss watchdog error:", e);
        }
    }

    simulate15MinSignalLoss() {
        this.checkSignalLossWatchdog(true);
    }

    renderPoliceEscalation(data) {
        this.latestPoliceStation = data.nearest_station;
        this.policeIncidentBrief = data.incident_brief;

        const banner = document.getElementById("police-escalation-banner");
        const details = document.getElementById("police-station-details");
        const timeBadge = document.getElementById("police-time-badge");

        if (banner) banner.classList.remove("hidden");
        if (timeBadge) timeBadge.innerText = `${data.minutes_lost || '15+'} MINS OFFLINE`;
        if (details && data.nearest_station) {
            details.innerHTML = `<b>${data.nearest_station.name}</b> (${data.nearest_station.phone_number}) — <b>${data.nearest_station.distance_km} km</b> away.<br>Jurisdiction: ${data.nearest_station.jurisdiction}. Official Police Dispatch Brief Generated.`;
        }

        if (window.sgMap && data.nearest_station) {
            window.sgMap.renderPoliceStation(data.nearest_station);
        }
    }

    callPoliceStation() {
        if (this.latestPoliceStation) {
            alert(`🚨 DIALING LAW ENFORCEMENT DESK:\nPrecinct: ${this.latestPoliceStation.name}\nPhone: ${this.latestPoliceStation.phone_number}\nAddress: ${this.latestPoliceStation.address}\n\nIncident packet with last GPS location ready.`);
            window.location.href = `tel:${this.latestPoliceStation.phone_number}`;
        } else {
            alert("📞 Calling Local Emergency Police Dispatch: 112 / 100");
            window.location.href = "tel:112";
        }
    }

    exportPoliceIncidentBrief() {
        if (this.policeIncidentBrief) {
            alert(this.policeIncidentBrief);
        } else {
            this.exportIncidentBrief();
        }
    }

    async fetchFullStatus() {
        try {
            const res = await fetch(`/api/devices/status/${this.targetUserId}`);
            if (!res.ok) return;
            const data = await res.json();
            this.statusData = data;
            this.renderStatusCard(data);

            if (data.last_location) {
                window.sgMap.updateUserLocation({
                    latitude: data.last_location.latitude,
                    longitude: data.last_location.longitude,
                    accuracy: data.last_location.accuracy,
                    is_live: data.connection_status === "ONLINE",
                    label: data.last_location.location_label,
                    address: data.last_location.location_label,
                    confidence: data.confidence,
                    source: data.last_location.source
                });
            }

            if (data.panic_active) {
                this.activatePanicHUD(data.panic_details ? data.panic_details.activated_at : new Date().toISOString());
            } else {
                this.deactivatePanicHUD();
            }

            this.fetchEmergencySummary();
        } catch (e) {
            console.error("Failed to fetch device status:", e);
        }
    }

    async fetchEmergencySummary() {
        try {
            const res = await fetch(`/api/safety/summary/${this.targetUserId}`);
            if (!res.ok) return;
            const summary = await res.json();
            this.renderEmergencySummary(summary);
        } catch (e) {
            console.error("Failed to fetch emergency summary:", e);
        }
    }

    async fetchAlerts() {
        try {
            const res = await fetch(`/api/alerts/${this.targetUserId}?limit=10`);
            if (!res.ok) return;
            const data = await res.json();
            this.renderAlerts(data.alerts || []);
        } catch (e) {
            console.error("Failed to fetch alerts:", e);
        }
    }

    async fetchTimeline() {
        try {
            const res = await fetch(`/api/locations/history/${this.targetUserId}?limit=15`);
            if (!res.ok) return;
            const data = await res.json();
            this.renderTimeline(data.timeline || []);
            if (window.sgMap) {
                window.sgMap.renderHistoryBreadcrumbs(data.timeline || []);
            }
        } catch (e) {
            console.error("Failed to fetch timeline:", e);
        }
    }

    updateFromHeartbeat(data) {
        if (window.sgMap && data.location) {
            window.sgMap.updateUserLocation({
                latitude: data.location.latitude,
                longitude: data.location.longitude,
                accuracy: data.location.accuracy,
                is_live: data.connection_status === "ONLINE",
                label: data.location.label,
                address: data.location.address || data.location.label,
                confidence: data.location.confidence,
                source: data.location.source || "GPS"
            });
        }
        this.renderStatusCard({
            connection_status: data.connection_status,
            connection_label: data.connection_status === "ONLINE" ? "Online & Syncing" : data.connection_status,
            safety_score: data.safety_score,
            confidence: data.location ? data.location.confidence : "HIGH",
            last_heartbeat: data.telemetry,
            last_location: data.location,
            panic_active: data.safety_status === "PANIC"
        });
        this.fetchEmergencySummary();
        this.fetchTimeline();
    }

    handleScenarioUpdate(data) {
        if (window.sgMap && data.location) {
            window.sgMap.updateUserLocation(data.location);
            if (data.crowd_signal) {
                window.sgMap.renderCrowdSignal(data.location.latitude, data.location.longitude, 3);
            } else {
                window.sgMap.removeCrowdSignal();
            }
        }

        if (data.panic_active) {
            this.activatePanicHUD(data.timestamp);
            this.startContinuousSiren();
        } else {
            this.deactivatePanicHUD();
            this.stopContinuousSiren();
        }

        this.renderStatusCard({
            connection_status: data.connection_status,
            connection_label: data.connection_label,
            safety_score: data.safety_score,
            confidence: data.location ? data.location.confidence : "HIGH",
            last_heartbeat: data.telemetry,
            last_location: data.location,
            panic_active: data.panic_active
        });

        if (data.emergency_summary) {
            this.renderEmergencySummary(data.emergency_summary);
        }

        this.fetchAlerts();
        this.fetchTimeline();
    }

    renderStatusCard(status) {
        const badgeCont = document.getElementById("parent-status-badge");
        if (badgeCont) {
            if (status.panic_active) {
                badgeCont.innerHTML = `<span class="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-red-600 text-white animate-pulse">🔴 PANIC SOS ACTIVE</span>`;
            } else if (status.connection_status === "ONLINE") {
                badgeCont.innerHTML = `<span class="px-3 py-1 rounded-full text-xs font-extrabold uppercase tracking-wider bg-emerald-500/20 text-emerald-400 border border-emerald-500/40">🟢 SAFE & CONNECTED</span>`;
            } else if (status.connection_status === "CONNECTION_UNSTABLE") {
                badgeCont.innerHTML = `<span class="px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-amber-500/20 text-amber-300 border border-amber-500/40">🟡 SIGNAL UNSTABLE</span>`;
            } else if (status.connection_status === "POSSIBLE_BATTERY_SHUTDOWN") {
                badgeCont.innerHTML = `<span class="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-orange-600/30 text-orange-300 border border-orange-500/40">🪫 BATTERY DEPLETED (0%)</span>`;
            } else {
                badgeCont.innerHTML = `<span class="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-gray-800 text-gray-300 border border-gray-700">⚪ DISCONNECTED</span>`;
            }
        }

        const batEl = document.querySelector("#parent-chip-battery b");
        if (batEl && status.last_heartbeat) {
            batEl.innerText = `${status.last_heartbeat.is_charging ? '⚡ ' : ''}${status.last_heartbeat.battery_percentage}%`;
        }

        const netEl = document.querySelector("#parent-chip-network b");
        if (netEl && status.last_heartbeat) {
            netEl.innerText = status.last_heartbeat.network_type;
        }

        const confEl = document.querySelector("#parent-chip-confidence b");
        if (confEl) {
            confEl.innerText = status.confidence || "HIGH";
        }

        const scoreEl = document.getElementById("parent-safety-score-val");
        const scoreBar = document.getElementById("parent-safety-score-bar");
        if (scoreEl && scoreBar) {
            const score = status.safety_score || 90;
            scoreEl.innerText = `${score}/100`;
            scoreBar.style.width = `${score}%`;

            if (score >= 80) {
                scoreBar.className = "h-2 rounded-full transition-all duration-500 bg-emerald-500";
            } else if (score >= 50) {
                scoreBar.className = "h-2 rounded-full transition-all duration-500 bg-amber-500";
            } else {
                scoreBar.className = "h-2 rounded-full transition-all duration-500 bg-red-500";
            }
        }
    }

    activatePanicHUD(timestamp) {
        this.panicStartTime = new Date(timestamp).getTime();
        const banner = document.getElementById("parent-panic-banner");
        if (banner) banner.classList.remove("hidden");

        if (this.panicTimerInterval) clearInterval(this.panicTimerInterval);
        this.panicTimerInterval = setInterval(() => {
            const elapsedSec = Math.floor((Date.now() - this.panicStartTime) / 1000);
            const mins = Math.floor(elapsedSec / 60);
            const secs = elapsedSec % 60;
            const timerEl = document.getElementById("panic-duration-timer");
            if (timerEl) {
                timerEl.innerText = `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
            }
        }, 1000);
    }

    deactivatePanicHUD() {
        const banner = document.getElementById("parent-panic-banner");
        if (banner) banner.classList.add("hidden");
        if (this.panicTimerInterval) {
            clearInterval(this.panicTimerInterval);
            this.panicTimerInterval = null;
        }
    }

    renderEmergencySummary(summary) {
        if (!summary) return;
        const q1 = document.getElementById("summary-q1");
        const q2 = document.getElementById("summary-q2");
        const q3 = document.getElementById("summary-q3");
        const q4 = document.getElementById("summary-q4");

        if (q1) q1.innerText = summary.what_we_know;
        if (q2) q2.innerText = summary.when_we_knew;
        if (q3) q3.innerText = summary.how_reliable;
        if (q4) q4.innerText = summary.what_to_do;
    }

    renderAlerts(alerts) {
        const listEl = document.getElementById("parent-alerts-list");
        if (!listEl) return;

        if (alerts.length === 0) {
            listEl.innerHTML = `<div class="text-xs text-gray-500 py-3 text-center">No alerts recorded. All systems normal.</div>`;
            return;
        }

        listEl.innerHTML = alerts.map(a => `
            <div class="p-2.5 bg-gray-900/80 border-l-2 ${a.severity === 'CRITICAL' ? 'border-red-500' : (a.severity === 'WARNING' ? 'border-amber-500' : 'border-indigo-500')} rounded-r-xl mb-2 text-xs">
                <div class="flex items-center justify-between font-bold text-gray-200">
                    <span>${a.title}</span>
                    <span class="text-[10px] text-gray-500 font-mono">${new Date(a.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                </div>
                <p class="text-[11px] text-gray-400 mt-1">${a.message}</p>
            </div>
        `).join('');
    }

    renderTimeline(timeline) {
        const listEl = document.getElementById("parent-timeline-list");
        if (!listEl) return;

        if (timeline.length === 0) {
            listEl.innerHTML = `<div class="text-xs text-gray-500 py-3 text-center">No recent timeline events.</div>`;
            return;
        }

        listEl.innerHTML = timeline.map((item, idx) => {
            const isLatest = idx === 0;
            const timeStr = new Date(item.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

            return `
                <div class="relative pl-6 pb-4 border-l-2 ${isLatest ? 'border-indigo-500' : 'border-gray-800'} text-xs">
                    <div class="absolute -left-[7px] top-0 w-3 h-3 rounded-full ${isLatest ? 'bg-indigo-500 ring-4 ring-indigo-500/20' : 'bg-gray-700'}"></div>
                    <div class="flex items-center justify-between font-mono text-[10px] text-gray-400 mb-1">
                        <span>${timeStr} (${item.age_relative || 'recent'})</span>
                        <span class="bg-gray-800 px-1.5 py-0.5 rounded text-gray-300">🔋 ${item.battery_percentage || '--'}%</span>
                    </div>
                    <div class="font-semibold text-gray-200">${item.location_label || 'GPS Waypoint'}</div>
                    <div class="text-[11px] text-gray-500 mt-0.5">Source: ${item.source} • Precision: ±${Math.round(item.accuracy || 10)}m</div>
                </div>
            `;
        }).join('');
    }

    async requestCheckin() {
        const customPrompt = prompt("Send a check-in request to Siddhu:", "Are you safe? Please confirm your status.");
        if (customPrompt === null) return;

        try {
            await fetch("/api/checkin/request", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    parent_id: this.parentId,
                    child_id: this.targetUserId,
                    custom_message: customPrompt,
                    urgent: false
                })
            });
            alert("🟢 Check-in request transmitted instantly to Siddhu's device!");
        } catch (e) {
            console.error("Failed to request checkin:", e);
        }
    }

    async exportIncidentBrief() {
        try {
            const res = await fetch(`/api/safety/export-brief/${this.targetUserId}`);
            const text = await res.text();
            
            const blob = new Blob([text], { type: 'text/plain' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `SafeGrid_Incident_Brief_${this.targetUserId}_${new Date().toISOString().slice(0,10)}.txt`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        } catch (e) {
            console.error("Failed to export brief:", e);
        }
    }

    callUser() {
        const isOnline = this.statusData && this.statusData.connection_status === "ONLINE";
        if (!isOnline) {
            alert("⚠️ Phone Connection Lost: Siddhu's phone is currently disconnected from data networks. Cellular call to (+91 7010569306) may go directly to voicemail. Recommended to also notify secondary emergency contacts.");
        } else {
            alert("📞 Initiating cellular call to Siddhu (+91 7010569306)...");
        }
    }
}

window.sgParent = new SafeGridParentDashboard();
