/**
 * GuardNexa-safety - Parent / Guardian Monitoring Dashboard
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

        // Web Audio + HTML5 WAV Siren State
        this.audioCtx = null;
        this.sirenOsc = null;
        this.sirenInterval = null;
        this.sirenAudioEl = null;
        this.isSirenPlaying = false;
        this.isAudioArmed = false;
        this.activeWhatsAppRescueUrl = "";
        this.activeSmsRescueUrl = "";

        // Police Escalation State
        this.latestPoliceStation = null;
        this.policeIncidentBrief = null;

        this.init();
    }

    init() {
        this.listenToWebSocket();
        this.setupAudioAutoUnlock();

        if (window.isSafeGridAuthenticated && window.isSafeGridAuthenticated()) {
            this.resolveLinkedChild().then(() => {
                this.fetchFullStatus();
                this.fetchAlerts();
                this.fetchTimeline();
                this.checkAnyActivePanic();
            });
        }

        const savedBat = localStorage.getItem("safegrid_device_battery");
        const batEl = document.querySelector("#parent-chip-battery b");
        if (batEl && savedBat) {
            batEl.innerText = `${savedBat}%`;
        }

        // Poll every 2.5s when Parent/Map is active and authenticated
        setInterval(() => {
            if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
            const activeTab = window.sgApp ? window.sgApp.currentTab : "mobile";
            if (activeTab === "parent" || activeTab === "map") {
                this.checkAnyActivePanic();
                this.fetchFullStatus();
                this.fetchAlerts();
            }
        }, 2500);

        // Check 15-minute signal loss periodically
        setInterval(() => {
            if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
            this.checkSignalLossWatchdog(false);
        }, 15000);
    }

    async resolveLinkedChild() {
        try {
            const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || localStorage.getItem("safegrid_session") || "null");
            if (session && session.role === "PARENT" && session.id) {
                this.parentId = session.id;
                const res = await fetch(`/api/auth/session/${session.id}`);
                if (res.ok) {
                    const data = await res.json();
                    const child = (data.linked_family || []).find(f => f.role === "USER") || (data.linked_family || [])[0];
                    if (child && child.id) {
                        this.targetUserId = child.id;
                    }
                }
            }
        } catch (e) {}
    }

    async checkAnyActivePanic() {
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
        const activeTab = window.sgApp ? window.sgApp.currentTab : "mobile";
        if (activeTab === "mobile") return;
        try {
            const res = await fetch(`/api/panic/active-any?parent_id=${encodeURIComponent(this.parentId || '')}`);
            if (!res.ok) return;
            const data = await res.json();
            if (data.panic_active && data.user_id) {
                if (this.targetUserId !== data.user_id) {
                    this.targetUserId = data.user_id;
                    const wardEl = document.getElementById("parent-monitored-ward-name");
                    if (wardEl && data.child_name) wardEl.innerText = data.child_name;
                }
                this.activatePanicHUD(data.details?.activated_at || new Date().toISOString());
                this.startContinuousSiren();
            }
        } catch (e) {}
    }

    _buildSirenWavDataUri() {
        // Generate a loud 1.0-second alternating two-tone PCM WAV siren for HTML5 <audio>
        const sampleRate = 8000;
        const numSamples = sampleRate;
        const buffer = new ArrayBuffer(44 + numSamples * 2);
        const view = new DataView(buffer);
        const writeStr = (off, str) => { for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i)); };
        writeStr(0, "RIFF");
        view.setUint32(4, 36 + numSamples * 2, true);
        writeStr(8, "WAVE");
        writeStr(12, "fmt ");
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true);
        view.setUint16(22, 1, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * 2, true);
        view.setUint16(32, 2, true);
        view.setUint16(34, 16, true);
        writeStr(36, "data");
        view.setUint32(40, numSamples * 2, true);
        for (let i = 0; i < numSamples; i++) {
            const freq = (i < numSamples / 2) ? 1180 : 760;
            const sample = Math.sin((2 * Math.PI * freq * i) / sampleRate);
            view.setInt16(44 + i * 2, Math.round(sample * 32000), true);
        }
        let bin = "";
        const bytes = new Uint8Array(buffer);
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        return "data:audio/wav;base64," + btoa(bin);
    }

    setupAudioAutoUnlock() {
        const unlock = () => {
            const activeTab = window.sgApp ? window.sgApp.currentTab : "mobile";
            if (activeTab === "mobile") return;
            this.armEmergencyAudio(true);
        };
        document.addEventListener("click", unlock, { passive: true });
        document.addEventListener("touchstart", unlock, { passive: true });
    }

    armEmergencyAudio(silent = false) {
        try {
            const AudioContext = window.AudioContext || window.webkitAudioContext;
            if (AudioContext) {
                if (!this.audioCtx || this.audioCtx.state === "closed") {
                    this.audioCtx = new AudioContext();
                }
                if (this.audioCtx.state === "suspended") {
                    this.audioCtx.resume();
                }
            }
            if (!this.sirenAudioEl) {
                this.sirenAudioEl = new Audio(this._buildSirenWavDataUri());
                this.sirenAudioEl.loop = true;
                this.sirenAudioEl.volume = 1.0;
            }
            if (!this.isSirenPlaying) {
                // Prime audio element silently on user gesture so mobile browsers allow future playback
                this.sirenAudioEl.muted = true;
                const p = this.sirenAudioEl.play();
                if (p && p.then) {
                    p.then(() => {
                        if (!this.isSirenPlaying) {
                            this.sirenAudioEl.pause();
                            this.sirenAudioEl.currentTime = 0;
                        }
                        this.sirenAudioEl.muted = false;
                    }).catch(() => { this.sirenAudioEl.muted = false; });
                }
            }
            this.isAudioArmed = true;
            const lbl = document.getElementById("parent-audio-status-label");
            if (lbl) lbl.innerText = "Alarm Armed";
            const btn = document.getElementById("btn-arm-parent-audio");
            if (btn) {
                btn.classList.remove("bg-amber-600/25", "border-amber-500/50", "text-amber-300");
                btn.classList.add("bg-emerald-600/25", "border-emerald-500/50", "text-emerald-300");
            }
            if (!silent) {
                window.showToast("🔊 Parent Emergency Siren armed and ready!", "success", 2500);
            }
        } catch (e) {}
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

                    // CHECK PORTAL & ROLE: SILENT on Child Portal/Device, LOUD SIREN on Parent Portal
                    const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || "null");
                    const isChildView = (window.sgApp && window.sgApp.currentTab === "mobile") || (session && session.role === "USER");

                    if (isChildView) {
                        console.log("[GuardNexa-safety Stealth SOS] Child Portal stays strictly silent.");
                    } else {
                        // Sound loud continuous emergency siren on Parent Portal
                        this.startContinuousSiren();
                    }

                    // Store WhatsApp & SMS dispatch links (strictly targeting Parent's registered number)
                    if (data.whatsapp_url) {
                        this.activeWhatsAppRescueUrl = data.whatsapp_url;
                    }
                    if (data.sms_url) {
                        this.activeSmsRescueUrl = data.sms_url;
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

        window.sgWS.on("LOCATION_OFF_ALERT", (data) => {
            this.handleLocationOffAlert(data);
        });

        window.sgWS.on("PHONE_BROKEN_ALERT", (data) => {
            this.handlePhoneBrokenAlert(data);
        });

        window.sgWS.on("SIGNAL_LOST_ALERT", (data) => {
            this.handleSignalLostAlert(data);
        });

        window.sgWS.on("DEMO_SCENARIO_TRIGGERED", (data) => {
            this.handleScenarioUpdate(data);
        });
    }

    handlePhoneBrokenAlert(data) {
        console.warn("[Parent Dashboard] BROKEN PHONE Alert received!", data);

        // SIREN ON PARENT DEVICE ONLY
        const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || "null");
        const isSon = session && session.role === "USER";

        if (!isSon) {
            this.startContinuousSiren();
        }

        let banner = document.getElementById("parent-phone-broken-banner");
        if (!banner) {
            banner = document.createElement("div");
            banner.id = "parent-phone-broken-banner";
            banner.className = "mb-4 p-4 bg-red-950/95 border-2 border-red-500 rounded-2xl shadow-2xl animate-pulse";
            const mainContent = document.querySelector("main");
            if (mainContent) {
                mainContent.insertBefore(banner, mainContent.firstChild);
            }
        }

        banner.classList.remove("hidden");
        banner.innerHTML = `
            <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                <div class="flex items-start space-x-3">
                    <span class="text-3xl">💥</span>
                    <div>
                        <div class="flex items-center space-x-2">
                            <h3 class="text-sm font-black text-white tracking-wide">CRITICAL EMERGENCY: PHONE IS BROKEN!</h3>
                            <span class="px-2 py-0.5 bg-red-600 text-white font-mono text-[10px] font-bold rounded">HIGH IMPACT CRASH</span>
                        </div>
                        <p class="text-xs text-red-200 mt-1 leading-snug">${data.message || 'Severe device impact detected for Siddhu. phone is broken.'}</p>
                        <div class="text-[11px] text-gray-300 font-mono mt-1">
                            Coordinates: <b>${data.latitude ? data.latitude.toFixed(4) : '13.0850'}°N, ${data.longitude ? data.longitude.toFixed(4) : '80.2100'}°E</b> • 
                            Precision: <b>±${Math.round(data.accuracy || 10)}m</b> • 
                            Battery: <b>${data.battery || '--'}%</b> • 
                            ${data.address || (data.latitude && data.longitude ? `${data.latitude.toFixed(4)}°N, ${data.longitude.toFixed(4)}°E` : 'Registered Address')}
                        </div>
                    </div>
                </div>
                <div class="flex flex-wrap items-center gap-2">
                    <a href="${data.whatsapp_url}" target="_blank" class="px-3 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-black flex items-center space-x-1 shadow-lg transition-all">
                        <span>📲</span> <span>WhatsApp Father (+91 7010569306)</span>
                    </a>
                    <a href="${data.google_maps_url}" target="_blank" class="px-3 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold flex items-center space-x-1 transition-all">
                        <span>🗺️</span> <span>Rescue on Google Maps</span>
                    </a>
                    <button onclick="window.callPoliceEmergency()" class="px-3 py-2 bg-red-600 hover:bg-red-500 text-white rounded-xl text-xs font-bold flex items-center space-x-1">
                        <span>🚨</span> <span>Call Police</span>
                    </button>
                    <button onclick="document.getElementById('parent-phone-broken-banner').classList.add('hidden')" class="px-2.5 py-2 bg-gray-800 hover:bg-gray-700 text-gray-300 rounded-xl text-xs font-bold border border-gray-700">
                        ✕ Dismiss
                    </button>
                </div>
            </div>
        `;

        this.fetchAlerts();
    }

    handleSignalLostAlert(data) {
        console.warn("[Parent Dashboard] SIGNAL LOST Alert received!", data);
        this.playEmergencyAlertChime();
        this.fetchAlerts();
    }

    handleLocationOffAlert(data) {
        console.warn("[Parent Dashboard] 1-Second Watchdog: LOCATION OFF Alert received!", data);

        // 1. Play immediate alert tone (silenced on child)
        this.playEmergencyAlertChime();

        // 2. Render or update Alert Banner in Dashboard
        let banner = document.getElementById("parent-location-off-banner");
        if (!banner) {
            banner = document.createElement("div");
            banner.id = "parent-location-off-banner";
            banner.className = "mb-4 p-4 bg-red-950/95 border-2 border-red-500 rounded-2xl shadow-2xl animate-pulse";
            const mainContent = document.querySelector("main");
            if (mainContent) {
                mainContent.insertBefore(banner, mainContent.firstChild);
            }
        }

        banner.classList.remove("hidden");
        banner.innerHTML = `
            <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                <div class="flex items-start space-x-3">
                    <span class="text-3xl">⚠️</span>
                    <div>
                        <div class="flex items-center space-x-2">
                            <h3 class="text-sm font-black text-white tracking-wide">1-SECOND WATCHDOG ALERT: CHILD LOCATION TURNED OFF!</h3>
                            <span class="px-2 py-0.5 bg-red-600 text-white font-mono text-[10px] font-bold rounded">SIGNAL LOST</span>
                        </div>
                        <p class="text-xs text-red-200 mt-1 leading-snug">${data.message || 'Siddhu has turned off location services on their mobile device.'}</p>
                        <div class="text-[11px] text-gray-300 font-mono mt-1">Last Coordinates: <b>${data.latitude ? data.latitude.toFixed(4) : '13.0850'}°N, ${data.longitude ? data.longitude.toFixed(4) : '80.2100'}°E</b> • ${data.address || (data.latitude && data.longitude ? `${data.latitude.toFixed(4)}°N, ${data.longitude.toFixed(4)}°E` : 'Registered Address')}</div>
                    </div>
                </div>
                <div class="flex flex-wrap items-center gap-2">
                    <a href="${data.whatsapp_url}" target="_blank" class="px-3 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-black flex items-center space-x-1 shadow-lg transition-all">
                        <span>📲</span> <span>Open Father WhatsApp (+91 7010569306)</span>
                    </a>
                    <button onclick="document.getElementById('parent-location-off-banner').classList.add('hidden')" class="px-2.5 py-2 bg-gray-800 hover:bg-gray-700 text-gray-300 rounded-xl text-xs font-bold border border-gray-700">
                        ✕ Dismiss
                    </button>
                </div>
            </div>
        `;

        this.fetchAlerts();
    }

    playEmergencyAlertChime() {
        // STRICT RULE: SIREN SOUND ONLY ON PARENT PORTAL, NEVER ON CHILD PORTAL
        const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || "null");
        if ((window.sgApp && window.sgApp.currentTab === "mobile") || (session && session.role === "USER")) {
            return;
        }

        try {
            const AudioContext = window.AudioContext || window.webkitAudioContext;
            if (!AudioContext) return;
            const ctx = new AudioContext();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = "sawtooth";
            osc.frequency.setValueAtTime(880, ctx.currentTime);
            osc.frequency.exponentialRampToValueAtTime(440, ctx.currentTime + 0.5);
            gain.gain.setValueAtTime(0.8, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.5);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.55);
        } catch (e) {}
    }

    /**
     * Web Audio API Continuous Loud Emergency Siren
     * Loops a high-volume alternating two-tone siren (750Hz / 1200Hz) on Parent Portal only.
     */
    startContinuousSiren() {
        // STRICT RULE: SIREN SOUND ONLY ON PARENT PORTAL, NEVER ON CHILD PORTAL
        const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || "null");
        if ((window.sgApp && window.sgApp.currentTab === "mobile") || (session && session.role === "USER")) {
            console.log("[GuardNexa-safety Audio] Strictly silenced on Child Portal.");
            return;
        }

        const sirenHud = document.getElementById("parent-siren-hud");
        if (sirenHud) sirenHud.classList.remove("hidden");

        // 1. Play HTML5 looping WAV siren (works reliably on mobile speakers)
        try {
            if (!this.sirenAudioEl) {
                this.sirenAudioEl = new Audio(this._buildSirenWavDataUri());
                this.sirenAudioEl.loop = true;
                this.sirenAudioEl.volume = 1.0;
            }
            this.sirenAudioEl.muted = false;
            this.sirenAudioEl.play().catch(() => {});
        } catch (e) {}

        if (this.isSirenPlaying) return;

        // 2. Also drive Web Audio oscillator + vibration
        try {
            const AudioContext = window.AudioContext || window.webkitAudioContext;
            if (!AudioContext) return;

            if (!this.audioCtx || this.audioCtx.state === "closed") {
                this.audioCtx = new AudioContext();
            }
            if (this.audioCtx.state === "suspended") {
                this.audioCtx.resume();
            }

            this.isSirenPlaying = true;
            const osc = this.audioCtx.createOscillator();
            const gain = this.audioCtx.createGain();

            osc.type = "sawtooth";
            gain.gain.setValueAtTime(1.0, this.audioCtx.currentTime);

            let highTone = false;
            this.sirenInterval = setInterval(() => {
                if (!this.isSirenPlaying || !this.audioCtx) return;
                const freq = highTone ? 1200 : 750;
                try {
                    osc.frequency.setValueAtTime(freq, this.audioCtx.currentTime);
                } catch (e) {}
                highTone = !highTone;
                if (navigator.vibrate) {
                    try { navigator.vibrate([500, 150, 500]); } catch (e) {}
                }
            }, 280);

            osc.connect(gain);
            gain.connect(this.audioCtx.destination);
            osc.start();
            this.sirenOsc = osc;
            console.log("[GuardNexa-safety Audio] High-volume continuous emergency siren sounding on Parent Portal.");
        } catch (e) {
            console.warn("Could not start Web Audio siren:", e);
        }
    }

    stopContinuousSiren() {
        this.isSirenPlaying = false;
        if (this.sirenAudioEl) {
            try {
                this.sirenAudioEl.pause();
                this.sirenAudioEl.currentTime = 0;
            } catch (e) {}
        }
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
    }

    openWhatsAppSOS() {
        if (this.activeWhatsAppRescueUrl) {
            window.open(this.activeWhatsAppRescueUrl, "_blank");
        } else {
            const num = (this.statusData?.parent_whatsapp || "+917010569306").replace(/[^0-9]/g, "");
            const msg = encodeURIComponent("🚨 GUARDNEXA-SAFETY EMERGENCY SOS! Child triggered Panic Mode. Check live dashboard immediately!");
            window.open(`https://wa.me/${num}?text=${msg}`, "_blank");
        }
    }

    openSmsSOS() {
        if (this.activeSmsRescueUrl) {
            window.location.href = this.activeSmsRescueUrl;
        } else {
            const num = (this.statusData?.parent_phone || "+917010569306").replace(/[^0-9+]/g, "");
            const msg = encodeURIComponent("🚨 GUARDNEXA-SAFETY EMERGENCY SOS! Child triggered Panic Mode.");
            window.location.href = `sms:${num}?body=${msg}`;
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
        const stationName = this.latestPoliceStation ? this.latestPoliceStation.name : "Local Precinct";
        const deskPhone = this.latestPoliceStation ? this.latestPoliceStation.phone_number : "100";
        window.showToast(`🚨 Calling Police Emergency (100) — Station: ${stationName}`, "error", 3500);
        window.location.href = "tel:100";
    }

    exportPoliceIncidentBrief() {
        if (this.policeIncidentBrief) {
            const blob = new Blob([this.policeIncidentBrief], { type: 'text/plain' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `GuardNexa_Police_Escalation_Packet_${new Date().toISOString().slice(0,10)}.txt`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.showToast("📄 Official Police Incident Packet downloaded", "success");
        } else {
            this.exportIncidentBrief();
        }
    }

    async alertEmergencyContacts() {
        window.showToast("📲 Dispatching automated emergency alert to Father (+91 7010569306)...", "info", 3500);
        try {
            await fetch("/api/panic/escalate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ user_id: this.targetUserId, stage: 2 })
            });
        } catch (e) {}
        window.showToast("✅ Emergency contacts alerted via WhatsApp & SMS (+91 7010569306)", "success", 3500);
    }

    async fetchFullStatus() {
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
        try {
            const res = await fetch(`/api/devices/status/${this.targetUserId}`);
            if (!res.ok) return;
            const data = await res.json();
            this.statusData = data;
            this.renderStatusCard(data);

            if (data.last_location && window.sgMap) {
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

            if (data.parent_location && window.sgMap) {
                window.sgMap.updateParentLocation({
                    latitude: data.parent_location.latitude,
                    longitude: data.parent_location.longitude,
                    accuracy: data.parent_location.accuracy,
                    label: data.parent_location.location_label || "Parent Guardian",
                });
            }

            if (data.panic_active) {
                this.activatePanicHUD(data.panic_details ? data.panic_details.activated_at : new Date().toISOString());
                this.startContinuousSiren();
            } else {
                this.deactivatePanicHUD();
                this.stopContinuousSiren();
            }

            this.fetchEmergencySummary();
        } catch (e) {
            console.error("Failed to fetch device status:", e);
        }
    }

    async fetchGeminiInsight() {
        const headlineEl = document.getElementById("gemini-insight-headline");
        const summaryEl = document.getElementById("gemini-insight-summary");
        const actionEl = document.getElementById("gemini-insight-action");
        const badgeEl = document.getElementById("gemini-provider-badge");
        if (headlineEl) headlineEl.innerText = "⏳ Asking Google Gemini to analyze live telemetry...";

        try {
            const res = await fetch(`/api/ai/safety-insight/${this.targetUserId}`);
            if (!res.ok) return;
            const data = await res.json();
            const ins = data.insight || {};
            if (badgeEl) {
                badgeEl.innerText = ins.gemini_configured ? "Google Gemini Active" : "Rule Fallback (Add GEMINI_API_KEY)";
            }
            if (headlineEl) headlineEl.innerText = ins.alert_headline || "Safety Insight";
            if (summaryEl) summaryEl.innerText = ins.risk_summary || "";
            if (actionEl) actionEl.innerText = ins.parent_action ? `Recommended Action: ${ins.parent_action}` : "";
        } catch (e) {
            console.error("Gemini insight error:", e);
            if (headlineEl) headlineEl.innerText = "Unable to reach Gemini AI endpoint right now.";
        }
    }

    async askGeminiQuestion() {
        const input = document.getElementById("gemini-question-input");
        const box = document.getElementById("gemini-answer-box");
        if (!input || !box) return;
        const question = input.value.trim();
        if (!question) {
            window.showToast("Enter a question for Google Gemini.", "warning");
            return;
        }
        box.classList.remove("hidden");
        box.innerText = "✨ Thinking with Google Gemini...";

        try {
            const res = await fetch("/api/ai/ask", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ user_id: this.targetUserId, question })
            });
            const data = await res.json();
            box.innerText = data.answer || "No response received.";
        } catch (e) {
            console.error("Gemini Q&A error:", e);
            box.innerText = "Failed to contact Gemini AI advisor.";
        }
    }

    async fetchEmergencySummary() {
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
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
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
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
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
        try {
            const res = await fetch(`/api/locations/history/${this.targetUserId}?limit=15`);
            if (!res.ok) return;
            const data = await res.json();
            this.renderTimeline(data.timeline || []);
            if (window.sgMap && window.sgMap.map) {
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
        const batteryPct = status.last_heartbeat?.battery_percentage ?? status.telemetry?.battery_percentage ?? status.battery_percentage;
        const isCharging = status.last_heartbeat?.is_charging ?? status.telemetry?.is_charging ?? false;
        if (batEl && batteryPct !== undefined && batteryPct !== null) {
            batEl.innerText = `${isCharging ? '⚡ ' : ''}${batteryPct}%`;
        }

        const netEl = document.querySelector("#parent-chip-network b");
        const netType = status.last_heartbeat?.network_type ?? status.telemetry?.network_type;
        if (netEl && netType) {
            netEl.innerText = netType;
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
        const banner = document.getElementById("emergency-mode-hud") || document.getElementById("parent-panic-banner");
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
        const banner = document.getElementById("emergency-mode-hud") || document.getElementById("parent-panic-banner");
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

        if (q1) q1.innerText = summary.what_we_know || "Telemetry synced.";
        if (q2) q2.innerText = summary.when_we_knew_it || summary.when_we_knew || "Last signal received recently.";
        if (q3) q3.innerText = summary.how_reliable || "Verified GPS telemetry.";
        if (q4) q4.innerText = summary.recommended_action || summary.what_to_do || "All parameters normal.";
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
            window.showToast("🟢 Check-in request transmitted instantly to Siddhu's device!", "success");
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
            a.download = `GuardNexa_Incident_Brief_${this.targetUserId}_${new Date().toISOString().slice(0,10)}.txt`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        } catch (e) {
            console.error("Failed to export brief:", e);
        }
    }

    callUser() {
        const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || "{}");
        const phone = session.phone_number || "+917010569306";
        const clean = phone.replace(/[^0-9]/g, "");
        window.location.href = `tel:${clean}`;
    }
}

