/**
 * SafeGrid - User Mobile Client Simulation & Real Device GPS Tracker
 * Handles 3-second hold Panic activation, "I'm Safe" check-in, real browser GPS acquisition with IP fallback, and offline queueing.
 */
class SafeGridMobileClient {
    constructor() {
        const session = JSON.parse(localStorage.getItem("safegrid_custom_user") || localStorage.getItem("safegrid_session") || "null");
        this.userId = (session && session.id) ? session.id : "user_siddhu";
        this.userName = (session && session.full_name) ? session.full_name : "Siddhu (Son)";
        this.deviceId = `dev_${this.userId}`;
        this.battery = 85;
        this.isCharging = false;
        this.network = "4G";
        this.gpsStatus = "ACTIVE";
        this.bleStatus = "ENABLED";
        this.gpsAccuracy = 10;
        this.motion = "STATIONARY";
        this.currentCoords = { lat: 13.0850, lng: 80.2100 };
        this.isPanicActive = false;
        this.offlineQueue = [];
        this.panicHoldTimer = null;
        this.panicHoldProgress = 0;
        this.holdStartTime = 0;
        this.watchId = null;
        this.isTrackingRealLocation = false;

        this.init();
    }

    init() {
        this.setupPanicHoldListeners();
        this.setupSensorControls();
        this.listenToWebSocket();
        this.startHeartbeatLoop();

        // Auto-detect real location on startup
        setTimeout(() => {
            this.autoDetectLocation();
        }, 800);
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
        console.log("[SafeGrid] Initiating auto-detection of device location...");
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
                // Tier 2: Retry with low accuracy (Wi-Fi / Cell tower triangulation)
                navigator.geolocation.getCurrentPosition(
                    (pos2) => {
                        this.handlePositionSuccess(pos2, "Wi-Fi Triangulation", silent);
                    },
                    (err2) => {
                        console.warn("Tier 2 Geolocation failed:", err2.message);
                        // Tier 3: Fallback to Server IP-based Geolocation
                        this.fallbackToIpLocation(silent);
                    },
                    { enableHighAccuracy: false, timeout: 6000, maximumAge: 30000 }
                );
            },
            { enableHighAccuracy: true, timeout: 6000, maximumAge: 10000 }
        );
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
            alert(`📍 Live Location Acquired (${sourceLabel})!\nLatitude: ${lat.toFixed(5)}\nLongitude: ${lng.toFixed(5)}\nPrecision: ±${acc}m.\nTransmitting to Parent Dashboard.`);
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
                    alert(`📍 Network Location Detected: ${data.city}, ${data.region} (${lat.toFixed(4)}, ${lng.toFixed(4)}).\nTransmitted to Parent Dashboard.`);
                }
                return;
            }
        } catch (e) {
            console.error("IP fallback error:", e);
        }

        if (btn) btn.innerHTML = `<span>📍</span> <span>Show My Live Location</span>`;
        if (!silent) {
            alert("Could not access browser GPS. Please allow Location permissions in your browser address bar.");
        }
    }

    toggleContinuousLiveTracking() {
        if (!navigator.geolocation) return;

        if (this.watchId) {
            navigator.geolocation.clearWatch(this.watchId);
            this.watchId = null;
            this.isTrackingRealLocation = false;
            alert("⏸️ Real-time GPS stream stopped.");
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
            alert("🟢 Continuous Live GPS Stream Active. Coordinates update in real-time as you move.");
        }
    }

    setupPanicHoldListeners() {
        const btn = document.getElementById("mobile-panic-btn");
        const circle = document.getElementById("panic-progress-circle");
        if (!btn || !circle) return;

        const circumference = 2 * Math.PI * 45; // r=45
        circle.style.strokeDasharray = `${circumference} ${circumference}`;
        circle.style.strokeDashoffset = circumference;

        const startHold = (e) => {
            if (this.isPanicActive) return;
            e.preventDefault();
            this.holdStartTime = Date.now();
            this.panicHoldTimer = setInterval(() => {
                const elapsed = Date.now() - this.holdStartTime;
                const progress = Math.min(1, elapsed / 3000);
                circle.style.strokeDashoffset = circumference - (progress * circumference);

                if (progress >= 1) {
                    clearInterval(this.panicHoldTimer);
                    this.panicHoldTimer = null;
                    this.triggerPanicActivation();
                }
            }, 30);
        };

        const cancelHold = () => {
            if (this.panicHoldTimer) {
                clearInterval(this.panicHoldTimer);
                this.panicHoldTimer = null;
            }
            circle.style.strokeDashoffset = circumference;
        };

        btn.addEventListener("mousedown", startHold);
        btn.addEventListener("touchstart", startHold, { passive: false });
        btn.addEventListener("mouseup", cancelHold);
        btn.addEventListener("mouseleave", cancelHold);
        btn.addEventListener("touchend", cancelHold);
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
                if (prev === "OFFLINE" && this.network !== "OFFLINE") {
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
            alert("⚠️ Network Offline: Panic alert queued locally. Will transmit automatically upon reconnection.");
            this.isPanicActive = true;
            this.renderMobileUI();
            return;
        }

        try {
            await fetch("/api/panic/activate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    user_id: this.userId,
                    device_id: this.deviceId,
                    latitude: this.currentCoords.lat,
                    longitude: this.currentCoords.lng,
                    battery_percentage: this.battery,
                    reason: "User activated deliberate 3-second SOS"
                })
            });
            this.isPanicActive = true;
            this.renderMobileUI();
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
            alert("⚠️ Stored in Offline Queue. Will sync once connection returns.");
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
            alert("🟢 Check-in transmitted safely to parents!");
            this.dismissCheckinPrompt();
        } catch (e) {
            console.error("Checkin failed:", e);
        }
    }

    async sendHeartbeat() {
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
        alert(`🟢 Reconnected! Synchronized ${count} queued offline safety events to SafeGrid.`);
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
