"""
SafeGrid - Production SQLite Database Manager with WAL Mode & Connection Pooling
"""
import sqlite3
import os
from typing import Optional

DB_PATH = "/tmp/safegrid.db" if os.getenv("VERCEL") else os.path.join(os.path.dirname(__file__), "safegrid.db")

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
            recorded_at TEXT,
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
            actor_name TEXT,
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

    # 20. Geographic Features Table (Bridges, Rivers, Areas)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS geographic_features (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            feature_type TEXT NOT NULL, -- 'BRIDGE', 'RIVER', 'AREA'
            district TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            description TEXT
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

    try:
        cursor.execute("ALTER TABLE safe_zones ADD COLUMN is_parent_custom INTEGER DEFAULT 0;")
        cursor.execute("ALTER TABLE safe_zones ADD COLUMN zone_type TEXT DEFAULT 'ALLOWED';")
    except Exception:
        pass

    try:
        cursor.execute("ALTER TABLE danger_zones ADD COLUMN is_parent_custom INTEGER DEFAULT 0;")
        cursor.execute("ALTER TABLE danger_zones ADD COLUMN zone_type TEXT DEFAULT 'DISALLOWED';")
    except Exception:
        pass

    try:
        cursor.execute("ALTER TABLE police_stations ADD COLUMN emergency_number TEXT DEFAULT '100';")
    except Exception:
        pass

    try:
        cursor.execute("ALTER TABLE audit_logs ADD COLUMN actor_name TEXT;")
    except Exception:
        pass

    for panic_col_def in [
        "last_escalated_at TEXT",
        "resolved_at TEXT",
        "resolved_reason TEXT",
        "cancellation_pin_used INTEGER DEFAULT 0",
        "battery_at_panic INTEGER",
        "battery_percentage INTEGER",
        "cancelled_at TEXT",
        "cancel_reason TEXT",
    ]:
        try:
            cursor.execute(f"ALTER TABLE panic_events ADD COLUMN {panic_col_def};")
        except Exception:
            pass

    for checkin_col_def in ["recorded_at TEXT", "created_at TEXT"]:
        try:
            cursor.execute(f"ALTER TABLE checkins ADD COLUMN {checkin_col_def};")
        except Exception:
            pass

    # Seed Comprehensive Tamil Nadu Police Stations (Major Districts with 100 Emergency)
    now_seed = "2026-09-01T00:00:00Z"
    stations = [
        # Chennai District
        ("ps_anna_nagar", "K-4 Anna Nagar Police Station", "Anna Nagar / Kilpauk Sub-Division", "100 / 044-26151100", 13.0845, 80.2185, "2nd Avenue, Anna Nagar East, Chennai 600102", now_seed),
        ("ps_guindy", "J-1 Saidapet & Guindy Police Station", "Guindy / South Zone", "100 / 044-22351200", 13.0185, 80.2220, "Anna Salai, Guindy, Chennai 600032", now_seed),
        ("ps_kilpauk", "G-3 Kilpauk Police Station", "Kilpauk / Central Zone", "100 / 044-26411100", 13.0785, 80.2415, "Poonamallee High Rd, Kilpauk, Chennai 600010", now_seed),
        ("ps_tnagar", "R-1 Mambalam & T. Nagar Police Station", "T. Nagar Sub-Division", "100 / 044-24341100", 13.0390, 80.2310, "Madley Rd, T. Nagar, Chennai 600017", now_seed),
        ("ps_central", "B-1 Chennai Central Fort Police Station", "Central Transit & Coastal Sector", "100 / 044-25361100", 13.0825, 80.2750, "EVR Periyar Salai, Park Town, Chennai 600003", now_seed),
        ("ps_pallikaranai", "S-10 Pallikaranai Police Station", "Pallikaranai / St. Thomas Mount", "100 / 044-22461100", 12.9350, 80.2110, "Velachery Main Rd, Pallikaranai, Chennai 600100", now_seed),
        ("ps_adyar", "J-4 Adyar Police Station", "Adyar Sub-Division, South Chennai", "100 / 044-24911100", 13.0065, 80.2570, "Lattice Bridge Rd, Adyar, Chennai 600020", now_seed),
        ("ps_marina", "D-6 Anna Square & Marina Police Station", "Marina Coastal Security Division", "100 / 044-28441100", 13.0640, 80.2830, "Kamarajar Salai, Marina Beach, Chennai 600005", now_seed),
        ("ps_tambaram", "T-1 Tambaram Police Station", "Tambaram Police Commissionerate", "100 / 044-22261100", 12.9250, 80.1200, "GST Road, West Tambaram, Chennai 600045", now_seed),
        ("ps_avadi", "T-6 Avadi Police Station", "Avadi Police Commissionerate", "100 / 044-26551100", 13.1150, 80.1000, "CTH Rd, Avadi, Chennai 600054", now_seed),
        # Coimbatore District
        ("ps_cbe_central", "B-1 Coimbatore Central Police Station", "Coimbatore City L&O Division", "100 / 0422-2300100", 11.0168, 76.9558, "State Bank Rd, Gopalapuram, Coimbatore 641018", now_seed),
        ("ps_cbe_rspuram", "B-2 RS Puram Police Station", "Coimbatore West Division", "100 / 0422-2541100", 11.0080, 76.9480, "Diwan Bahadur Rd, RS Puram, Coimbatore 641002", now_seed),
        ("ps_cbe_singanallur", "E-1 Singanallur Police Station", "Coimbatore East Division", "100 / 0422-2572100", 11.0020, 77.0250, "Trichy Rd, Singanallur, Coimbatore 641005", now_seed),
        # Madurai District
        ("ps_mdu_town", "B-1 Madurai Town Police Station", "Madurai City North Division", "100 / 0452-2341100", 9.9195, 78.1190, "North Veli St, Simmakkal, Madurai 625001", now_seed),
        ("ps_mdu_tallakulam", "C-1 Tallakulam Police Station", "Madurai Central Division", "100 / 0452-2531100", 9.9320, 78.1340, "Alagar Kovil Rd, Tallakulam, Madurai 625002", now_seed),
        ("ps_mdu_annanagar", "D-1 Anna Nagar Madurai Police Station", "Madurai East Division", "100 / 0452-2521100", 9.9210, 78.1500, "80 Feet Rd, Anna Nagar, Madurai 625020", now_seed),
        # Tiruchirappalli (Trichy) District
        ("ps_try_cantonment", "Cantonment Police Station", "Trichy City Central Division", "100 / 0431-2414100", 10.7985, 78.6850, "Collector Office Rd, Cantonment, Trichy 620001", now_seed),
        ("ps_try_srirangam", "Srirangam Police Station", "Srirangam Island Security Sector", "100 / 0431-2434100", 10.8620, 78.6900, "North Chithrai St, Srirangam, Trichy 620006", now_seed),
        # Salem District
        ("ps_slm_town", "Salem Town Police Station", "Salem City Central Division", "100 / 0427-2211100", 11.6643, 78.1460, "First Agraharam, Salem 636001", now_seed),
        ("ps_slm_hasthampatti", "Hasthampatti Police Station", "Salem North Sub-Division", "100 / 0427-2411100", 11.6780, 78.1620, "Yercaud Main Rd, Hasthampatti, Salem 636007", now_seed),
        # Tirunelveli District
        ("ps_tnv_palayamkottai", "Palayamkottai Police Station", "Tirunelveli South Division", "100 / 0462-2571100", 8.7180, 77.7400, "High Ground Rd, Palayamkottai, Tirunelveli 627002", now_seed),
        ("ps_tnv_junction", "Tirunelveli Junction Police Station", "Tirunelveli Transit Division", "100 / 0462-2331100", 8.7300, 77.7050, "Railway Feeder Rd, Junction, Tirunelveli 627001", now_seed),
        # Vellore District
        ("ps_vlr_north", "Vellore North Police Station", "Vellore Fort Sub-Division", "100 / 0416-2221100", 12.9240, 79.1350, "Officer's Line, Vellore 632001", now_seed),
        ("ps_vlr_katpadi", "Katpadi Police Station", "Vellore North Transit Division", "100 / 0416-2241100", 12.9780, 79.1410, "Chittoor Main Rd, Katpadi, Vellore 632007", now_seed),
        # Thanjavur District
        ("ps_tj_west", "Thanjavur West Police Station", "Thanjavur Central Sub-Division", "100 / 04362-230100", 10.7870, 79.1378, "Medical College Rd, Thanjavur 613004", now_seed),
        # Erode District
        ("ps_erd_town", "Erode Town Police Station", "Erode Urban Division", "100 / 0424-2221100", 11.3410, 77.7172, "Brough Rd, Erode 638001", now_seed),
        # Kanyakumari / Nagercoil District
        ("ps_kny_nagercoil", "Nagercoil Town Police Station", "Kanyakumari District Division", "100 / 04652-230100", 8.1833, 77.4119, "Cape Rd, Nagercoil 629001", now_seed),
        ("ps_kny_beach", "Kanyakumari Coastal Police Station", "Southern Coastal Border Security", "100 / 04652-246100", 8.0883, 77.5530, "Beach Rd, Kanyakumari 629702", now_seed)
    ]

    for ps in stations:
        cursor.execute("""
            INSERT OR REPLACE INTO police_stations (id, name, jurisdiction, phone_number, latitude, longitude, address, created_at, emergency_number)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, '100')
        """, ps)

    # Seed Geographic Features (Famous Bridges, Rivers, and Major Landmarks across Tamil Nadu)
    geo_features = [
        # Bridges
        ("geo_br_napier", "Napier Bridge (Iron Bridge)", "BRIDGE", "Chennai", 13.0690, 80.2820, "Historic checkerboard bridge across the Cooum River near Marina Beach"),
        ("geo_br_kathipara", "Kathipara Flyover (Grade Separator)", "BRIDGE", "Chennai", 13.0075, 80.2030, "Largest cloverleaf clover interchange in South Asia connecting GST and Anna Salai"),
        ("geo_br_thiru_vi_ka", "Thiru Vi Ka Bridge (Adyar Bridge)", "BRIDGE", "Chennai", 13.0085, 80.2580, "Key transit bridge crossing Adyar River connecting South Chennai to Santhome"),
        ("geo_br_gemini", "Gemini Flyover (Anna Flyover)", "BRIDGE", "Chennai", 13.0515, 80.2510, "First multi-tier cloverleaf flyover on Anna Salai built in 1973"),
        ("geo_br_pamban", "Pamban Sea Bridge (Annai Indira Gandhi Bridge)", "BRIDGE", "Ramanathapuram", 9.2780, 79.1980, "Iconic 2.3 km ocean bridge connecting Indian mainland to Rameswaram Island"),
        ("geo_br_coleroon", "Coleroon River Bridge", "BRIDGE", "Tiruchirappalli", 10.8750, 78.7100, "Major arterial river bridge spanning the Kollidam river near Srirangam"),
        ("geo_br_albert_victor", "Albert Victor Bridge (Goripalayam Bridge)", "BRIDGE", "Madurai", 9.9240, 78.1250, "Historic bridge across Vaigai River connecting Madurai city to Goripalayam"),
        ("geo_br_cauvery_erd", "Cauvery River Bridge (Bhavani)", "BRIDGE", "Erode", 11.4420, 77.6830, "Arterial bridge across Cauvery River connecting Erode and Namakkal districts"),
        # Rivers
        ("geo_riv_cooum", "Cooum River (Koovam)", "RIVER", "Chennai", 13.0720, 80.2700, "Major urban river traversing Chennai into the Bay of Bengal at Marina"),
        ("geo_riv_adyar", "Adyar River", "RIVER", "Chennai", 13.0100, 80.2500, "River flowing through South Chennai with Adyar Estuary and mangrove reserve"),
        ("geo_riv_cauvery", "Cauvery River (Kaveri)", "RIVER", "Tiruchirappalli", 10.8500, 78.7000, "The sacred lifeline river of Tamil Nadu flowing past Srirangam and Thanjavur delta"),
        ("geo_riv_vaigai", "Vaigai River", "RIVER", "Madurai", 9.9260, 78.1280, "Historical river flowing through the heart of Madurai temple city"),
        ("geo_riv_tamirabarani", "Tamirabarani River", "RIVER", "Tirunelveli", 8.7250, 77.7250, "Perennial sacred river originating in Western Ghats flowing through Tirunelveli"),
        ("geo_riv_bhavani", "Bhavani River", "RIVER", "Erode", 11.4450, 77.6850, "Major tributary of Cauvery River joining at Kooduthurai, Bhavani"),
        ("geo_riv_palar", "Palar River", "RIVER", "Vellore", 12.9350, 79.1450, "Northern river basin flowing through Vellore and Kanchipuram")
    ]
    for gf in geo_features:
        cursor.execute("""
            INSERT OR REPLACE INTO geographic_features (id, name, feature_type, district, latitude, longitude, description)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, gf)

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
