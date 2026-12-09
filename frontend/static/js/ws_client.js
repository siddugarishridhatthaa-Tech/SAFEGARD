/**
 * SafeGrid - Auth Fetch Interceptor, WebSocket Client & Real-time Event Bus
 */
(function installAuthFetchInterceptor() {
    if (window.__sgFetchPatched) return;
    window.__sgFetchPatched = true;
    const origFetch = window.fetch.bind(window);

    window.isSafeGridAuthenticated = function() {
        return Boolean(localStorage.getItem("safegrid_token"));
    };

    window.fetch = function(input, init = {}) {
        try {
            const url = typeof input === "string" ? input : (input && input.url) || "";
            const isLocalApi = url.startsWith("/api/") || url.startsWith(window.location.origin + "/api/");
            const token = localStorage.getItem("safegrid_token");
            if (isLocalApi && token) {
                const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined) || {});
                if (!headers.has("Authorization")) {
                    headers.set("Authorization", `Bearer ${token}`);
                }
                init = Object.assign({}, init, { headers });
            }
        } catch (e) {}
        return origFetch(input, init);
    };
})();

class SafeGridWS {
    constructor() {
        this.socket = null;
        this.listeners = new Map();
        this.reconnectInterval = 3000;
        this.isConnected = false;
        this.init();
    }

    init() {
        const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
        const wsUrl = `${protocol}//${window.location.host}/ws`;

        try {
            this.socket = new WebSocket(wsUrl);

            this.socket.onopen = () => {
                console.log("[SafeGrid WS] Connected to real-time event stream");
                this.isConnected = true;
                this.emit("connection_status", { status: "CONNECTED" });
            };

            this.socket.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    if (data.event) {
                        this.emit(data.event, data);
                    }
                    this.emit("ALL", data);
                } catch (err) {
                    console.error("[SafeGrid WS] Failed to parse message:", err);
                }
            };

            this.socket.onclose = () => {
                this.isConnected = false;
                this.emit("connection_status", { status: "DISCONNECTED" });
                setTimeout(() => this.init(), this.reconnectInterval);
            };

            this.socket.onerror = (err) => {
                console.warn("[SafeGrid WS] Socket error:", err);
                this.socket.close();
            };
        } catch (e) {
            console.error("[SafeGrid WS] Init error:", e);
            setTimeout(() => this.init(), this.reconnectInterval);
        }
    }

    on(event, callback) {
        if (!this.listeners.has(event)) {
            this.listeners.set(event, []);
        }
        this.listeners.get(event).push(callback);
    }

    emit(event, data) {
        if (this.listeners.has(event)) {
            this.listeners.get(event).forEach(cb => {
                try { cb(data); } catch (e) { console.error(`Error in WS callback for ${event}:`, e); }
            });
        }
    }
}

window.sgWS = new SafeGridWS();
