"""
SafeGrid - Realistic Seed Data Generator with Forest & Abandoned Danger Zones
"""
from datetime import datetime, timezone, timedelta
from .database import get_db_connection, init_db

def seed_database():
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if already seeded
    cursor.execute("SELECT COUNT(*) FROM users;")
    if cursor.fetchone()[0] > 0:
        # Check if new forest danger zones are present
        cursor.execute("SELECT COUNT(*) FROM danger_zones WHERE id = 'dz_guindy_forest';")
        if cursor.fetchone()[0] == 0:
            insert_forest_and_abandoned_zones(cursor)
            conn.commit()
        conn.close()
        return

    now = datetime.now(timezone.utc)

    # 1. Insert Users (Parent and Child use distinct registered mobile numbers)
    users = [
        ("user_siddhu", "siddhu@safegrid.internal", "hashed_pwd", "Siddhu", "+91 90000 11111", "USER", now.isoformat(), None),
        ("parent_rajesh", "rajesh@safegrid.internal", "hashed_pwd", "Rajesh (Dad)", "+91 7010569306", "PARENT", now.isoformat(), "+91 7010569306"),
        ("parent_priya", "priya@safegrid.internal", "hashed_pwd", "Priya (Mom)", "+91 98765 54321", "GUARDIAN", now.isoformat(), "+91 98765 54321"),
        ("admin_sarah", "admin@safegrid.internal", "hashed_pwd", "Admin Sarah", "+91 98765 99999", "ADMIN", now.isoformat(), None)
    ]
    cursor.executemany(
        "INSERT INTO users (id, email, password_hash, full_name, phone_number, role, created_at, parent_whatsapp) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        users
    )

    # 2. Profiles
    profiles = [
        ("user_siddhu", "https://api.dicebear.com/7.x/bottts/svg?seed=siddhu", "Asthma inhaler in backpack", "O+", "Peanuts", now.isoformat()),
        ("parent_rajesh", "https://api.dicebear.com/7.x/avataaars/svg?seed=rajesh", "Primary emergency guardian", "A+", None, now.isoformat())
    ]
    cursor.executemany("INSERT INTO profiles VALUES (?, ?, ?, ?, ?, ?)", profiles)

    # 3. Devices
    devices = [
        ("device_pixel7", "user_siddhu", "Siddhu's Pixel 7", "Android 14", "fcm_token_sample", 1, now.isoformat(), now.isoformat())
    ]
    cursor.executemany("INSERT INTO devices VALUES (?, ?, ?, ?, ?, ?, ?, ?)", devices)

    # 4. Parent-Child Relationships
    relationships = [
        ("rel_1", "parent_rajesh", "user_siddhu", "APPROVED", now.isoformat(), now.isoformat()),
        ("rel_2", "parent_priya", "user_siddhu", "APPROVED", now.isoformat(), now.isoformat())
    ]
    cursor.executemany("INSERT INTO parent_child_relationships VALUES (?, ?, ?, ?, ?, ?)", relationships)

    # 5. Safe Zones
    safe_zones = [
        ("sz_home", "user_siddhu", "Home (Anna Nagar)", "HOME", 13.0850, 80.2100, 200.0, 1, now.isoformat()),
        ("sz_college", "user_siddhu", "College Campus", "COLLEGE", 13.0100, 80.2350, 350.0, 1, now.isoformat()),
        ("sz_office", "user_siddhu", "Tech Lab", "OFFICE", 13.0418, 80.2341, 250.0, 1, now.isoformat())
    ]
    cursor.executemany(
        "INSERT INTO safe_zones (id, user_id, name, type, latitude, longitude, radius_meters, enabled, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        safe_zones
    )

    # 6. Danger Zones (Including Forest & Abandoned Areas)
    insert_forest_and_abandoned_zones(cursor)

    # 7. Location History
    loc_history = [
        ("loc_1", "user_siddhu", "device_pixel7", 13.0850, 80.2100, 8.0, 12.0, 0.0, "GPS", "HIGH", 0, "Home (Anna Nagar)", (now - timedelta(minutes=40)).isoformat(), now.isoformat()),
        ("loc_2", "user_siddhu", "device_pixel7", 13.0842, 80.2120, 10.0, 12.0, 12.5, "GPS", "HIGH", 0, "2nd Avenue", (now - timedelta(minutes=26)).isoformat(), now.isoformat()),
        ("loc_3", "user_siddhu", "device_pixel7", 13.0835, 80.2138, 12.0, 12.0, 15.0, "GPS", "HIGH", 0, "Roundtana Junction", (now - timedelta(minutes=18)).isoformat(), now.isoformat()),
        ("loc_4", "user_siddhu", "device_pixel7", 13.0825, 80.2145, 15.0, 12.0, 8.0, "GPS", "HIGH", 0, "Anna Nagar Main Road", (now - timedelta(minutes=10)).isoformat(), now.isoformat()),
        ("loc_5", "user_siddhu", "device_pixel7", 13.0820, 80.2150, 18.0, 12.0, 0.0, "GPS", "HIGH", 1, "Last GPS Fix (Anna Nagar)", (now - timedelta(minutes=2)).isoformat(), now.isoformat())
    ]
    cursor.executemany("INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", loc_history)

    # 8. Heartbeats
    heartbeats = [
        ("hb_1", "device_pixel7", "user_siddhu", 28, 0, "4G", "ACTIVE", "ENABLED", "FOREGROUND", "STATIONARY", 13.0850, 80.2100, 8.0, (now - timedelta(minutes=40)).isoformat()),
        ("hb_2", "device_pixel7", "user_siddhu", 19, 0, "4G", "ACTIVE", "ENABLED", "FOREGROUND", "VEHICLE", 13.0842, 80.2120, 10.0, (now - timedelta(minutes=26)).isoformat()),
        ("hb_3", "device_pixel7", "user_siddhu", 11, 0, "4G", "ACTIVE", "ENABLED", "FOREGROUND", "WALKING", 13.0835, 80.2138, 12.0, (now - timedelta(minutes=18)).isoformat()),
        ("hb_4", "device_pixel7", "user_siddhu", 6, 0, "4G", "DEGRADED", "ENABLED", "FOREGROUND", "WALKING", 13.0825, 80.2145, 15.0, (now - timedelta(minutes=10)).isoformat()),
        ("hb_5", "device_pixel7", "user_siddhu", 4, 0, "4G", "ACTIVE", "ENABLED", "FOREGROUND", "STATIONARY", 13.0820, 80.2150, 18.0, (now - timedelta(minutes=2)).isoformat())
    ]
    cursor.executemany("INSERT INTO device_heartbeats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", heartbeats)

    # 9. Emergency Contacts
    contacts = [
        ("ec_1", "user_siddhu", "Rajesh Kumar (Dad)", "Father", "+91 7010569306", "+91 7010569306", 1, 1, now.isoformat()),
        ("ec_2", "user_siddhu", "Priya Kumar (Mom)", "Mother", "+91 98765 54321", "+91 7010569306", 0, 1, now.isoformat()),
        ("ec_3", "user_siddhu", "Karthik (Brother)", "Sibling", "+91 98765 67890", "+91 7010569306", 0, 1, now.isoformat())
    ]
    cursor.executemany("INSERT INTO emergency_contacts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", contacts)

    # 10. Crowd Observations
    crowd = [
        ("co_1", 13.0822, 80.2152, "anon_beacon_7a8f", 3, "MEDIUM", "Anonymized SafeGrid community beacons observed near Anna Nagar", (now - timedelta(minutes=1)).isoformat())
    ]
    cursor.executemany("INSERT INTO crowd_observations VALUES (?, ?, ?, ?, ?, ?, ?, ?)", crowd)

    # 11. Privacy Settings
    privacy = [
        ("user_siddhu", 1, 1, 1, 90, 1, now.isoformat()),
        ("parent_rajesh", 1, 1, 1, 90, 1, now.isoformat())
    ]
    cursor.executemany("INSERT INTO privacy_settings VALUES (?, ?, ?, ?, ?, ?, ?)", privacy)

    # 12. Check-in
    checkins = [
        ("chk_1", "user_siddhu", "SAFE", "Arrived safely in Anna Nagar area", 13.0835, 80.2138, 11, (now - timedelta(minutes=18)).isoformat())
    ]
    cursor.executemany(
        "INSERT INTO checkins (id, user_id, status, message, latitude, longitude, battery_percentage, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        checkins
    )

    # 13. Alerts
    alerts = [
        ("alt_1", "user_siddhu", "parent_rajesh", "BATTERY_LOW", "WARNING", "Battery dropped below 10%", "Siddhu's phone battery reached 6% at 8:37 PM.", 0, (now - timedelta(minutes=10)).isoformat()),
        ("alt_2", "user_siddhu", "parent_rajesh", "BATTERY_CRITICAL", "WARNING", "Battery critical (4%)", "Siddhu's phone battery reached 4% at 8:40 PM.", 0, (now - timedelta(minutes=2)).isoformat())
    ]
    cursor.executemany("INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", alerts)

    conn.commit()
    conn.close()

