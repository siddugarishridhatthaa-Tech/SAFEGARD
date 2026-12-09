/**
 * GuardNexa-safety - Enhanced Map Controller with Google Maps & Danger Zone Categorization (Forest & Abandoned)
 */
class SafeGridMapController {
    constructor(containerId = "safegrid-map") {
        this.containerId = containerId;
        this.map = null;
        this.tileLayer = null;
        this.currentMarker = null;
        this.accuracyCircle = null;
        this.parentMarker = null;
        this.parentAccuracyCircle = null;
        this.parentLocation = null;
        this.routePolyline = null;
        this.breadcrumbMarkers = [];
        this.safeZoneLayers = [];
        this.dangerZoneLayers = [];
        this.policeStationLayers = [];
        this.crowdLayer = null;
        this.currentLocation = { lat: 13.0820, lng: 80.2150 };
        this.dangerZonesCache = [];
        this.safeZonesCache = [];
        this.policeStationsCache = [];
        this.geographicFeaturesCache = [];
        this.geographicFeatureLayers = [];
        this.isPositionLocked = false;
        this.markingZoneType = null;
        this.activeFilter = "ALL";
        this.googleMapsApiKey = "";
    }

    async init() {
        if (this.map) return;
        const mapEl = document.getElementById(this.containerId);
        if (!mapEl) return;

        let defaultStyle = "osm";
        try {
            const cfgRes = await fetch("/api/config/public");
            if (cfgRes.ok) {
                const cfg = await cfgRes.json();
                this.googleMapsApiKey = cfg.google_maps_api_key || "";
                if (this.googleMapsApiKey) defaultStyle = "google";
            }
        } catch (e) {}

        this.map = L.map(this.containerId, {
            center: [13.0400, 80.2100],
            zoom: 12,
            zoomControl: false
        });

        L.control.zoom({ position: 'bottomright' }).addTo(this.map);
        this.switchMapStyle(defaultStyle);

        this.setupMapClickZoneCreation();
        this.loadZones();
        this.loadGeographicFeatures();
        this.loadHistory();
    }

