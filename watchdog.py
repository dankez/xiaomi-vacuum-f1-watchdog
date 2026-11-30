#!/usr/bin/env python3
"""
Watchdog, 24/7 daemon & controller for Xiaomi Mi Robot Vacuum (rockrobo.vacuum.v1).
- `watchdog`: starts cleaning at 100% power and auto-restarts on brush error until battery <= 15% or docked.
- `daemon`: runs 24/7 silently in background; never starts vacuum on its own, but whenever you press
  Start on the vacuum, it enforces 100% power and auto-restarts whenever main brush sensor (error 5)
  stops it, until battery <= 15%, docked, or manually paused without error.
"""
import argparse
import os
import signal
import socket
import sys
import time
from datetime import datetime
from miio import RoborockVacuum, DeviceException

CONFIG_PATH = os.path.expanduser("~/xiaomi-vacuum/config.env")
running = True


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


def save_ip(ip):
    cfg = load_config()
    if cfg.get("VACUUM_IP") == ip:
        return
    cfg["VACUUM_IP"] = ip
    with open(CONFIG_PATH, "w") as f:
        for k, v in cfg.items():
            f.write(f"{k}={v}\n")
    os.chmod(CONFIG_PATH, 0o600)


def discover_ip(dev_id=None, timeout=2.5):
    if not dev_id:
        return None
    hello = bytes.fromhex("21310020ffffffffffffffffffffffffffffffffffffffffffffffffffffffff")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(timeout)
    try:
        s.sendto(hello, ("255.255.255.255", 54321))
        while True:
            data, addr = s.recvfrom(1024)
            if len(data) >= 12 and data[8:12].hex() == dev_id:
                return addr[0]
    except socket.timeout:
        return None
    except OSError:
        return None
    finally:
        s.close()


def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def handle_sig(sig, frame):
    global running
    log("Zastavujem (signál)...")
    running = False


def get_vacuum(ip=None, token=None):
    cfg = load_config()
    ip = ip or cfg.get("VACUUM_IP", "192.168.0.252")
    token = token or cfg.get("VACUUM_TOKEN")
    if not token:
        print("Chyba: VACUUM_TOKEN nie je v ~/xiaomi-vacuum/config.env", file=sys.stderr)
        sys.exit(1)
    return RoborockVacuum(ip, token), ip, token


def run_watchdog(vac, min_battery=15, interval=8, fan_speed=100):
    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    log(f"Spúšťam vysávanie na plný výkon (fan={fan_speed}%, stop pri batérii <= {min_battery}%)...")
    try:
        vac.set_fan_speed(fan_speed)
        vac.start()
    except DeviceException as e:
        log(f"Prvý štart zlyhal ({e}), skúsim v slučke...")

    consecutive_net_errors = 0
    restart_count = 0

    while running:
        time.sleep(interval)
        if not running:
            break
        try:
            st = vac.status()
            consecutive_net_errors = 0
        except DeviceException as e:
            consecutive_net_errors += 1
            log(f"Nedostupný ({consecutive_net_errors}x): {e}")
            if consecutive_net_errors >= 12:
                log("Vysávač je dlhšie offline (asi vybitý alebo vypnutý). Končím watchdog.")
                break
            continue

        bat = st.battery
        state = st.state
        err_code = st.error_code
        err_msg = st.error

        if bat is not None and bat <= min_battery:
            log(f"Nízka batéria ({bat}%), stav: {state}. Watchdog končí.")
            break

        if st.state_code == 8:  # Charging
            log(f"Vysávač je v docku a nabíja sa ({bat}%). Watchdog končí.")
            break

        if st.state_code in (5, 11, 17) and not st.got_error:
            if st.fanspeed != fan_speed:
                try:
                    vac.set_fan_speed(fan_speed)
                except (DeviceException, OSError):
                    pass
            log(f"OK: {state} | batéria {bat}% | plocha {st.clean_area:.1f} m² | reštartov: {restart_count}")
            continue

        restart_count += 1
        log(f"Zastavil! stav='{state}' (code={st.state_code}), chyba='{err_msg}' (code={err_code}), batéria={bat}% -> REŠTART #{restart_count}")
        try:
            vac.set_fan_speed(fan_speed)
            vac.start()
        except DeviceException as e:
            log(f"Chyba pri reštarte: {e}")