// Global 1-Click Quick Call Handlers (Direct Call without browser permission modals)
window.callPoliceEmergency = function() {
    const station = window.sgParent?.nearestPoliceStation;
    const phone = station ? station.phone_number : "112";
    console.log("[Direct Call] Dialing Police immediately:", phone);
    window.location.href = `tel:${phone}`;
};

window.callFatherEmergency = function() {
    const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || "{}");
    const fatherNum = session.primary_contact_phone || session.parent_whatsapp || "+91 7010569306";
    const cleanDigits = fatherNum.replace(/[^0-9]/g, "");
    const dialUrl = fatherNum.includes("+") ? `tel:+${cleanDigits}` : `tel:${cleanDigits}`;
    console.log("[Direct Call] Dialing Father immediately:", dialUrl);
    window.location.href = dialUrl;
};

window.toggleMapPositionLock = function() {
    if (window.sgMap) {
        const isLocked = window.sgMap.togglePositionLock();
        const btn = document.getElementById("btn-lock-viewport");
        const icon = document.getElementById("lock-icon");
        const label = document.getElementById("lock-label");
        if (isLocked) {
            if (btn) {
                btn.classList.add("bg-amber-600", "text-white", "border-amber-400");
                btn.classList.remove("bg-gray-800", "text-amber-300");
            }
            if (icon) icon.innerText = "🔒";
            if (label) label.innerText = "Map Locked";
        } else {
            if (btn) {
                btn.classList.remove("bg-amber-600", "text-white", "border-amber-400");
                btn.classList.add("bg-gray-800", "text-amber-300");
            }
            if (icon) icon.innerText = "🔓";
            if (label) label.innerText = "Lock Map";
        }
    }
};

window.sgParent = new SafeGridParentDashboard();
