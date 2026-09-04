"""
SafeGrid - Production SQLite Database Manager with WAL Mode & Connection Pooling
"""
import sqlite3
import os
from typing import Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "safegrid.db")

def get_db_connection(timeout: float = 30.0) -> sqlite3.Connection:
    """Get SQLite database connection with row factory, WAL mode, and 30s busy timeout."""
    conn = sqlite3.connect(DB_PATH, timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db():
    """Create all relational tables, constraints, and indexes."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Users Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            phone_number TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('USER', 'PARENT', 'GUARDIAN', 'ADMIN')),
            created_at TEXT NOT NULL
        );
    """)

    # 2. Profiles Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            user_id TEXT PRIMARY KEY,
            avatar_url TEXT,
            emergency_notes TEXT,
            blood_type TEXT,
            allergies TEXT,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 3. Devices Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS devices (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            device_name TEXT NOT NULL,
            platform TEXT NOT NULL,
            fcm_token TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            last_heartbeat_at TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 4. Device Heartbeats Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS device_heartbeats (
            id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            battery_percentage INTEGER NOT NULL,
            is_charging INTEGER NOT NULL DEFAULT 0,
            network_type TEXT NOT NULL,
            gps_status TEXT NOT NULL,
            bluetooth_status TEXT NOT NULL,
            app_status TEXT NOT NULL,
            motion_activity TEXT NOT NULL,
            latitude REAL,
            longitude REAL,
            gps_accuracy REAL,
            recorded_at TEXT NOT NULL,
            FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 5. Locations Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS locations (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            device_id TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            accuracy REAL NOT NULL,
            altitude REAL,
            speed REAL,
            source TEXT NOT NULL,
            confidence TEXT NOT NULL,
            is_live INTEGER NOT NULL DEFAULT 1,
            location_label TEXT,
            recorded_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
        );
    """)

    # 6. Safe Zones Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS safe_zones (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            radius_meters REAL NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 7. Danger Zones Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS danger_zones (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            risk_level TEXT NOT NULL,
            reason TEXT NOT NULL,
            source TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            radius_meters REAL NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
    """)

    # 8. Panic Events Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS panic_events (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            device_id TEXT NOT NULL,
            stage TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('ACTIVE', 'RESOLVED', 'CANCELLED')),
            activated_at TEXT NOT NULL,
            last_escalated_at TEXT NOT NULL,
            resolved_at TEXT,
            resolved_reason TEXT,
            cancellation_pin_used INTEGER DEFAULT 0,
            latitude REAL,
            longitude REAL,
            battery_at_panic INTEGER,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
        );
    """)

    # 9. Check-ins Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS checkins (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            status TEXT NOT NULL,
            message TEXT,
            latitude REAL,
            longitude REAL,
            battery_percentage INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 10. Parent-Child Relationships Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS parent_child_relationships (
            id TEXT PRIMARY KEY,
            parent_id TEXT NOT NULL,
            child_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('PENDING', 'APPROVED', 'REJECTED', 'REVOKED')),
            consent_given_at TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (parent_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (child_id) REFERENCES users(id) ON DELETE CASCADE,
            UNIQUE(parent_id, child_id)
        );
    """)

    # 11. Emergency Contacts Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS emergency_contacts (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            contact_name TEXT NOT NULL,
            relationship TEXT NOT NULL,
            phone_number TEXT NOT NULL,
            parent_whatsapp TEXT,
            is_primary INTEGER NOT NULL DEFAULT 0,
            notify_on_panic INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 12. Crowd Observations Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS crowd_observations (
            id TEXT PRIMARY KEY,
            area_latitude REAL NOT NULL,
            area_longitude REAL NOT NULL,
            anonymized_beacon_hash TEXT NOT NULL,
            estimated_devices_count INTEGER NOT NULL DEFAULT 1,
            confidence TEXT NOT NULL,
            message TEXT,
            observed_at TEXT NOT NULL
        );
    """)

    # 13. Audit Logs Table (Anti-Stalking)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id TEXT PRIMARY KEY,
            actor_id TEXT NOT NULL,
            target_user_id TEXT NOT NULL,
            action TEXT NOT NULL,
            details TEXT,
            ip_address TEXT,
            timestamp TEXT NOT NULL
        );
    """)

    # 14. Privacy Settings Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS privacy_settings (
            user_id TEXT PRIMARY KEY,
            location_sharing_enabled INTEGER NOT NULL DEFAULT 1,
            ble_sharing_enabled INTEGER NOT NULL DEFAULT 1,
            crowd_participation INTEGER NOT NULL DEFAULT 1,
            retention_days INTEGER NOT NULL DEFAULT 90,
            allow_parent_checkin_request INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 15. Alerts Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            parent_id TEXT,
            alert_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 16. Pending Registrations / OTPs Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pending_registrations (
            phone_number TEXT PRIMARY KEY,
            otp_code TEXT NOT NULL,
            registration_json TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
    """)

    # 17. User Settings Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id TEXT PRIMARY KEY,
            low_battery_threshold INTEGER NOT NULL DEFAULT 10,
            emergency_pin TEXT NOT NULL DEFAULT '1234',
            tracking_mode TEXT NOT NULL DEFAULT 'BALANCED',
            pairing_code TEXT,
            updated_at TEXT NOT NULL
        );
    """)

    # 18. Police Stations Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS police_stations (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            jurisdiction TEXT NOT NULL,
            phone_number TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            address TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
    """)

    # 19. Police Escalations Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS police_escalations (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            station_id TEXT NOT NULL,
            time_lost_minutes REAL NOT NULL,
            last_latitude REAL NOT NULL,
            last_longitude REAL NOT NULL,
            last_address TEXT NOT NULL,
            parent_whatsapp TEXT NOT NULL,
            incident_brief TEXT NOT NULL,
            dispatched_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (station_id) REFERENCES police_stations(id) ON DELETE CASCADE
        );
    """)

    # Safe Column Migrations
    try:
        cursor.execute("ALTER TABLE emergency_contacts ADD COLUMN parent_whatsapp TEXT;")
    except Exception:
        pass

    try:
        cursor.execute("ALTER TABLE users ADD COLUMN parent_whatsapp TEXT;")
    except Exception:
        pass

    # Seed Police Stations
    now_seed = "2026-09-01T00:00:00Z"
    stations = [
        ("ps_anna_nagar", "K-4 Anna Nagar Police Station", "Anna Nagar / Kilpauk Sub-Division", "044-26151100", 13.0845, 80.2185, "2nd Avenue, Anna Nagar East, Chennai 600102", now_seed),
        ("ps_guindy", "J-1 Saidapet & Guindy Police Station", "Guindy / South Zone", "044-22351200", 13.0185, 80.2220, "Anna Salai, Guindy, Chennai 600032", now_seed),
        ("ps_kilpauk", "G-3 Kilpauk Police Station", "Kilpauk / Central Zone", "044-26411100", 13.0785, 80.2415, "Poonamallee High Rd, Kilpauk, Chennai 600010", now_seed),
        ("ps_tnagar", "R-1 Mambalam & T. Nagar Police Station", "T. Nagar Sub-Division", "044-24341100", 13.0390, 80.2310, "Madley Rd, T. Nagar, Chennai 600017", now_seed),
        ("ps_central", "B-1 Chennai Central Fort Police Station", "Central Transit & Coastal Sector", "044-25361100", 13.0825, 80.2750, "EVR Periyar Salai, Park Town, Chennai 600003", now_seed),
        ("ps_pallikaranai", "S-10 Pallikaranai Police Station", "Pallikaranai / St. Thomas Mount", "044-22461100", 12.9350, 80.2110, "Velachery Main Rd, Pallikaranai, Chennai 600100", now_seed)
    ]

    for ps in stations:
        cursor.execute("""
            INSERT OR REPLACE INTO police_stations (id, name, jurisdiction, phone_number, latitude, longitude, address, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, ps)

    # Seed Crowd Observations (Surrounding device signals)
    crowd_seed = [
        ("cr_1", 13.0858, 80.2115, "beacon_ble_88a1", 4, "HIGH", "BLE 5.2 / RSSI -64 dBm / 4 Devices Nearby", now_seed),
        ("cr_2", 13.0842, 80.2088, "wifi_probe_c29f", 3, "MEDIUM", "Wi-Fi Probe Request / RSSI -72 dBm / 3 Devices Nearby", now_seed),
        ("cr_3", 13.0865, 80.2130, "cell_tower_sec4", 8, "HIGH", "LTE Cell Sector Ping / RSSI -58 dBm / 8 Devices Nearby", now_seed)
    ]
    for cs in crowd_seed:
        cursor.execute("""
            INSERT OR REPLACE INTO crowd_observations (id, area_latitude, area_longitude, anonymized_beacon_hash, estimated_devices_count, confidence, message, observed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, cs)

    # Indexes for Performance
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_hb_user_time ON device_heartbeats(user_id, recorded_at DESC);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_loc_user_time ON locations(user_id, recorded_at DESC);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_alerts_user_time ON alerts(user_id, created_at DESC);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_target_time ON audit_logs(target_user_id, timestamp DESC);")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("SafeGrid Database initialized successfully with WAL Mode.")
