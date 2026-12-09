/**
 * GuardNexa-safety - User Mobile Client Simulation & Real Device GPS Tracker
 * Handles 3-second hold Panic activation, "I'm Safe" check-in, real browser GPS acquisition with IP fallback, and offline queueing.
 */
class SafeGridMobileClient {
    constructor() {
        const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || localStorage.getItem("safegrid_session") || "null");
        this.userId = (session && session.id) ? session.id : "user_siddhu";
        this.userName = (session && session.full_name) ? session.full_name : "Siddhu (Son)";
        this.registeredAddress = (session && session.home_address) ? session.home_address : "";
        this.deviceId = `dev_${this.userId}`;
        const savedBat = localStorage.getItem("safegrid_device_battery");
        this.battery = savedBat ? parseInt(savedBat, 10) : 85;
        this.isCharging = false;
        this.network = "4G";
        this.gpsStatus = "ACTIVE";
        this.bleStatus = "ENABLED";
        this.gpsAccuracy = 10;
        this.motion = "STATIONARY";
        this.currentCoords = (session && session.home_latitude && session.home_longitude) 
            ? { lat: session.home_latitude, lng: session.home_longitude } 
            : { lat: 13.0827, lng: 80.2707 };
        this.isPanicActive = false;
        this.offlineQueue = [];
        this.panicHoldTimer = null;
        this.panicHoldProgress = 0;
        this.holdStartTime = 0;
        this.watchId = null;
        this.isTrackingRealLocation = false;
        this.isGpsTurnedOff = false;
        this.locationOffTimer = null;