def insert_forest_and_abandoned_zones(cursor):
    now_iso = datetime.now(timezone.utc).isoformat()
    zones = [
        # 1. Forest Danger Zones
        ("dz_guindy_forest", "🌲 Guindy Reserve Forest & Scrub Corridor", "HIGH_RISK", "Dense unlit reserve forest canopy — Zero street lighting, severe cellular signal attenuation & restricted wildlife boundary", "Google Maps Satellite & State Forest Division", 13.0065, 80.2205, 500.0, 1, "admin_sarah", now_iso),
        ("dz_nanmangalam_forest", "🌲 Nanmangalam Forest & Quarry Reserve", "HIGH_RISK", "Uninhabited dense scrub forest & deep abandoned stone quarry waterpits — Extreme night trespassing hazard & cellular blindspot", "Forest Wildlife Conservation Map", 12.9250, 80.1780, 650.0, 1, "admin_sarah", now_iso),
        ("dz_pallikaranai_marsh", "🌲 Pallikaranai Marsh Thicket Buffer", "ELEVATED_RISK", "Unlit dense wetland buffer & deep marsh — Risk of sinking ground, no motorable paths & zero public surveillance", "Wetland Authority Safety Advisory", 12.9360, 80.2180, 450.0, 1, "admin_sarah", now_iso),

        # 2. Abandoned & Derelict Danger Zones
        ("dz_manali_abandoned", "🏚️ Abandoned Manali Industrial Warehouses", "HIGH_RISK", "Derelict chemical storage yard & decaying warehouses — Severe structural collapse risk, unmonitored territory & zero CCTV", "Industrial Safety Audit Notice", 13.1650, 80.2550, 400.0, 1, "admin_sarah", now_iso),
        ("dz_abandoned_kilns", "🏚️ Abandoned Brickworks & Excavated Kilns", "ELEVATED_RISK", "Disused brick kilns & deep excavated pits — Isolated unmonitored property with hazardous uneven terrain", "Municipal Hazard Notice", 13.0890, 80.1650, 350.0, 1, "admin_sarah", now_iso),
        ("dz_railway_abandoned", "🏚️ Abandoned Railway Marshalling Siding", "ELEVATED_RISK", "Disused freight railway siding & derelict goods sheds — Sharp metallic scrap hazards & poor illumination after dusk", "Railway Security Assessment", 13.0760, 80.2480, 300.0, 1, "admin_sarah", now_iso),

        # 3. Existing Local Urban Risk Zones
        ("dz_industrial", "⚠️ Industrial Transit Construction Hub", "ELEVATED_RISK", "Restricted industrial transit corridor under construction", "Verified local safety registry", 13.0720, 80.2010, 250.0, 1, "admin_sarah", now_iso),
        ("dz_waterlogged", "⚠️ Canal Service Road Hazard Zone", "CAUTION", "Severe monsoon waterlogging hazard & poor illumination", "Municipal Safety Notice", 13.0600, 80.2200, 200.0, 1, "admin_sarah", now_iso)
    ]

    for z in zones:
        cursor.execute("""
            INSERT OR REPLACE INTO danger_zones (id, name, risk_level, reason, source, latitude, longitude, radius_meters, enabled, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, z)

if __name__ == "__main__":
    seed_database()