def run_daemon(ip, token, min_battery=15, interval=8, fan_speed=100):
    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    vac = RoborockVacuum(ip, token)
    log(f"24/7 daemon spustený (IP={ip}, fan={fan_speed}%, min_battery={min_battery}%). Čakám na štart vysávača...")

    active_session = False
    was_offline = False
    last_state = None
    last_err = None
    restarts = 0
    offline_polls = 0

    while running:
        try:
            st = vac.status()
            if was_offline:
                log(f"Vysávač je online ({ip}) | stav={st.state} | batéria={st.battery}%")
                was_offline = False
            offline_polls = 0
        except (DeviceException, OSError):
            offline_polls += 1
            if not was_offline:
                log(f"Vysávač offline ({ip}), čakám...")
                was_offline = True
            # Periodically rediscover IP in case DHCP assigned a new address
            if offline_polls % 6 == 0:
                found_ip = discover_ip(load_config().get("VACUUM_DEV_ID"))
                if found_ip and found_ip != ip:
                    log(f"Nájdená nová IP vysávača: {found_ip} (predtým {ip})")
                    ip = found_ip
                    save_ip(ip)
                    vac = RoborockVacuum(ip, token)
            time.sleep(20)
            continue

        bat = st.battery if st.battery is not None else 100
        code = st.state_code
        err = st.error_code

        # Active cleaning states: 5=Cleaning, 11=Spot, 17=Zone
        if code in (5, 11, 17) and not st.got_error:
            if not active_session:
                active_session = True
                restarts = 0
                log(f"Zachytené vysávanie! Batéria {bat}%, plocha {st.clean_area:.1f} m².")
            if st.fanspeed != fan_speed:
                try:
                    vac.set_fan_speed(fan_speed)
                    log(f"Nastavený plný výkon ({fan_speed}%).")
                except (DeviceException, OSError):
                    pass

        # Charging (8) or Returning home (6) or low battery -> end active session
        elif code in (6, 8) or bat <= min_battery:
            if active_session:
                log(f"Koniec vysávania (stav={st.state}, batéria={bat}%, reštartov={restarts}).")
                active_session = False

        # Manual pause without error (10=Paused, 3=Idle, 2=Charger disconnected) -> respect manual stop
        elif code in (2, 3, 10) and err == 0:
            if active_session:
                log(f"Ručne zastavené/pauznuté bez chyby (stav={st.state}). Ukončujem sledovanie relácie.")
                active_session = False

        # Main brush error (error_code == 5) during active session OR fresh transition into error 5
        elif err == 5 and bat > min_battery and (active_session or (last_err == 0 and code != 8)):
            active_session = True
            restarts += 1
            log(f"Chyba hlavnej kefy (error 5, batéria {bat}%) -> automatický REŠTART #{restarts}")
            time.sleep(2)
            try:
                vac.set_fan_speed(fan_speed)
                vac.start()
            except DeviceException as e:
                log(f"Chyba pri reštarte: {e}")

        else:
            if (code, err) != (last_state, last_err):
                log(f"Stav: {st.state} (code={code}), chyba={st.error} (code={err}), batéria={bat}%")

        last_state, last_err = code, err
        time.sleep(interval if active_session else 12)


def main():
    parser = argparse.ArgumentParser(description="Xiaomi Vacuum Controller, Watchdog & 24/7 Daemon")
    parser.add_argument("cmd", choices=["start", "watchdog", "daemon", "stop", "home", "find", "status", "max"], help="Príkaz")
    parser.add_argument("--ip", help="IP adresa vysávača")
    parser.add_argument("--token", help="MiIO token")
    parser.add_argument("--min-battery", type=int, default=15, help="Stop pri tejto batérii (default 15%%)")
    parser.add_argument("--interval", type=int, default=8, help="Interval kontroly v sekundách (default 8s)")
    args = parser.parse_args()

    vac, ip, token = get_vacuum(args.ip, args.token)

    if args.cmd == "status":
        st = vac.status()
        print(f"IP: {ip}")
        print(f"Stav: {st.state} (code={st.state_code})")
        print(f"Batéria: {st.battery}%")
        print(f"Výkon sania: {st.fanspeed}%")
        print(f"Plocha: {st.clean_area:.2f} m², Čas: {st.clean_time}")
        print(f"Chyba: {st.error} (code={st.error_code})")
    elif args.cmd == "start":
        vac.set_fan_speed(100)
        vac.start()
        print("Vysávanie spustené na 100% výkon.")
    elif args.cmd == "max":
        vac.set_fan_speed(100)
        print("Výkon nastavený na 100%.")
    elif args.cmd == "stop":
        vac.pause()
        print("Vysávač pozastavený.")
    elif args.cmd == "home":
        vac.home()
        print("Vysávač poslaný do docku.")
    elif args.cmd == "find":
        vac.find()
        print("Vysávač sa ozval.")
    elif args.cmd == "watchdog":
        run_watchdog(vac, min_battery=args.min_battery, interval=args.interval)
    elif args.cmd == "daemon":
        run_daemon(ip, token, min_battery=args.min_battery, interval=args.interval)


if __name__ == "__main__":
    main()
