"""
Updater script to rebrand SAFEGRID to GuardNexa-safety across the entire project.
"""

import os
import re

ROOT = r"C:\Users\siddu\.gemini\antigravity\scratch\safegrid"

def replace_in_file(rel_path, replacements):
    full_path = os.path.join(ROOT, rel_path)
    if not os.path.exists(full_path):
        print(f"Skipping {rel_path} (not found)")
        return
    with open(full_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    original = content
    for old, new in replacements:
        content = content.replace(old, new)
        
    if content != original:
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Updated: {rel_path}")
    else:
        print(f"No changes in: {rel_path}")

# 1. index.html
replace_in_file("frontend/static/index.html", [
    ("SafeGrid — Smart Personal Safety & Emergency Tracking", "GuardNexa-safety — Smart Personal Safety & Emergency Tracking"),
    ("SafeGrid \u2014 Smart Personal Safety & Emergency Tracking", "GuardNexa-safety \u2014 Smart Personal Safety & Emergency Tracking"),
    ('<meta name="apple-mobile-web-app-title" content="SafeGrid">', '<meta name="apple-mobile-web-app-title" content="GuardNexa-safety">'),
    ('<span class="text-base sm:text-lg font-black tracking-tight text-white">SAFEGRID</span>', '<span class="text-base sm:text-lg font-black tracking-tight text-white">GuardNexa-safety</span>'),
    ("window.installSafeGridPWA", "window.installGuardNexaPWA"),
    ("communicating with SafeGrid", "communicating with GuardNexa-safety"),
    ("unlock SafeGrid", "unlock GuardNexa-safety"),
    ("SAFEGRID SETUP & SIGN IN", "GUARDNEXA-SAFETY SETUP & SIGN IN"),
    ("using SafeGrid today", "using GuardNexa-safety today"),
    ("SafeGrid will dispatch", "GuardNexa-safety will dispatch"),
    ("Allows SafeGrid to function", "Allows GuardNexa-safety to function"),
    ("activate your SafeGrid shield", "activate your GuardNexa-safety shield"),
    ("Launch SafeGrid", "Launch GuardNexa-safety"),
    ("SafeGrid Emergency Tracking Platform", "GuardNexa-safety Emergency Tracking Platform"),
    ("[SafeGrid PWA]", "[GuardNexa-safety PWA]"),
    ("How to install SafeGrid on your phone", "How to install GuardNexa-safety on your phone"),
    ("SafeGrid on your phone", "GuardNexa-safety on your phone"),
])

# 2. app.js
replace_in_file("frontend/static/js/app.js", [
    ("SafeGrid - Main SPA Router", "GuardNexa-safety - Main SPA Router"),
    ("[SafeGrid Emergency]", "[GuardNexa-safety Emergency]"),
    ("installSafeGridPWA", "installGuardNexaPWA"),
])

# 3. mobile_client.js
replace_in_file("frontend/static/js/mobile_client.js", [
    ("SafeGrid - User Mobile Client", "GuardNexa-safety - User Mobile Client"),
    ("[SafeGrid Mobile]", "[GuardNexa-safety Mobile]"),
    ("[SafeGrid Battery API]", "[GuardNexa-safety Battery API]"),
    ("[SafeGrid]", "[GuardNexa-safety]"),
    ("[SafeGrid Watchdog]", "[GuardNexa-safety Watchdog]"),
    ("[SafeGrid Crash Sensor]", "[GuardNexa-safety Crash Sensor]"),
    ("[SafeGrid Broken Phone]", "[GuardNexa-safety Broken Phone]"),
    ("[SafeGrid SOS]", "[GuardNexa-safety SOS]"),
])

# 4. parent_dashboard.js
replace_in_file("frontend/static/js/parent_dashboard.js", [
    ("SafeGrid - Parent / Guardian Monitoring", "GuardNexa-safety - Parent / Guardian Monitoring"),
    ("[SafeGrid Stealth SOS]", "[GuardNexa-safety Stealth SOS]"),
    ("[SafeGrid Audio]", "[GuardNexa-safety Audio]"),
    ("SAFEGRID EMERGENCY SOS!", "GUARDNEXA-SAFETY EMERGENCY SOS!"),
    ("SafeGrid_Police_Escalation_Packet_", "GuardNexa_Police_Escalation_Packet_"),
    ("SafeGrid_Incident_Brief_", "GuardNexa_Incident_Brief_"),
])

# 5. auth_modal.js
replace_in_file("frontend/static/js/auth_modal.js", [
    ("SafeGrid - Dual-Role", "GuardNexa-safety - Dual-Role"),
    ("Verify & Access SafeGrid", "Verify & Access GuardNexa-safety"),
    ("Welcome to SafeGrid", "Welcome to GuardNexa-safety"),
    ("SafeGrid SMS Gateway", "GuardNexa-safety SMS Gateway"),
])

# 6. onboarding_wizard.js
replace_in_file("frontend/static/js/onboarding_wizard.js", [
    ("SafeGrid - Full-Function User Onboarding", "GuardNexa-safety - Full-Function User Onboarding"),
    ("enter SafeGrid.", "enter GuardNexa-safety."),
    ('"SafeGrid User"', '"GuardNexa-safety User"'),
    ("connecting to SafeGrid server", "connecting to GuardNexa-safety server"),
    ("submit details to SafeGrid server", "submit details to GuardNexa-safety server"),
    ("Welcome to SafeGrid", "Welcome to GuardNexa-safety"),
    ("communicating with SafeGrid verification server", "communicating with GuardNexa-safety verification server"),
    ("SafeGrid OTP valid", "GuardNexa-safety OTP valid"),
    ("SafeGrid will lock", "GuardNexa-safety will lock"),
    ("registered SafeGrid mobile number", "registered GuardNexa-safety mobile number"),
])

# 7. demo_controller.js & admin_dashboard.js & map_controller.js
replace_in_file("frontend/static/js/demo_controller.js", [
    ("SafeGrid - Demo Controller", "GuardNexa-safety - Demo Controller"),
    ("Anonymized SafeGrid mesh", "Anonymized GuardNexa-safety mesh"),
    ("[SafeGrid Demo]", "[GuardNexa-safety Demo]"),
])

replace_in_file("frontend/static/js/admin_dashboard.js", [
    ("SafeGrid - Admin Panel", "GuardNexa-safety - Admin Panel"),
])

replace_in_file("frontend/static/js/map_controller.js", [
    ("SafeGrid - Enhanced Map Controller", "GuardNexa-safety - Enhanced Map Controller"),
    ("participating SafeGrid beacons", "participating GuardNexa-safety beacons"),
])

# 8. backend/app/main.py
replace_in_file("backend/app/main.py", [
    ("SafeGrid - Main FastAPI Application", "GuardNexa-safety - Main FastAPI Application"),
    ('title="SafeGrid Emergency Tracking Platform"', 'title="GuardNexa-safety Emergency Tracking Platform"'),
    ("SAFEGRID OFFICIAL EMERGENCY SAFETY INCIDENT BRIEF", "GUARDNEXA-SAFETY OFFICIAL EMERGENCY SAFETY INCIDENT BRIEF"),
    ("DISCLAIMER: SafeGrid preserves", "DISCLAIMER: GuardNexa-safety preserves"),
    ('{"message": "SafeGrid API is running."}', '{"message": "GuardNexa-safety API is running."}'),
])

# 9. backend/app/routers/police.py
replace_in_file("backend/app/routers/police.py", [
    ("SafeGrid - Police Station Dispatch", "GuardNexa-safety - Police Station Dispatch"),
    ("SAFEGRID POLICE ESCALATION ALERT!", "GUARDNEXA-SAFETY POLICE ESCALATION ALERT!"),
])

# 10. backend/app/routers/auth.py
replace_in_file("backend/app/routers/auth.py", [
    ("SafeGrid - Authentication", "GuardNexa-safety - Authentication"),
    ('full_name: Optional[str] = "SafeGrid User"', 'full_name: Optional[str] = "GuardNexa-safety User"'),
    ("SafeGrid Security: Your verification OTP", "GuardNexa-safety Security: Your verification OTP"),
    ("Welcome to SafeGrid", "Welcome to GuardNexa-safety"),
    ("SafeGrid Profile Activated!", "GuardNexa-safety Profile Activated!"),
    ("No SafeGrid account found", "No GuardNexa-safety account found"),
])

# 11. Scripts & configs
replace_in_file("run_247_service.py", [
    ("SafeGrid 24/7 Self-Healing Watchdog Supervisor", "GuardNexa-safety 24/7 Self-Healing Watchdog Supervisor"),
    ("SafeGrid 24/7 Watchdog Supervisor Activated", "GuardNexa-safety 24/7 Watchdog Supervisor Activated"),
    ("Shutting down SafeGrid 24/7 Supervisor...", "Shutting down GuardNexa-safety 24/7 Supervisor..."),
])

replace_in_file("stop_247_service.bat", [
    ("Stop SafeGrid 24/7 Service", "Stop GuardNexa-safety 24/7 Service"),
    ("Stopping SafeGrid 24/7 Supervisor", "Stopping GuardNexa-safety 24/7 Supervisor"),
    ("SafeGrid*", "GuardNexa*"),
    ("SafeGrid 24/7 Service has been stopped", "GuardNexa-safety 24/7 Service has been stopped"),
])

replace_in_file("Launch_SafeGrid.bat", [
    ("SafeGrid Emergency Platform", "GuardNexa-safety Emergency Platform"),
    ("Starting SafeGrid Emergency Safety & Tracking Platform", "Starting GuardNexa-safety Emergency Safety & Tracking Platform"),
    ("Launching SafeGrid web application...", "Launching GuardNexa-safety web application..."),
])

replace_in_file("render.yaml", [
    ("safegrid-emergency-platform", "guardnexa-safety-platform"),
])

replace_in_file("README.md", [
    ("SafeGrid", "GuardNexa-safety"),
    ("SAFEGRID", "GuardNexa-safety"),
])

print("\nRebranding complete!")