    switchMapStyle(style = "google") {
        if (!this.map) return;
        if (this.tileLayer) {
            this.map.removeLayer(this.tileLayer);
            this.tileLayer = null;
        }

        const apiKey = this.googleMapsApiKey || "";
        if (!apiKey && (style === "google" || style === "satellite" || style === "terrain")) {
            style = "osm";
        }
        let tileUrl = "";
        let tileOptions = {};

        switch (style) {
            case "satellite":
                // Google Hybrid Satellite
                tileUrl = `https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}&key=${apiKey}`;
                tileOptions = {
                    maxZoom: 20,
                    subdomains: ['mt0', 'mt1', 'mt2', 'mt3'],
                    attribution: '&copy; Google Maps Satellite'
                };
                break;
            case "terrain":
                // Google Terrain
                tileUrl = `https://mt1.google.com/vt/lyrs=p&x={x}&y={y}&z={z}&key=${apiKey}`;
                tileOptions = {
                    maxZoom: 20,
                    subdomains: ['mt0', 'mt1', 'mt2', 'mt3'],
                    attribution: '&copy; Google Maps Terrain'
                };
                break;
            case "osm":
                // OpenStreetMap
                tileUrl = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
                tileOptions = {
                    maxZoom: 19,
                    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                };
                break;
            case "voyager":
                // Carto Voyager
                tileUrl = "https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png";
                tileOptions = {
                    maxZoom: 20,
                    subdomains: 'abcd',
                    attribution: '&copy; <a href="https://carto.com/">CARTO</a>'
                };
                break;
            case "google":
            default:
                // Google Maps Standard Roadmap
                tileUrl = `https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}&key=${apiKey}`;
                tileOptions = {
                    maxZoom: 20,
                    subdomains: ['mt0', 'mt1', 'mt2', 'mt3'],
                    attribution: '&copy; Google Maps'
                };
                break;
        }

        try {
            this.tileLayer = L.tileLayer(tileUrl, tileOptions).addTo(this.map);
        } catch (e) {
            console.error("Failed to load tile layer, falling back to OSM:", e);
            this.tileLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19 }).addTo(this.map);
        }

        const sel = document.getElementById("map-style-selector");
        if (sel && sel.value !== style) {
            sel.value = style;
        }
    }

    togglePositionLock() {
        if (!this.map) return false;
        this.isPositionLocked = !this.isPositionLocked;
        if (this.isPositionLocked) {
            this.map.dragging.disable();
            this.map.touchZoom.disable();
            this.map.doubleClickZoom.disable();
            this.map.scrollWheelZoom.disable();
            this.map.boxZoom.disable();
            this.map.keyboard.disable();
            if (this.map.tap) this.map.tap.disable();
        } else {
            this.map.dragging.enable();
            this.map.touchZoom.enable();
            this.map.doubleClickZoom.enable();
            this.map.scrollWheelZoom.enable();
            this.map.boxZoom.enable();
            this.map.keyboard.enable();
            if (this.map.tap) this.map.tap.enable();
        }
        return this.isPositionLocked;
    }

    startMarkingZone(type) {
        this.markingZoneType = type;
        const label = type === 'ALLOWED' ? '🟢 Allowed Safe Place' : '🔴 Disallowed Hazard Place';
        window.showToast(`📍 Boundary Placement: Click on the map to define center for ${label}`, "info", 4000);
    }

    setupMapClickZoneCreation() {
        if (!this.map) return;

        this.map.on("click", (e) => {
            const { lat, lng } = e.latlng;

            if (this.markingZoneType) {
                const type = this.markingZoneType;
                this.markingZoneType = null;
                this.handleParentBoundaryCreation(type, lat, lng);
                return;
            }

            const popupContent = `
                <div class="p-2 text-xs font-sans max-w-[240px]">
                    <div class="font-bold text-gray-800 text-sm mb-1.5">📍 Mark Zone on Google Map</div>
                    <div class="text-[10px] text-gray-500 font-mono mb-2">Lat: ${lat.toFixed(4)}, Lng: ${lng.toFixed(4)}</div>
                    <div class="space-y-1.5">
                        <button onclick="window.sgMap.handleParentBoundaryCreation('ALLOWED', ${lat}, ${lng})" class="w-full py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded font-bold text-xs flex items-center justify-center space-x-1 shadow-sm">
                            <span>🟢</span> <span>Mark Allowed Place</span>
                        </button>
                        <button onclick="window.sgMap.handleParentBoundaryCreation('DISALLOWED', ${lat}, ${lng})" class="w-full py-1.5 bg-red-700 hover:bg-red-600 text-white rounded font-bold text-xs flex items-center justify-center space-x-1 shadow-sm">
                            <span>🔴</span> <span>Mark Disallowed Place</span>
                        </button>
                        <button onclick="window.sgMap.promptCreateZone('SAFE', ${lat}, ${lng})" class="w-full py-1.5 bg-teal-600 hover:bg-teal-500 text-white rounded font-bold text-xs flex items-center justify-center space-x-1">
                            <span>🛡️</span> <span>Add Standard Safe Zone</span>
                        </button>
                        <button onclick="window.sgMap.promptCreateZone('FOREST', ${lat}, ${lng})" class="w-full py-1.5 bg-green-800 hover:bg-green-700 text-white rounded font-bold text-xs flex items-center justify-center space-x-1">
                            <span>🌲</span> <span>Mark Forest Hazard</span>
                        </button>
                        <button onclick="window.sgMap.promptCreateZone('ABANDONED', ${lat}, ${lng})" class="w-full py-1.5 bg-amber-700 hover:bg-amber-600 text-white rounded font-bold text-xs flex items-center justify-center space-x-1">
                            <span>🏚️</span> <span>Mark Abandoned Hazard</span>
                        </button>
                    </div>
                </div>
            `;
            L.popup().setLatLng(e.latlng).setContent(popupContent).openOn(this.map);
        });
    }

    async handleParentBoundaryCreation(type, lat, lng) {
        if (this.map) this.map.closePopup();

        if (type === 'ALLOWED') {
            const defaultName = "College Campus / Father Office";
            const name = prompt("Enter label for Allowed Safe Place (e.g. College, Grandma Home, Library):", defaultName);
            if (!name) return;

            const radiusStr = prompt("Enter permitted boundary radius in meters (default 400m):", "400");
            const radius = parseFloat(radiusStr) || 400.0;

            try {
                const res = await fetch("/api/zones/parent-boundary", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        user_id: "user_siddhu",
                        zone_type: "ALLOWED",
                        name: name,
                        latitude: lat,
                        longitude: lng,
                        radius_meters: radius,
                        source: "Parent Defined Safe Boundary"
                    })
                });
                const data = await res.json();
                window.showToast(`🟢 Allowed Place '${name}' created!`, "success");
                this.loadZones();
            } catch (err) {
                console.error("Failed to create allowed parent boundary:", err);
                window.showToast("Error registering allowed place", "error");
            }
        } else {
            const defaultName = "Restricted Out-of-Bounds Zone";
            const name = prompt("Enter label for Disallowed Place (e.g. Unlit Canal Bank, Derelict Quarry):", defaultName);
            if (!name) return;

            const reason = prompt("Enter reason why this place is prohibited for your child:", "Disallowed by Parent: High risk / restricted nocturnal area");
            if (!reason) return;

            const radiusStr = prompt("Enter prohibited boundary radius in meters (default 350m):", "350");
            const radius = parseFloat(radiusStr) || 350.0;

            try {
                const res = await fetch("/api/zones/parent-boundary", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        user_id: "user_siddhu",
                        zone_type: "DISALLOWED",
                        name: name,
                        latitude: lat,
                        longitude: lng,
                        radius_meters: radius,
                        reason: reason,
                        risk_level: "HIGH_RISK",
                        source: "Parent Defined Prohibited Boundary"
                    })
                });
                const data = await res.json();
                window.showToast(`🔴 Disallowed Place '${name}' registered! Immediate alert will trigger if breached.`, "warning", 4500);
                this.loadZones();
            } catch (err) {
                console.error("Failed to create disallowed parent boundary:", err);
                window.showToast("Error registering disallowed place", "error");
            }
        }
    }

    async promptCreateZone(type, lat, lng) {
        this.map.closePopup();

        let defaultName = "";
        let defaultReason = "";
        let riskLevel = "ELEVATED_RISK";

        if (type === "SAFE") {
            defaultName = "Grandparent's Home";
        } else if (type === "FOREST") {
            defaultName = "🌲 Reserve Forest Scrub Buffer";
            defaultReason = "Dense unlit forest vegetation, restricted nocturnal access & wildlife presence";
            riskLevel = "HIGH_RISK";
        } else if (type === "ABANDONED") {
            defaultName = "🏚️ Derelict Warehouse / Abandoned Yard";
            defaultReason = "Uninhabited derelict structure, structural collapse hazard & zero surveillance";
            riskLevel = "HIGH_RISK";
        }

        const name = prompt(`Enter name for this ${type} Zone:`, defaultName);
        if (!name) return;

        const radiusStr = prompt("Enter protection radius in meters (e.g. 300, 500, or 650):", type === "FOREST" ? "500" : "300");
        const radius = parseFloat(radiusStr) || 300.0;

        if (type === "SAFE") {
            try {
                await fetch("/api/zones/safe", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        name: name,
                        latitude: lat,
                        longitude: lng,
                        radius_meters: radius,
                        type: "CUSTOM"
                    })
                });
                window.showToast(`🟢 Safe Zone '${name}' registered!`, "success");
                this.loadZones();
            } catch (err) {
                console.error("Failed to create safe zone:", err);
                window.showToast("Failed to create safe zone", "error");
            }
        } else {
            const reason = prompt("Enter verifiable safety reason for flagging this hazard area:", defaultReason);
            if (!reason) return;

            try {
                await fetch("/api/zones/danger", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        name: name,
                        latitude: lat,
                        longitude: lng,
                        radius_meters: radius,
                        risk_level: riskLevel,
                        reason: reason,
                        source: "Parent / User Configured Safety Boundary"
                    })
                });
                window.showToast(`⚠️ Hazard Zone '${name}' registered successfully!`, "warning");
                this.loadZones();
            } catch (err) {
                console.error("Failed to create danger zone:", err);
                window.showToast("Failed to create hazard zone", "error");
            }
        }
    }

    async loadZones() {
        try {
            if (window.isSafeGridAuthenticated && window.isSafeGridAuthenticated()) {
                const szRes = await fetch("/api/zones/safe/user_siddhu");
                if (szRes.ok) {
                    const szData = await szRes.json();
                    this.safeZonesCache = szData.safe_zones || [];
                    this.renderSafeZones(this.safeZonesCache);
                }

                const dzRes = await fetch("/api/zones/danger");
                if (dzRes.ok) {
                    const dzData = await dzRes.json();
                    this.dangerZonesCache = dzData.danger_zones || [];
                    this.renderDangerZones(this.dangerZonesCache);
                }
            }

            // Automatically load and show nearby police stations around live coordinates
            await this.loadNearbyPoliceStations();
        } catch (e) {
            console.error("Failed to load map zones:", e);
        }
    }

    async loadGeographicFeatures() {
        try {
            const res = await fetch("/api/police/geographic-features");
            if (!res.ok) return;
            const data = await res.json();
            this.geographicFeaturesCache = data.features || data.geographic_features || [];
            this.renderGeographicFeatures(this.geographicFeaturesCache);
        } catch (e) {
            console.error("Failed to load geographic features:", e);
        }
    }

    renderGeographicFeatures(features) {
        if (!this.map) return;
        this.geographicFeatureLayers.forEach(l => this.map.removeLayer(l));
        this.geographicFeatureLayers = [];

        features.forEach(f => {
            const isBridge = f.feature_type === 'BRIDGE';
            const iconEmoji = isBridge ? '🌉' : '🌊';
            const bgCol = isBridge ? '#6366f1' : '#06b6d4';
            const borderCol = isBridge ? '#4338ca' : '#0891b2';

            const markerIcon = L.divIcon({
                className: `geo-${f.feature_type.toLowerCase()}-marker`,
                html: `
                    <div style="background: ${bgCol}; border: 2.5px solid #ffffff; border-radius: 9999px; width: 32px; height: 32px; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 12px rgba(0,0,0,0.35); font-size: 15px; cursor: pointer;">
                        ${iconEmoji}
                    </div>
                `,
                iconSize: [32, 32],
                iconAnchor: [16, 16]
            });

            const marker = L.marker([f.latitude, f.longitude], { icon: markerIcon }).addTo(this.map);

            const circle = L.circle([f.latitude, f.longitude], {
                radius: 250,
                color: borderCol,
                fillColor: bgCol,
                fillOpacity: 0.16,
                weight: 2,
                dashArray: isBridge ? '4, 4' : '2, 6'
            }).addTo(this.map);

            marker.bindPopup(`
                <div style="font-family: inherit; font-size: 12px; color: #111827; min-width: 230px; padding: 4px;">
                    <div style="display: flex; align-items: center; gap: 6px; font-weight: 900; color: ${isBridge ? '#4338ca' : '#0891b2'}; font-size: 13px;">
                        <span>${iconEmoji}</span> <span>${f.name}</span>
                    </div>
                    <div style="color: #4b5563; font-size: 11px; margin-top: 4px;"><b>District:</b> ${f.district || 'Tamil Nadu'}</div>
                    <div style="color: #374151; font-size: 11px; margin-top: 2px;">${f.details || ''}</div>
                    <div style="background-color: ${isBridge ? '#eef2ff' : '#ecfeff'}; border: 1px solid ${isBridge ? '#c7d2fe' : '#a5f3fc'}; border-radius: 6px; padding: 4px 8px; margin-top: 6px; font-size: 10px; font-family: monospace; color: #374151;">
                        📍 ${f.latitude.toFixed(4)}°N, ${f.longitude.toFixed(4)}°E
                    </div>
                    <div style="margin-top: 8px; text-align: right;">
                        <a href="https://www.google.com/maps?q=${f.latitude},${f.longitude}" target="_blank" style="color: #2563eb; font-weight: bold; font-size: 11px; text-decoration: underline;">Open in Google Maps ↗</a>
                    </div>
                </div>
            `);

            marker.bindTooltip(`<b>${iconEmoji} ${f.name}</b><br><span style="color: #4b5563; font-size: 10px;">${f.district}</span>`, { direction: 'top' });

            this.geographicFeatureLayers.push(marker);
            this.geographicFeatureLayers.push(circle);
        });
    }

    filterZones(filterType) {
        this.activeFilter = filterType;
        if (filterType === "ALL") {
            this.renderSafeZones(this.safeZonesCache);
            this.renderDangerZones(this.dangerZonesCache);
            this.renderPoliceStations(this.policeStationsCache);
            this.renderGeographicFeatures(this.geographicFeaturesCache);
        } else if (filterType === "FOREST") {
            this.renderSafeZones([]);
            this.renderPoliceStations([]);
            this.renderGeographicFeatures([]);
            const filtered = this.dangerZonesCache.filter(z => z.name.includes("🌲") || z.name.toLowerCase().includes("forest") || z.name.toLowerCase().includes("marsh") || (z.reason && z.reason.toLowerCase().includes("forest")));
            this.renderDangerZones(filtered);
        } else if (filterType === "ABANDONED") {
            this.renderSafeZones([]);
            this.renderPoliceStations([]);
            this.renderGeographicFeatures([]);
            const filtered = this.dangerZonesCache.filter(z => z.name.includes("🏚️") || z.name.toLowerCase().includes("abandoned") || z.name.toLowerCase().includes("kiln") || (z.reason && (z.reason.toLowerCase().includes("abandoned") || z.reason.toLowerCase().includes("derelict"))));
            this.renderDangerZones(filtered);
        } else if (filterType === "SAFE") {
            this.renderDangerZones([]);
            this.renderPoliceStations([]);
            this.renderGeographicFeatures([]);
            this.renderSafeZones(this.safeZonesCache);
        } else if (filterType === "POLICE") {
            this.renderDangerZones([]);
            this.renderSafeZones([]);
            this.renderGeographicFeatures([]);
            this.renderPoliceStations(this.policeStationsCache);
            if (this.policeStationsCache.length > 0) {
                this.map.setView([this.policeStationsCache[0].latitude, this.policeStationsCache[0].longitude], 12);
            }
        } else if (filterType === "BRIDGES") {
            this.renderDangerZones([]);
            this.renderSafeZones([]);
            this.renderPoliceStations([]);
            const bridges = this.geographicFeaturesCache.filter(f => f.feature_type === 'BRIDGE');
            this.renderGeographicFeatures(bridges);
            if (bridges.length > 0) {
                this.map.setView([bridges[0].latitude, bridges[0].longitude], 12);
            }
        } else if (filterType === "RIVERS") {
            this.renderDangerZones([]);
            this.renderSafeZones([]);
            this.renderPoliceStations([]);
            const rivers = this.geographicFeaturesCache.filter(f => f.feature_type === 'RIVER');
            this.renderGeographicFeatures(rivers);
            if (rivers.length > 0) {
                this.map.setView([rivers[0].latitude, rivers[0].longitude], 12);
            }
        }
    }

    renderPoliceStations(stations) {
        if (!this.map) return;
        this.policeStationLayers.forEach(l => this.map.removeLayer(l));
        this.policeStationLayers = [];

        stations.forEach(st => {
            const policeIcon = L.divIcon({
                className: 'police-station-marker-icon',
                html: `
                    <div style="background: #1d4ed8; border: 2.5px solid #ffffff; border-radius: 9999px; width: 34px; height: 34px; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 14px rgba(29,78,216,0.6); font-size: 16px; cursor: pointer;">
                        🚔
                    </div>
                `,
                iconSize: [34, 34],
                iconAnchor: [17, 17]
            });

            const marker = L.marker([st.latitude, st.longitude], { icon: policeIcon }).addTo(this.map);

            const circle = L.circle([st.latitude, st.longitude], {
                radius: 300,
                color: '#2563eb',
                fillColor: '#1d4ed8',
                fillOpacity: 0.12,
                weight: 1.5,
                dashArray: '4, 4'
            }).addTo(this.map);

            const distMeters = this.currentLocation ? this.calculateDistanceMeters(this.currentLocation.lat, this.currentLocation.lng, st.latitude, st.longitude) : 0;
            const distKm = (distMeters / 1000).toFixed(2);

            marker.bindPopup(`
                <div style="font-family: inherit; font-size: 12px; color: #111827; min-width: 230px; padding: 4px;">
                    <div style="display: flex; align-items: center; gap: 6px; font-weight: 900; color: #1e40af; font-size: 13px;">
                        <span>🚔</span> <span>${st.name}</span>
                    </div>
                    <div style="color: #4b5563; font-size: 11px; margin-top: 4px;">${st.address}</div>
                    
                    <div style="background-color: #fee2e2; border: 1.5px solid #ef4444; border-radius: 8px; padding: 6px 8px; margin-top: 6px; display: flex; align-items: center; justify-content: space-between;">
                        <div>
                            <span style="font-size: 10px; font-weight: 800; color: #991b1b; text-transform: uppercase; display: block;">🚨 POLICE EMERGENCY NUMBER:</span>
                            <span style="font-size: 16px; font-weight: 900; color: #dc2626; font-family: monospace;">100</span>
                        </div>
                        <a href="tel:100" style="display: inline-block; background-color: #dc2626; color: white; padding: 5px 10px; border-radius: 6px; font-size: 11px; font-weight: 900; text-decoration: none; box-shadow: 0 2px 4px rgba(220,38,38,0.3);">🚨 Call 100</a>
                    </div>

                    <div style="background-color: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; padding: 6px; margin-top: 6px;">
                        <div style="font-weight: 700; color: #1e40af; font-size: 11px;">📞 Station Desk: <a href="tel:${st.phone_number}" style="color: #2563eb; text-decoration: underline;">${st.phone_number}</a></div>
                        <div style="color: #6b7280; font-size: 10px; margin-top: 2px;">Jurisdiction: ${st.jurisdiction}</div>
                        <div style="color: #059669; font-weight: 700; font-size: 11px; margin-top: 2px;">📍 ${distKm} km from your live location</div>
                    </div>
                    
                    <div style="margin-top: 8px; display: flex; gap: 6px; justify-content: flex-end;">
                        <a href="tel:100" style="background-color: #dc2626; color: white; padding: 5px 12px; border-radius: 8px; font-size: 11px; font-weight: 900; text-decoration: none;">🚨 Dial 100</a>
                        <a href="tel:${st.phone_number}" style="background-color: #2563eb; color: white; padding: 5px 12px; border-radius: 8px; font-size: 11px; font-weight: 800; text-decoration: none;">📞 Station Desk</a>
                    </div>
                </div>
            `);

            marker.bindTooltip(`<b>🚔 ${st.name}</b><br><span style="color: #dc2626; font-weight: 900;">🚨 Police Emergency: 100</span><br><span style="color: #2563eb; font-weight: 600;">📞 Desk: ${st.phone_number}</span>`, { direction: 'top' });

            this.policeStationLayers.push(marker);
            this.policeStationLayers.push(circle);
        });
    }

    calculateDistanceMeters(lat1, lon1, lat2, lon2) {
        const R = 6371000;
        const dLat = (lat2 - lat1) * Math.PI / 180;
        const dLon = (lon2 - lon1) * Math.PI / 180;
        const a = Math.sin(dLat/2) * Math.sin(dLat/2) +
                  Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
                  Math.sin(dLon/2) * Math.sin(dLon/2);
        const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
        return R * c;
    }

    renderSafeZones(zones) {
        if (!this.map) return;
        this.safeZoneLayers.forEach(l => this.map.removeLayer(l));
        this.safeZoneLayers = [];

        zones.forEach(z => {
            const circle = L.circle([z.latitude, z.longitude], {
                radius: z.radius_meters || 150,
                color: '#10b981',
                fillColor: '#10b981',
                fillOpacity: 0.15,
                weight: 2,
                dashArray: '4, 4'
            }).addTo(this.map);

            const iconMap = { 'HOME': '🏠', 'COLLEGE': '🎓', 'OFFICE': '🏢', 'GYM': '🏋️', 'CUSTOM': '🛡️' };
            const icon = iconMap[z.type] || '🛡️';

            circle.bindTooltip(`
                <div class="font-sans text-xs font-semibold p-1">
                    <span class="mr-1">${icon}</span> ${z.name} <span class="text-emerald-400 font-bold">(Safe Zone)</span>
                    <div class="text-[10px] text-gray-400">Radius: ${z.radius_meters}m</div>
                </div>
            `, { permanent: false, direction: 'top' });

            this.safeZoneLayers.push(circle);
        });
    }

    renderDangerZones(zones) {
        if (!this.map) return;
        this.dangerZoneLayers.forEach(l => this.map.removeLayer(l));
        this.dangerZoneLayers = [];

        zones.forEach(z => {
            const isForest = z.name.includes("🌲") || z.name.toLowerCase().includes("forest") || z.name.toLowerCase().includes("marsh");
            const isAbandoned = z.name.includes("🏚️") || z.name.toLowerCase().includes("abandoned") || z.name.toLowerCase().includes("kiln") || z.name.toLowerCase().includes("derelict");
            const isHighRisk = z.risk_level === 'HIGH_RISK';

            let color = '#ef4444'; // Red default
            let fillColor = '#ef4444';
            let icon = '⚠️';

            if (isForest) {
                color = '#dc2626';
                fillColor = '#15803d'; // Forest green overlay with red warning ring
                icon = '🌲';
            } else if (isAbandoned) {
                color = '#ea580c'; // Burnt orange
                fillColor = '#7c2d12';
                icon = '🏚️';
            } else if (z.risk_level === 'CAUTION') {
                color = '#f59e0b';
                fillColor = '#f59e0b';
            }

            const circle = L.circle([z.latitude, z.longitude], {
                radius: z.radius_meters || 250,
                color: color,
                fillColor: fillColor,
                fillOpacity: 0.28,
                weight: 2.5,
                dashArray: '6, 6'
            }).addTo(this.map);

            circle.bindTooltip(`
                <div class="font-sans text-xs font-bold p-1 text-left max-w-[240px]">
                    <div class="flex items-center text-red-400 mb-1">
                        <span class="mr-1 text-base">${icon}</span> ${z.name}
                    </div>
                    <div class="text-[10px] text-gray-300 font-medium leading-snug mb-1">${z.reason}</div>
                    <div class="text-[9px] text-gray-400 font-mono flex justify-between border-t border-gray-700 pt-1">
                        <span class="text-red-300 font-bold">${z.risk_level}</span>
                        <span>Radius: ${z.radius_meters}m</span>
                    </div>
                </div>
            `, { permanent: false, direction: 'top' });

            this.dangerZoneLayers.push(circle);
        });
    }

    async loadNearbyPoliceStations() {
        try {
            const ref = this.currentLocation || this.parentLocation || { lat: 13.0820, lng: 80.2150 };
            const psRes = await fetch(`/api/police/stations?lat=${ref.lat}&lng=${ref.lng}&radius_m=10000`);
            const psData = await psRes.json();
            this.policeStationsCache = psData.police_stations || [];
            this.renderPoliceStations(this.policeStationsCache);
        } catch (e) {
            console.error("Failed to load nearby police stations:", e);
        }
    }

    locateParentDevice(silent = false) {
        if (!navigator.geolocation) return;
        navigator.geolocation.getCurrentPosition(
            async (pos) => {
                const lat = pos.coords.latitude;
                const lng = pos.coords.longitude;
                const acc = Math.round(pos.coords.accuracy || 15);
                this.updateParentLocation({ latitude: lat, longitude: lng, accuracy: acc, label: "Parent Live GPS" });

                let parentId = "parent_rajesh";
                try {
                    const u = JSON.parse(localStorage.getItem("safegrid_custom_user") || localStorage.getItem("safegrid_session") || "null");
                    if (u && u.role === "PARENT" && u.id) parentId = u.id;
                } catch (e) {}

                if (window.isSafeGridAuthenticated && window.isSafeGridAuthenticated()) {
                    try {
                        await fetch("/api/devices/parent-location", {
                            method: "POST",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ parent_id: parentId, latitude: lat, longitude: lng, accuracy: acc })
                        });
                    } catch (e) {}
                }

                if (!silent) {
                    window.showToast(`🛡️ Parent location updated on map (±${acc}m)`, "info");
                }
            },
            () => {},
            { enableHighAccuracy: true, timeout: 6000, maximumAge: 30000 }
        );
    }

    updateParentLocation(locData) {
        if (!this.map) this.init();
        if (!this.map || !locData || locData.latitude == null || locData.longitude == null) return;
        const { latitude, longitude, accuracy = 15, label = "Parent Guardian" } = locData;
        this.parentLocation = { lat: latitude, lng: longitude };

        if (this.parentMarker) this.map.removeLayer(this.parentMarker);
        if (this.parentAccuracyCircle) this.map.removeLayer(this.parentAccuracyCircle);

        this.parentAccuracyCircle = L.circle([latitude, longitude], {
            radius: Math.max(accuracy, 15),
            color: '#0284c7',
            fillColor: '#38bdf8',
            fillOpacity: 0.14,
            weight: 1.5,
            dashArray: '4, 4'
        }).addTo(this.map);

        const parentIcon = L.divIcon({
            className: 'parent-location-marker',
            html: `
                <div style="display:flex;flex-direction:column;align-items:center;">
                    <div style="background:#0284c7;border:2.5px solid #ffffff;border-radius:12px;padding:3px 7px;color:#ffffff;font-size:11px;font-weight:900;box-shadow:0 4px 12px rgba(2,132,199,0.6);white-space:nowrap;">
                        🛡️ PARENT
                    </div>
                    <div style="width:10px;height:10px;background:#38bdf8;border:2px solid #ffffff;border-radius:9999px;margin-top:2px;"></div>
                </div>
            `,
            iconSize: [78, 38],
            iconAnchor: [39, 34]
        });

        this.parentMarker = L.marker([latitude, longitude], { icon: parentIcon }).addTo(this.map);
        this.parentMarker.bindPopup(`
            <div class="font-sans text-xs p-1 max-w-[220px]">
                <div class="font-black text-sky-700 mb-1">🛡️ PARENT / GUARDIAN LOCATION</div>
                <div class="text-gray-700 font-semibold">${label}</div>
                <div class="text-[10px] text-gray-500 font-mono mt-1">${latitude.toFixed(5)}, ${longitude.toFixed(5)} (±${Math.round(accuracy)}m)</div>
            </div>
        `);
    }

    updateUserLocation(locationData) {
        if (!this.map) this.init();
        const { latitude, longitude, accuracy = 15, is_live = true, label = "", address = "", confidence = "HIGH", source = "GPS" } = locationData;
        this.currentLocation = { lat: latitude, lng: longitude };

        if (this.currentMarker) this.map.removeLayer(this.currentMarker);
        if (this.accuracyCircle) this.map.removeLayer(this.accuracyCircle);

        const circleColor = is_live ? '#10b981' : '#f59e0b';
        this.accuracyCircle = L.circle([latitude, longitude], {
            radius: Math.max(accuracy, 10),
            color: circleColor,
            fillColor: circleColor,
            fillOpacity: 0.12,
            weight: 1.5,
            dashArray: is_live ? null : '3, 3'
        }).addTo(this.map);

        const statusTag = is_live
            ? '<span class="px-1.5 py-0.5 bg-emerald-100 text-emerald-700 font-bold rounded text-[10px]">🧒 CHILD LIVE</span>'
            : '<span class="px-1.5 py-0.5 bg-amber-100 text-amber-700 font-bold rounded text-[10px]">⚠️ CHILD LAST KNOWN</span>';

        const customIcon = L.divIcon({
            className: 'child-location-marker',
            html: `
                <div style="display:flex;flex-direction:column;align-items:center;">
                    <div style="background:${is_live ? '#059669' : '#d97706'};border:2.5px solid #ffffff;border-radius:9999px;padding:3px 8px;color:#ffffff;font-size:11px;font-weight:900;box-shadow:0 4px 14px rgba(16,185,129,0.65);white-space:nowrap;">
                        🧒 CHILD
                    </div>
                    <div style="width:12px;height:12px;background:${is_live ? '#10b981' : '#f59e0b'};border:2px solid #ffffff;border-radius:9999px;margin-top:2px;"></div>
                </div>
            `,
            iconSize: [74, 40],
            iconAnchor: [37, 36]
        });

        this.currentMarker = L.marker([latitude, longitude], { icon: customIcon }).addTo(this.map);

        let regAddr = '';
        try {
            const raw = localStorage.getItem("safegrid_custom_user");
            if (raw) {
                const u = JSON.parse(raw);
                regAddr = u.home_address || u.registered_address || '';
            }
        } catch (e) {}

        const sanitizeLocationText = (str) => {
            if (!str || typeof str !== 'string') return '';
            const t = str.trim();
            if (t === '()' || t === '( )' || t === 'null' || t === 'undefined') return '';
            return t.replace(/\(\s*\)/g, '').trim();
        };

        const cleanAddr = sanitizeLocationText(address);
        const cleanLabel = sanitizeLocationText(label);
        const cleanReg = sanitizeLocationText(regAddr);
        const displayAddr = cleanAddr || cleanLabel || cleanReg || `GPS Coordinates: ${latitude.toFixed(5)}°N, ${longitude.toFixed(5)}°E`;

        this.currentMarker.bindPopup(`
            <div class="font-sans text-xs p-1 max-w-[220px]">
                <div class="flex items-center justify-between mb-1.5">${statusTag} <span class="text-gray-400 text-[10px] font-mono">±${Math.round(accuracy)}m</span></div>
                <div class="font-bold text-gray-800 text-xs mb-1">${displayAddr}</div>
                <div class="text-[11px] text-gray-600">Confidence: <b class="text-indigo-600">${confidence}</b></div>
                <div class="text-[10px] text-gray-500 font-mono mt-1">${latitude.toFixed(5)}, ${longitude.toFixed(5)}</div>
                <div class="mt-2 pt-1 border-t border-gray-200 text-center">
                    <a href="https://www.google.com/maps?q=${latitude},${longitude}" target="_blank" class="text-[11px] text-blue-600 font-bold hover:underline">
                        Open in Google Maps ↗
                    </a>
                </div>
            </div>
        `);

        this.map.panTo([latitude, longitude], { animate: true, duration: 1 });
    }

    renderCrowdSignal(lat, lng, deviceCount = 3) {
        if (this.crowdLayer) this.map.removeLayer(this.crowdLayer);

        this.crowdLayer = L.circle([lat, lng], {
            radius: 250,
            color: '#3b82f6',
            fillColor: '#3b82f6',
            fillOpacity: 0.25,
            weight: 2,
            dashArray: '2, 4'
        }).addTo(this.map);

        this.crowdLayer.bindTooltip(`
            <div class="font-sans text-xs p-1">
                <div class="text-blue-400 font-bold flex items-center"><span class="mr-1">📡</span> Anonymized Mesh Observation</div>
                <div class="text-gray-300 text-[11px]">${deviceCount} participating GuardNexa-safety beacons observed in this sector</div>
                <div class="text-[10px] text-gray-400 mt-1">Confidence: MEDIUM (Privacy Protected)</div>
            </div>
        `, { permanent: true, direction: 'center', className: 'bg-gray-900 border-blue-500 text-white rounded-lg shadow-xl' });
    }

    removeCrowdSignal() {
        if (this.crowdLayer) {
            this.map.removeLayer(this.crowdLayer);
            this.crowdLayer = null;
        }
    }

    async loadHistory() {
        if (window.isSafeGridAuthenticated && !window.isSafeGridAuthenticated()) return;
        try {
            const res = await fetch("/api/locations/history/user_siddhu?limit=25");
            if (!res.ok) return;
            const data = await res.json();
            this.renderHistoryBreadcrumbs(data.timeline || []);
        } catch (e) {
            console.error("Failed to load history breadcrumbs:", e);
        }
    }

    renderHistoryBreadcrumbs(timeline) {
        if (!this.map || !timeline || timeline.length === 0) return;

        if (this.routePolyline) this.map.removeLayer(this.routePolyline);
        this.breadcrumbMarkers.forEach(m => this.map.removeLayer(m));
        this.breadcrumbMarkers = [];

        const points = timeline.map(t => [t.latitude, t.longitude]);

        this.routePolyline = L.polyline(points, {
            color: '#6366f1',
            weight: 3,
            opacity: 0.7,
            dashArray: '5, 8'
        }).addTo(this.map);

        timeline.forEach((item, idx) => {
            const isLast = idx === timeline.length - 1;
            if (isLast) return;

            const marker = L.circleMarker([item.latitude, item.longitude], {
                radius: 5,
                color: '#4f46e5',
                fillColor: '#818cf8',
                fillOpacity: 0.9,
                weight: 2
            }).addTo(this.map);

            const timeStr = new Date(item.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

            marker.bindTooltip(`
                <div class="font-sans text-[11px]">
                    <div class="font-bold text-gray-800">📍 ${item.location_label || 'Waypoint'}</div>
                    <div class="text-gray-600">${timeStr} • Battery: ${item.battery_percentage || '--'}%</div>
                </div>
            `, { direction: 'top' });

            this.breadcrumbMarkers.push(marker);
        });
    }

    async toggleCrowdSignals() {
        if (!this.map) return;

        if (this.crowdSignalsLayerGroup && this.map.hasLayer(this.crowdSignalsLayerGroup)) {
            this.map.removeLayer(this.crowdSignalsLayerGroup);
            const btnLabel = document.getElementById("crowd-btn-label");
            if (btnLabel) btnLabel.innerText = "Nearby Signals (Hidden)";
            return;
        }

        try {
            const lat = this.currentLocation ? this.currentLocation.lat : 13.0850;
            const lng = this.currentLocation ? this.currentLocation.lng : 80.2100;
            const res = await fetch(`/api/police/crowd-signals?lat=${lat}&lng=${lng}&radius_m=600`);
            if (!res.ok) return;
            const data = await res.json();

            if (!this.crowdSignalsLayerGroup) {
                this.crowdSignalsLayerGroup = L.layerGroup();
            } else {
                this.crowdSignalsLayerGroup.clearLayers();
            }

            data.signals.forEach(sig => {
                const marker = L.circleMarker([sig.latitude, sig.longitude], {
                    radius: 7,
                    color: '#06b6d4',
                    fillColor: '#22d3ee',
                    fillOpacity: 0.8,
                    weight: 2
                });

                const pulseRing = L.circle([sig.latitude, sig.longitude], {
                    radius: 35,
                    color: '#0891b2',
                    fillColor: '#06b6d4',
                    fillOpacity: 0.12,
                    weight: 1.5,
                    dashArray: '3, 4'
                });

                marker.bindPopup(`
                    <div class="font-sans text-xs p-1">
                        <div class="font-black text-cyan-600 flex items-center">
                            <span class="mr-1">📡</span> Surrounding Phone Signal
                        </div>
                        <div class="text-gray-700 font-bold mt-1">${sig.signal_type || sig.details}</div>
                        <div class="text-gray-500 text-[11px]">Signal Strength: <b>${sig.rssi || '-65 dBm'}</b></div>
                        <div class="text-gray-500 text-[11px]">Device Count: <b>${sig.device_count || 1} People / Devices</b></div>
                        <div class="text-gray-500 text-[11px]">Distance: <b>${sig.distance_meters}m</b> from ward</div>
                        <div class="text-[10px] text-gray-400 mt-1">Anonymized device beacon broadcast</div>
                    </div>
                `);

                this.crowdSignalsLayerGroup.addLayer(pulseRing);
                this.crowdSignalsLayerGroup.addLayer(marker);
            });

            this.crowdSignalsLayerGroup.addTo(this.map);
            const btnLabel = document.getElementById("crowd-btn-label");
            if (btnLabel) btnLabel.innerText = `Nearby Signals (${data.detected_signals_count} Detected)`;
        } catch (e) {
            console.error("Failed to load crowd signals:", e);
        }
    }

    renderPoliceStation(station) {
        if (!this.map || !station) return;

        if (this.policeMarker) {
            this.map.removeLayer(this.policeMarker);
        }

        const policeIcon = L.divIcon({
            className: 'police-station-marker',
            html: `
                <div class="flex items-center justify-center w-8 h-8 rounded-full bg-blue-700 border-2 border-white shadow-xl text-white font-black text-sm">
                    🚔
                </div>
            `,
            iconSize: [32, 32],
            iconAnchor: [16, 16]
        });

        this.policeMarker = L.marker([station.latitude, station.longitude], { icon: policeIcon }).addTo(this.map);

        this.policeMarker.bindPopup(`
            <div class="font-sans text-xs p-1">
                <div class="font-black text-blue-700 flex items-center">
                    <span class="mr-1">🚔</span> Local Police Precinct
                </div>
                <div class="font-bold text-gray-900 mt-1">${station.name}</div>
                <div class="text-gray-700 text-[11px]">${station.address}</div>
                <div class="text-blue-600 font-bold mt-1">📞 Desk: ${station.phone_number}</div>
                <div class="text-gray-500 text-[11px]">Jurisdiction: ${station.jurisdiction}</div>
                <div class="text-emerald-600 font-bold mt-1 text-[11px]">Distance to Ward: ${station.distance_km} km</div>
            </div>
        `).openPopup();
    }

    recenter() {
        if (!this.map) return;
        if (this.currentLocation && this.parentLocation) {
            const bounds = L.latLngBounds(
                [this.currentLocation.lat, this.currentLocation.lng],
                [this.parentLocation.lat, this.parentLocation.lng]
            );
            this.map.fitBounds(bounds.pad(0.25), { maxZoom: 15, animate: true });
        } else if (this.currentLocation) {
            this.map.setView([this.currentLocation.lat, this.currentLocation.lng], 14, { animate: true });
        }
    }
}

window.sgMap = new SafeGridMapController();
