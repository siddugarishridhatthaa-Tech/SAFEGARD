"""
GuardNexa-safety 24/7 Self-Healing Watchdog Supervisor
Keeps Uvicorn API server and Cloudflare Tunnel running 24/7.
Auto-restarts processes if they crash, logs status, and records active public URL.
"""

import os
import sys
import time
import re
import json
import signal
import subprocess
import threading
from datetime import datetime

# Configure safe utf-8 stdout/stderr for Windows console
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(ROOT_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

SUPERVISOR_LOG = os.path.join(LOG_DIR, "safegrid_247.log")
TUNNEL_LOG = os.path.join(LOG_DIR, "tunnel.log")
URL_FILE = os.path.join(ROOT_DIR, "ACTIVE_TUNNEL_URL.txt")
URL_JSON = os.path.join(ROOT_DIR, "latest_tunnel_url.json")
CLOUDFLARED_PATH = os.path.join(ROOT_DIR, "cloudflared.exe")

running = True
uvicorn_proc = None
tunnel_proc = None
active_url = None

def log(msg: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        with open(SUPERVISOR_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

def free_port_8000():
    try:
        if sys.platform == "win32":
            output = subprocess.check_output('netstat -ano | findstr :8000', shell=True, text=True, stderr=subprocess.DEVNULL)
            for line in output.strip().splitlines():
                parts = line.split()
                if len(parts) >= 5 and "LISTENING" in parts:
                    pid = parts[-1]
                    log(f"Cleaning up existing process on port 8000 (PID {pid})...")
                    subprocess.run(f"taskkill /F /PID {pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass

def start_uvicorn():
    global uvicorn_proc
    log("Starting Uvicorn backend server on 0.0.0.0:8000...")
    cmd = [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
    uvicorn_proc = subprocess.Popen(
        cmd,
        cwd=ROOT_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    )
    
    def stream_uvicorn():
        if uvicorn_proc and uvicorn_proc.stdout:
            for line in uvicorn_proc.stdout:
                if "ERROR" in line or "CRITICAL" in line:
                    log(f"[Uvicorn Error] {line.strip()}")
    
    t = threading.Thread(target=stream_uvicorn, daemon=True)
    t.start()
    time.sleep(2)
    return uvicorn_proc

def start_tunnel():
    global tunnel_proc, active_url
    if not os.path.exists(CLOUDFLARED_PATH):
        log(f"ERROR: cloudflared.exe not found at {CLOUDFLARED_PATH}")
        return None
        
    # Clear old tunnel log
    try:
        if os.path.exists(TUNNEL_LOG):
            os.remove(TUNNEL_LOG)
    except Exception:
        pass

    log("Starting Cloudflare Tunnel (IPv4 edge mode)...")
    cmd = [
        CLOUDFLARED_PATH, "tunnel",
        "--url", "http://127.0.0.1:8000",
        "--edge-ip-version", "4",
        "--logfile", TUNNEL_LOG
    ]
    tunnel_proc = subprocess.Popen(
        cmd,
        cwd=ROOT_DIR,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    )
    
    # Continuous background monitor for the tunnel log file
    def monitor_tunnel_log():
        global active_url
        while running:
            if os.path.exists(TUNNEL_LOG):
                try:
                    with open(TUNNEL_LOG, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                        matches = re.findall(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", content)
                        if matches:
                            latest = matches[-1]
                            if latest != active_url:
                                active_url = latest
                                log(f">> LIVE CLOUDFLARE PUBLIC URL: {active_url}")
                                with open(URL_FILE, "w", encoding="utf-8") as uf:
                                    uf.write(f"PUBLIC_URL={active_url}\nCHILD_PORTAL={active_url}/child\nPARENT_PORTAL={active_url}/parent\nUPDATED_AT={datetime.now().isoformat()}\n")
                                with open(URL_JSON, "w", encoding="utf-8") as jf:
                                    json.dump({
                                        "app_name": "GuardNexa-safety",
                                        "public_url": active_url,
                                        "child_portal": f"{active_url}/child",
                                        "parent_portal": f"{active_url}/parent",
                                        "updated_at": datetime.now().isoformat(),
                                        "status": "online"
                                    }, jf, indent=2)
                except Exception:
                    pass
            time.sleep(2)

    t = threading.Thread(target=monitor_tunnel_log, daemon=True)
    t.start()
    return tunnel_proc

def shutdown(signum=None, frame=None):
    global running, uvicorn_proc, tunnel_proc
    log("Shutting down GuardNexa-safety 24/7 Supervisor...")
    running = False
    
    if uvicorn_proc and uvicorn_proc.poll() is None:
        try:
            uvicorn_proc.terminate()
            uvicorn_proc.wait(timeout=3)
        except Exception:
            uvicorn_proc.kill()
            
    if tunnel_proc and tunnel_proc.poll() is None:
        try:
            tunnel_proc.terminate()
            tunnel_proc.wait(timeout=3)
        except Exception:
            tunnel_proc.kill()
            
    log("All processes cleanly stopped.")
    sys.exit(0)

def main():
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)
    
    log("=====================================================")
    log("     GuardNexa-safety 24/7 Watchdog Supervisor Activated     ")
    log("=====================================================")
    
    free_port_8000()
    start_uvicorn()
    time.sleep(2)
    start_tunnel()
    
    restart_count = 0
    while running:
        time.sleep(5)
        
        # Check Uvicorn
        if uvicorn_proc and uvicorn_proc.poll() is not None:
            restart_count += 1
            log(f"WARNING: Uvicorn exited with code {uvicorn_proc.returncode}. Auto-restarting (#{restart_count})...")
            free_port_8000()
            start_uvicorn()
            
        # Check Tunnel
        if tunnel_proc and tunnel_proc.poll() is not None:
            restart_count += 1
            log(f"WARNING: Cloudflare Tunnel exited with code {tunnel_proc.returncode}. Auto-restarting (#{restart_count})...")
            start_tunnel()

if __name__ == "__main__":
    main()