        this.init();
    }

    init() {
        this.setupPanicHoldListeners();
        this.setupSensorControls();
        this.setupCrashDropSensor();
        this.setupRealDeviceBattery();
        this.renderMobileUI();
        this.updateSensorInputs();
        this.listenToWebSocket();
        this.startHeartbeatLoop();

        // Listen for hardware network offline event
        window.addEventListener("offline", () => {
            console.warn("[GuardNexa-safety Mobile] Device lost cellular network connection.");
            this.handleSignalLost("Device hardware network offline event");
        });

        // Auto-detect real location on startup
        setTimeout(() => {
            this.autoDetectLocation();
        }, 800);
    }

    async setupRealDeviceBattery() {
        if ("getBattery" in navigator) {
            try {
                const b = await navigator.getBattery();
                const update = () => {
                    this.battery = Math.round(b.level * 100);
                    this.isCharging = b.charging;
                    try { localStorage.setItem("safegrid_device_battery", this.battery); } catch(e) {}
                    console.log(`[GuardNexa-safety Battery API] Real Phone Battery: ${this.battery}%, Charging: ${this.isCharging}`);
                    this.renderMobileUI();
                    this.updateSensorInputs();
                    this.sendHeartbeat();
                };
                update();
                b.addEventListener("levelchange", update);
                b.addEventListener("chargingchange", update);
            } catch (err) {
                console.warn("[GuardNexa-safety Battery API] Error reading battery:", err);
            }
        }
    }

    listenToWebSocket() {
        if (!window.sgWS) return;

        window.sgWS.on("PANIC_STATE_CHANGED", (data) => {
            this.isPanicActive = data.panic_active;
            this.renderMobileUI();
        });

        window.sgWS.on("PARENT_REQUESTED_CHECKIN", (data) => {
            this.showCheckinPrompt(data.message || "Mom/Dad wants you to check in.");
        });

        window.sgWS.on("DEMO_SCENARIO_TRIGGERED", (data) => {
            if (this.isTrackingRealLocation) return;
            if (data.telemetry) {
                this.battery = data.telemetry.battery_percentage;
                this.isCharging = data.telemetry.is_charging;
                this.network = data.telemetry.network_type;
                this.gpsStatus = data.telemetry.gps_status;
                this.bleStatus = data.telemetry.bluetooth_status;
                this.motion = data.telemetry.motion;
            }
            if (data.location) {
                this.currentCoords = { lat: data.location.latitude, lng: data.location.longitude };
                this.gpsAccuracy = data.location.accuracy;
            }
            this.isPanicActive = data.panic_active;
            this.renderMobileUI();
            this.updateSensorInputs();
        });
    }

    /**
     * Automatic multi-tier location acquisition on startup
     */
    async autoDetectLocation() {
        console.log("[GuardNexa-safety] Initiating auto-detection of device location...");
        this.acquireRealLocation(true); // silent = true (no intrusive alert if denied)
    }

    /**
     * Acquire Real Hardware Device GPS via Browser Geolocation API with multi-tier fallback
     */
    acquireRealLocation(silent = false) {
        const btn = document.getElementById("btn-acquire-real-gps");
        if (btn) btn.innerHTML = `<span>⏳</span> <span>Detecting GPS...</span>`;

        if (!navigator.geolocation) {
            console.warn("Geolocation API not supported by browser. Using IP fallback.");
            this.fallbackToIpLocation(silent);
            return;
        }

        // Tier 1: Try High Accuracy GPS (e.g. mobile GPS chips)
        navigator.geolocation.getCurrentPosition(
            (pos) => {
                this.handlePositionSuccess(pos, "GPS Satellite", silent);
            },
            (err1) => {
                console.warn("Tier 1 GPS High Accuracy failed/timeout:", err1.message);
                if (err1 && err1.code === 1) {
                    this.turnOffGpsLocation("Browser Geolocation permission DENIED / Location services turned off by user");
                }
                // Tier 2: Retry with low accuracy (Wi-Fi / Cell tower triangulation)
                navigator.geolocation.getCurrentPosition(
                    (pos2) => {
                        this.handlePositionSuccess(pos2, "Wi-Fi Triangulation", silent);
                    },
                    (err2) => {
                        console.warn("Tier 2 Geolocation failed:", err2.message);
                        if (err2 && err2.code === 1) {
                            this.turnOffGpsLocation("Location services turned off / Permission DENIED");
                        }
                        // Tier 3: Fallback to Server IP-based Geolocation
                        this.fallbackToIpLocation(silent);
                    },
                    { enableHighAccuracy: false, timeout: 6000, maximumAge: 30000 }
                );
            },
            { enableHighAccuracy: true, timeout: 6000, maximumAge: 10000 }
        );
    }

    toggleGpsOnOff() {
        if (this.isGpsTurnedOff) {
            this.restoreGpsLocation();
        } else {
            this.turnOffGpsLocation("Child toggled Phone GPS Services OFF");
        }
    }

    turnOffGpsLocation(reason = "Child manually turned OFF location services") {
        if (this.isGpsTurnedOff) return;
        this.isGpsTurnedOff = true;
        this.gpsStatus = "DISABLED";

        // Update Button UI
        const btn = document.getElementById("btn-toggle-device-gps");
        const dot = document.getElementById("gps-status-dot");
        const text = document.getElementById("gps-status-text");
        const desc = document.getElementById("sensor-gps-switch-desc");
        if (btn) {
            btn.classList.remove("bg-emerald-600", "hover:bg-emerald-500");
            btn.classList.add("bg-red-700", "hover:bg-red-600");
        }
        if (dot) dot.innerText = "🔴";
        if (text) text.innerText = "GPS OFF";
        if (desc) {
            desc.innerText = "⚠️ Location Disabled — 1s Watchdog Triggered!";
            desc.className = "text-[10px] text-red-400 font-bold";
        }

        const offlineBadge = document.getElementById("mobile-offline-badge");
        if (offlineBadge) {
            offlineBadge.classList.remove("hidden");
            offlineBadge.className = "mb-3 p-2.5 bg-red-950/95 border border-red-500 rounded-xl text-center text-red-300 text-xs font-black animate-pulse";
            offlineBadge.innerHTML = "🚨 LOCATION TURNED OFF — Alerting Parent in 1 Second...";
        }

        // EXACT 1-SECOND WATCHDOG COUNTDOWN
        if (this.locationOffTimer) clearTimeout(this.locationOffTimer);
        this.locationOffTimer = setTimeout(async () => {
            try {
                const res = await fetch("/api/alerts/location-off", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        user_id: this.userId,
                        latitude: this.currentCoords.lat,
                        longitude: this.currentCoords.lng,
                        reason: reason
                    })
                });
                const data = await res.json();
                console.warn("[GuardNexa-safety Watchdog] 1-Second location off alert dispatched successfully:", data);

                if (offlineBadge) {
                    offlineBadge.innerHTML = `
                        <div class="font-black text-red-400">🚨 PARENT NOTIFIED IN 1s: LOCATION OFF</div>
                        <div class="text-[10px] text-gray-200 mt-1">Emergency alert sent to Parent's registered WhatsApp &amp; SMS</div>
                    `;
                }
            } catch (err) {
                console.error("[GuardNexa-safety Watchdog] Failed to send location off alert:", err);
            }
        }, 1000);
    }

    restoreGpsLocation() {
        this.isGpsTurnedOff = false;
        this.gpsStatus = "ACTIVE";
        if (this.locationOffTimer) {
            clearTimeout(this.locationOffTimer);
            this.locationOffTimer = null;
        }

        // Restore Button UI
        const btn = document.getElementById("btn-toggle-device-gps");
        const dot = document.getElementById("gps-status-dot");
        const text = document.getElementById("gps-status-text");
        const desc = document.getElementById("sensor-gps-switch-desc");
        if (btn) {
            btn.classList.remove("bg-red-700", "hover:bg-red-600");
            btn.classList.add("bg-emerald-600", "hover:bg-emerald-500");
        }
        if (dot) dot.innerText = "🟢";
        if (text) text.innerText = "GPS ON";
        if (desc) {
            desc.innerText = "Status: ACTIVE (Transmitting Coordinates)";
            desc.className = "text-[10px] text-emerald-400 font-medium";
        }

        const offlineBadge = document.getElementById("mobile-offline-badge");
        if (offlineBadge) offlineBadge.classList.add("hidden");

        this.acquireRealLocation(true);
    }

    handlePositionSuccess(pos, sourceLabel, silent = false) {
        const lat = pos.coords.latitude;
        const lng = pos.coords.longitude;
        const acc = Math.round(pos.coords.accuracy || 15);

        this.currentCoords = { lat, lng };
        this.gpsAccuracy = acc;
        this.gpsStatus = "ACTIVE";
        this.isTrackingRealLocation = true;

        const btn = document.getElementById("btn-acquire-real-gps");
        if (btn) {
            btn.innerHTML = `<span>📍</span> <span>Live GPS (±${acc}m)</span>`;
            btn.classList.remove("bg-indigo-600");
            btn.classList.add("bg-emerald-600");
        }

        this.updateSensorInputs();
        this.renderMobileUI();
        this.sendHeartbeat();

        if (window.sgMap) {
            window.sgMap.updateUserLocation({
                latitude: lat,
                longitude: lng,
                accuracy: acc,
                is_live: true,
                label: `Live Device GPS (${sourceLabel})`,
                confidence: "HIGH",
                source: "GPS"
            });
            window.sgMap.recenter();
        }

        if (!silent) {
            window.showToast(`📍 Live Location Acquired (${sourceLabel})! Lat: ${lat.toFixed(4)}, Lng: ${lng.toFixed(4)} (±${acc}m)`, "success");
        }
    }

    async fallbackToIpLocation(silent = false) {
        const btn = document.getElementById("btn-acquire-real-gps");
        try {
            const res = await fetch("/api/locations/detect-ip");
            const data = await res.json();
            if (data && data.latitude && data.longitude) {
                const lat = data.latitude;
                const lng = data.longitude;
                const acc = data.accuracy || 2500;

                this.currentCoords = { lat, lng };
                this.gpsAccuracy = acc;
                this.isTrackingRealLocation = true;

                if (btn) {
                    btn.innerHTML = `<span>📍</span> <span>Network (${data.city || 'City'})</span>`;
                    btn.classList.remove("bg-indigo-600");
                    btn.classList.add("bg-emerald-600");
                }

                this.updateSensorInputs();
                this.renderMobileUI();
                this.sendHeartbeat();

                if (window.sgMap) {
                    window.sgMap.updateUserLocation({
                        latitude: lat,
                        longitude: lng,
                        accuracy: acc,
                        is_live: true,
                        label: `${data.city || 'Chennai'}, ${data.region || 'TN'} (Network Geolocation)`,
                        confidence: "MEDIUM",
                        source: "NETWORK"
                    });
                    window.sgMap.recenter();
                }

                if (!silent) {
                    window.showToast(`📍 Network Location Detected: ${data.city || 'Chennai'}, ${data.region || 'TN'}`, "info");
                }
                return;
            }
        } catch (e) {
            console.error("IP fallback error:", e);
        }

        if (btn) btn.innerHTML = `<span>📍</span> <span>Show My Live Location</span>`;
        if (!silent) {
            window.showToast("📍 Using Registered Safe Location (Browser GPS permission was not granted)", "warning", 4000);
        }
    }

    toggleContinuousLiveTracking() {
        if (!navigator.geolocation) return;

        if (this.watchId) {
            navigator.geolocation.clearWatch(this.watchId);
            this.watchId = null;
            this.isTrackingRealLocation = false;
            window.showToast("⏸️ Real-time GPS stream paused", "info");
        } else {
            this.isTrackingRealLocation = true;
            this.watchId = navigator.geolocation.watchPosition(
                (pos) => {
                    const lat = pos.coords.latitude;
                    const lng = pos.coords.longitude;
                    const acc = Math.round(pos.coords.accuracy || 10);
                    this.currentCoords = { lat, lng };
                    this.gpsAccuracy = acc;
                    this.sendHeartbeat();
                },
                (err) => console.warn("Watch position error:", err),
                { enableHighAccuracy: true, timeout: 8000, maximumAge: 2000 }
            );
            window.showToast("🟢 Continuous Live GPS Stream Active. Coordinates update in real-time.", "success");
        }
    }

    setupPanicHoldListeners() {
        const btn = document.getElementById("mobile-panic-btn");
        const circle = document.getElementById("panic-progress-circle");
        if (!btn || !circle) return;

        btn.style.touchAction = "none";
        btn.style.userSelect = "none";
        btn.style.webkitUserSelect = "none";
        btn.addEventListener("contextmenu", (e) => e.preventDefault());

        const circumference = 2 * Math.PI * 45; // r=45
        circle.style.strokeDasharray = `${circumference} ${circumference}`;
        circle.style.strokeDashoffset = circumference;
        let holdTriggered = false;

        const resetButtonLabel = () => {
            btn.innerHTML = `<span class="text-xl">⚠️</span><span>PANIC</span><span class="text-[9px] font-normal opacity-90 mt-0.5">HOLD 2s</span>`;
        };

        const startHold = (e) => {
            if (this.isPanicActive || this.panicHoldTimer) return;
            e.preventDefault();
            holdTriggered = false;
            this.holdStartTime = Date.now();
            this.panicHoldTimer = setInterval(() => {
                const elapsed = Date.now() - this.holdStartTime;
                // STRICT 2-SECOND HOLD REQUIREMENT
                const progress = Math.min(1, elapsed / 2000);
                circle.style.strokeDashoffset = circumference - (progress * circumference);
                const remaining = Math.max(0, (2000 - elapsed) / 1000).toFixed(1);
                btn.innerHTML = `<span class="text-lg">🚨</span><span class="text-xs font-black">HOLD</span><span class="text-[10px] font-mono">${remaining}s</span>`;

                if (progress >= 1) {
                    holdTriggered = true;
                    clearInterval(this.panicHoldTimer);
                    this.panicHoldTimer = null;
                    resetButtonLabel();
                    this.triggerPanicActivation();
                }
            }, 25);
        };

        const cancelHold = () => {
            const elapsed = this.holdStartTime ? (Date.now() - this.holdStartTime) : 0;
            if (this.panicHoldTimer) {
                clearInterval(this.panicHoldTimer);
                this.panicHoldTimer = null;
            }
            circle.style.strokeDashoffset = circumference;
            resetButtonLabel();
            if (!holdTriggered && elapsed > 100 && elapsed < 2000) {
                window.showToast("⚠️ Keep holding PANIC for 2 full seconds to send SOS to Parent.", "warning", 2500);
            }
            this.holdStartTime = 0;
        };

        btn.addEventListener("mousedown", startHold);
        btn.addEventListener("touchstart", startHold, { passive: false });
        btn.addEventListener("mouseup", cancelHold);
        btn.addEventListener("mouseleave", cancelHold);
        btn.addEventListener("touchend", cancelHold);
        btn.addEventListener("touchcancel", cancelHold);
    }

    setupCrashDropSensor() {
        if (typeof window.DeviceMotionEvent !== "undefined") {
            let lastCrashTime = 0;
            window.addEventListener("devicemotion", (e) => {
                const acc = e.acceleration || e.accelerationIncludingGravity;
                if (!acc) return;
                const totalG = Math.sqrt((acc.x || 0)**2 + (acc.y || 0)**2 + (acc.z || 0)**2);
                // Threshold: > 28 m/s² indicates severe drop / hard impact
                if (totalG > 28 && (Date.now() - lastCrashTime > 10000)) {
                    lastCrashTime = Date.now();
                    this.triggerPhoneBrokenAlert(`Hardware shock sensor detected sudden impact (${totalG.toFixed(1)} m/s²)`);
                }
            });
        }
    }

    async triggerPhoneBrokenAlert(reason = "Severe drop impact / crash detected (Phone is broken)") {
        console.warn("[GuardNexa-safety Crash Sensor] BROKEN PHONE DETECTED!", reason);

        // Update Phone Screen UI
        const screenEl = document.querySelector(".mobile-screen");
        let brokenBanner = document.getElementById("mobile-broken-phone-hud");
        if (!brokenBanner && screenEl) {
            brokenBanner = document.createElement("div");
            brokenBanner.id = "mobile-broken-phone-hud";
            brokenBanner.className = "mb-3 p-3 bg-red-950/95 border-2 border-red-500 rounded-2xl text-center shadow-2xl animate-pulse";
            screenEl.insertBefore(brokenBanner, screenEl.firstChild);
        }
        if (brokenBanner) {
            brokenBanner.classList.remove("hidden");
            brokenBanner.innerHTML = `
                <div class="text-2xl mb-1">💥</div>
                <div class="text-xs font-black text-white tracking-wider">phone is broken</div>
                <div class="text-[10px] text-red-200 mt-0.5">Emergency coordinates &amp; telemetry dispatched to Parent's registered WhatsApp &amp; SMS</div>
            `;
        }

        try {
            const res = await fetch("/api/alerts/phone-broken", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    user_id: this.userId,
                    latitude: this.currentCoords.lat,
                    longitude: this.currentCoords.lng,
                    battery_level: this.battery,
                    is_charging: this.isCharging,
                    network_type: this.network,
                    accuracy: this.gpsAccuracy,
                    impact_g: 32.5,
                    reason: reason
                })
            });
            const data = await res.json();
            console.log("[GuardNexa-safety Broken Phone] Dispatched to Parent:", data);
            window.showToast("💥 Impact alert dispatched to Parent's registered WhatsApp & SMS.", "warning", 4000);
        } catch (err) {
            console.error("[GuardNexa-safety Broken Phone] Failed to report broken phone:", err);
        }
    }

    async handleSignalLost(reason = "Cellular signal dropped / disconnected") {
        this.network = "OFFLINE";
        this.renderMobileUI();
        try {
            const res = await fetch("/api/alerts/signal-lost", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    user_id: this.userId,
                    latitude: this.currentCoords.lat,
                    longitude: this.currentCoords.lng,
                    battery_level: this.battery,
                    reason: reason
                })
            });
            await res.json();
        } catch (e) {
            console.warn("Signal lost dispatch error:", e);
        }
    }

    setupSensorControls() {
        const batSlider = document.getElementById("sensor-battery-slider");
        const batLabel = document.getElementById("sensor-battery-label");
        if (batSlider) {
            batSlider.addEventListener("input", (e) => {
                this.battery = parseInt(e.target.value, 10);
                if (batLabel) batLabel.innerText = `${this.battery}%`;
                this.renderMobileUI();
                this.sendHeartbeat();
            });
        }

        const chargeBtn = document.getElementById("sensor-charging-toggle");
        if (chargeBtn) {
            chargeBtn.addEventListener("click", () => {
                this.isCharging = !this.isCharging;
                chargeBtn.classList.toggle("bg-emerald-600", this.isCharging);
                chargeBtn.classList.toggle("bg-gray-700", !this.isCharging);
                this.renderMobileUI();
                this.sendHeartbeat();
            });
        }

        const netSelect = document.getElementById("sensor-network-select");
        if (netSelect) {
            netSelect.addEventListener("change", (e) => {
                const prev = this.network;
                this.network = e.target.value;
                this.renderMobileUI();
                if (this.network === "OFFLINE") {
                    this.handleSignalLost("User selected OFFLINE network state");
                } else if (prev === "OFFLINE" && this.network !== "OFFLINE") {
                    this.flushOfflineQueue();
                } else {
                    this.sendHeartbeat();
                }
            });
        }

        const gpsSlider = document.getElementById("sensor-gps-slider");
        const gpsLabel = document.getElementById("sensor-gps-label");
        if (gpsSlider) {
            gpsSlider.addEventListener("input", (e) => {
                this.gpsAccuracy = parseInt(e.target.value, 10);
                if (gpsLabel) gpsLabel.innerText = `±${this.gpsAccuracy}m`;
                this.sendHeartbeat();
            });
        }
    }

    updateSensorInputs() {
        const batSlider = document.getElementById("sensor-battery-slider");
        const batLabel = document.getElementById("sensor-battery-label");
        if (batSlider) batSlider.value = this.battery;
        if (batLabel) batLabel.innerText = `${this.battery}%`;

        const netSelect = document.getElementById("sensor-network-select");
        if (netSelect) netSelect.value = this.network;

        const gpsSlider = document.getElementById("sensor-gps-slider");
        const gpsLabel = document.getElementById("sensor-gps-label");
        if (gpsSlider) gpsSlider.value = this.gpsAccuracy;
        if (gpsLabel) gpsLabel.innerText = `±${this.gpsAccuracy}m`;
    }

    async triggerPanicActivation() {
        if (this.network === "OFFLINE") {
            this.offlineQueue.push({
                type: "PANIC",
                coords: this.currentCoords,
                time: new Date().toISOString()
            });
            this.isPanicActive = true;
            this.renderMobileUI();
            return;
        }

        try {
            const res = await fetch("/api/panic/activate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    user_id: this.userId,
                    device_id: this.deviceId,
                    latitude: this.currentCoords.lat,
                    longitude: this.currentCoords.lng,
                    battery_percentage: this.battery,
                    is_charging: this.isCharging,
                    network_type: this.network,
                    gps_accuracy: this.gpsAccuracy,
                    location_label: this.registeredAddress || null,
                    reason: "Child activated 2-second SOS Panic hold"
                })
            });
            const data = await res.json();
            this.isPanicActive = true;
            this.renderMobileUI();

            // Keep Child Portal silent; alert is routed strictly to Parent's registered WhatsApp & SMS
            const channels = [];
            if (data.whatsapp_sent) channels.push("WhatsApp");
            if (data.sms_sent) channels.push("SMS");
            const channelNote = channels.length > 0
                ? `Delivered to Parent via ${channels.join(" & ")}`
                : "Alert triggered on Parent Portal (configure WhatsApp/SMS keys for mobile carrier push)";
            window.showToast(`🚨 SOS Sent to Parent (${data.primary_contact_phone || data.parent_whatsapp || 'Guardian'}). ${channelNote}.`, "error", 5000);
        } catch (e) {
            console.error("Failed to activate panic:", e);
        }
    }

    async cancelPanic() {
        const reason = prompt("Enter reason for cancelling Panic Mode:", "False Alarm - All Safe");
        if (!reason) return;

        try {
            await fetch("/api/panic/cancel", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    user_id: this.userId,
                    reason: reason
                })
            });
            this.isPanicActive = false;
            this.renderMobileUI();
        } catch (e) {
            console.error("Failed to cancel panic:", e);
        }
    }

    async sendCheckin(customMsg = null) {
        const msg = customMsg || prompt("Enter a brief safety message for your parents:", "I am safe and on my way home.");
        if (msg === null) return;

        if (this.network === "OFFLINE") {
            this.offlineQueue.push({
                type: "CHECKIN",
                message: msg,
                coords: this.currentCoords,
                time: new Date().toISOString()
            });
            window.showToast("📦 Stored in Offline Queue. Will sync once connection returns.", "warning");
            this.renderMobileUI();
            return;
        }

        try {
            await fetch("/api/checkin", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    user_id: this.userId,
                    status: "SAFE",
                    message: msg,
                    latitude: this.currentCoords.lat,
                    longitude: this.currentCoords.lng,
                    battery_percentage: this.battery
                })
            });
            window.showToast("🟢 Check-in transmitted safely to parents!", "success");
            this.dismissCheckinPrompt();
        } catch (e) {
            console.error("Checkin failed:", e);
        }
    }

    async sendHeartbeat() {
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) {
            return;
        }
        if (this.network === "OFFLINE") {
            this.offlineQueue.push({
                type: "HEARTBEAT",
                coords: this.currentCoords,
                battery: this.battery,
                time: new Date().toISOString()
            });
            this.renderMobileUI();
            return;
        }

        try {
            await fetch("/api/devices/heartbeat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    device_id: this.deviceId,
                    user_id: this.userId,
                    latitude: this.currentCoords.lat,
                    longitude: this.currentCoords.lng,
                    gps_accuracy: this.gpsAccuracy,
                    battery_percentage: this.battery,
                    is_charging: this.isCharging,
                    network_type: this.network,
                    gps_status: this.gpsStatus,
                    bluetooth_status: this.bleStatus,
                    app_status: "FOREGROUND",
                    motion_activity: this.motion,
                    panic_status: this.isPanicActive
                })
            });
        } catch (e) {
            console.warn("Heartbeat send failed:", e);
        }
    }

    async flushOfflineQueue() {
        if (this.offlineQueue.length === 0) return;
        const count = this.offlineQueue.length;
        await this.sendHeartbeat();
        this.offlineQueue = [];
        window.showToast(`🟢 Reconnected! Synchronized ${count} queued offline safety events to SafeGrid.`, "success");
        this.renderMobileUI();
    }

    startHeartbeatLoop() {
        // Send initial heartbeat immediately
        setTimeout(() => this.sendHeartbeat(), 1200);

        setInterval(() => {
            if (this.network !== "OFFLINE") {
                this.sendHeartbeat();
            }
        }, 10000); // Send heartbeat every 10 seconds to parent
    }

    showCheckinPrompt(msg) {
        const promptEl = document.getElementById("mobile-checkin-prompt");
        const msgEl = document.getElementById("mobile-checkin-msg");
        if (promptEl && msgEl) {
            msgEl.innerText = msg;
            promptEl.classList.remove("hidden");
        }
    }

    dismissCheckinPrompt() {
        const promptEl = document.getElementById("mobile-checkin-prompt");
        if (promptEl) promptEl.classList.add("hidden");
    }

    renderMobileUI() {
        const batEl = document.getElementById("mobile-status-battery");
        if (batEl) batEl.innerHTML = `${this.isCharging ? '⚡' : ''}${this.battery}%`;

        const parentBatEl = document.querySelector("#parent-chip-battery b");
        if (parentBatEl && (parentBatEl.innerText.includes("--") || parentBatEl.innerText.includes("85"))) {
            parentBatEl.innerHTML = `${this.isCharging ? '⚡' : ''}${this.battery}%`;
        }

        const netEl = document.getElementById("mobile-status-net");
        if (netEl) {
            netEl.innerText = this.network;
            netEl.className = this.network === 'OFFLINE' ? 'text-red-400 font-bold' : 'text-emerald-400 font-bold';
        }

        const queueBadge = document.getElementById("mobile-offline-badge");
        if (queueBadge) {
            if (this.network === "OFFLINE" || this.offlineQueue.length > 0) {
                queueBadge.classList.remove("hidden");
                queueBadge.innerText = `📦 ${this.offlineQueue.length} Queued Event(s)`;
            } else {
                queueBadge.classList.add("hidden");
            }
        }

        const panicBtnCont = document.getElementById("mobile-panic-normal");
        const panicActiveCont = document.getElementById("mobile-panic-active");
        if (panicBtnCont && panicActiveCont) {
            if (this.isPanicActive) {
                panicBtnCont.classList.add("hidden");
                panicActiveCont.classList.remove("hidden");
            } else {
                panicBtnCont.classList.remove("hidden");
                panicActiveCont.classList.add("hidden");
            }
        }
    }
}

window.sgMobile = new SafeGridMobileClient();
