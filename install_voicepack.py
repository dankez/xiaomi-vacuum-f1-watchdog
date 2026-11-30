#!/usr/bin/env python3
"""
Upload and install a .pkg voice pack onto rockrobo.vacuum.v1 over LAN.
Usage: ./venv/bin/python install_voicepack.py f1_pack.pkg [--sid 10003] [--volume 100]
"""
import argparse
import hashlib
import http.server
import os
import socket
import socketserver
import sys
import threading
import time
from miio import RoborockVacuum

CONFIG_PATH = os.path.expanduser("~/xiaomi-vacuum/config.env")


def load_config():
    cfg = {}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip()
    return cfg


def get_local_ip_for(target_ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target_ip, 54321))
        return s.getsockname()[0]
    finally:
        s.close()


def main():
    parser = argparse.ArgumentParser(description="Install .pkg voice pack onto rockrobo.vacuum.v1")
    parser.add_argument("pkg", help="Path to encrypted .pkg file")
    parser.add_argument("--sid", type=int, default=10005, help="Custom sound ID (>10000)")
    parser.add_argument("--port", type=int, default=8765, help="Local HTTP server port")
    parser.add_argument("--volume", type=int, default=100, help="Speaker volume (0-100)")
    args = parser.parse_args()

    pkg_path = os.path.abspath(args.pkg)
    if not os.path.exists(pkg_path):
        print(f"File not found: {pkg_path}", file=sys.stderr)
        sys.exit(1)

    cfg = load_config()
    vac_ip = cfg.get("VACUUM_IP")
    token = cfg.get("VACUUM_TOKEN")
    if not vac_ip or not token:
        print("Missing VACUUM_IP or VACUUM_TOKEN in config.env", file=sys.stderr)
        sys.exit(1)

    my_ip = get_local_ip_for(vac_ip)
    pkg_dir = os.path.dirname(pkg_path)
    pkg_name = os.path.basename(pkg_path)
    md5 = hashlib.md5(open(pkg_path, "rb").read()).hexdigest()

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=pkg_dir, **kw)
        def log_message(self, fmt, *a):
            print("HTTP:", fmt % a, flush=True)

    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer((my_ip, args.port), QuietHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    try:
        vac = RoborockVacuum(vac_ip, token)
        url = f"http://{my_ip}:{args.port}/{pkg_name}"
        print(f"Installing {pkg_name} onto {vac_ip} via {url} (MD5={md5})...", flush=True)
        vac.install_sound(url, md5, args.sid)

        for _ in range(60):
            time.sleep(1.5)
            prog = vac.sound_install_progress()
            print("PROGRESS:", prog, flush=True)
            if getattr(prog, "state", None) == 3 or getattr(prog, "is_errored", False):
                break

        time.sleep(1)
        vac.set_sound_volume(args.volume)
        print(f"Volume set to {vac.sound_volume()}%", flush=True)
        vac.find()
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
