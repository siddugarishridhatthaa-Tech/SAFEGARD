# GuardNexa-safety — Smart Personal Safety & Emergency Tracking Platform

> **Tagline:** *"When your phone goes silent, your safety story continues."*  
> **Core Principle:** Honest uncertainty, graceful degradation, and clear data lineage.

---

## 🌟 Overview

GuardNexa-safety is a production-quality personal safety and emergency tracking platform designed to answer the questions parents and guardians face when a user's phone goes silent due to battery shutdown, physical damage, connection drop, or emergency situations.

Unlike superficial demos that claim to magically track dead phones, GuardNexa-safety differentiates between:
- 🟢 **LIVE DATA**
- 🟠 **LAST KNOWN DATA**
- 🟣 **ESTIMATED DATA**
- 🔵 **USER-REPORTED DATA**
- 🟡 **CROWD-CONFIRMED DATA**
- ⚪ **UNAVAILABLE DATA**

GuardNexa-safety synthesizes telemetry to answer the **4 Golden Questions**:
1. *What do we actually know?*
2. *When did we know it?*
3. *How reliable is that information?*
4. *What should the parent do next?*

---

## 🚀 Key Features

1. **User Mobile App Simulation**:
   - 3-second deliberate hold Panic Mode activation with radial animation.
   - Quick "I'm Safe" check-in with custom messages.
   - Real-time hardware sensor simulator (battery %, charging plug, network selector 5G/4G/WiFi/Offline, GPS precision).
   - **Offline Event Queue**: locally queues emergency events and heartbeats when offline, auto-synchronizing upon reconnection.

2. **Parent Guardian Dashboard**:
   - Real-time status cards (🟢 Safe, 🟡 Phone Unreachable, 🔴 Panic Mode).
   - Dedicated **Phone Connection Lost Drawer** with latest trustworthy data and confidence scoring.
   - **Emergency Mode HUD** with active SOS duration timer and 1-click calling.
   - **Interactive Leaflet Map**: Live pulsing markers, Last Known amber pins, GPS accuracy radii, Safe Zones (Home, College, Office), Danger Zones, Crowd radar rings, and historical path breadcrumbs.
   - Parent "Are you safe?" check-in request transmitter.

3. **9-Scenario Interactive Switchboard**:
   - 🏠 Scenario 1: Safe at Home
   - 🚗 Scenario 2: Leaving Home (Transit)
   - ⚠️ Scenario 3: Enters Danger Zone (Elevated Risk)
   - 🔋 Scenario 4: Battery drops to 5%
   - 💀 Scenario 5: Battery Shutdown / Phone Unreachable
   - 🔴 Scenario 6: Panic Mode Activated
   - 📡 Scenario 7: Crowd Confirmation Appears
   - ⚡ Scenario 8: Phone Reconnects & Syncs Offline Queue
   - 🟢 Scenario 9: User Sends "I'm Safe" Check-in

4. **Anti-Stalking & Privacy Engine**:
   - Zero covert tracking.
   - Guardian relationship consent verification.
   - Transparent, immutable audit trail of every guardian location view.
   - Anonymized, rotating SHA-256 crowd beacon hashing.

---

## 🛠️ Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run Automated PyTest Suite
```bash
python -m pytest tests/ -v
```

### 3. Launch the Server
```bash
python -m uvicorn backend.app.main:app --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your web browser.
