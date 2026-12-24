#!/usr/bin/env python3
"""Put a Midea/BUGU fan on your Wi-Fi with no app, account or cloud.

Needs Python 3.9+ and:  pip install pycryptodome      (Windows, macOS or Linux)

  1. Join the fan's hotspot (bugu_fa_XXXX; open, or password 12345678), then:
         python midea_fan_setup.py check      read-only, changes nothing
         python midea_fan_setup.py wifi       sends your Wi-Fi details to the fan
     If it can't find the fan, add the hotspot's "IPv4 default gateway", e.g.
         python midea_fan_setup.py check 172.31.254.250
  2. Rejoin your own Wi-Fi, then:
         python midea_fan_setup.py find       lists Midea devices on your network
         python midea_fan_setup.py key 192.168.x.x
                                             prints the values Home Assistant needs

IMPORTANT: block the fan's internet access in your router BEFORE setting it up,
and leave it blocked. See README.md.

Original work by Bedz01: https://github.com/Bedz01/midea-ac-nocloud
This is an adaptation of it for fans.
MIT License, Copyright (c) 2026 bedz01 and contributors. See LICENSE.
"""
import argparse
import getpass
import os
import re
import socket
import struct
import sys
import time
from datetime import datetime, timezone
from hashlib import md5, sha256

try:
    from Crypto.Cipher import AES
    from Crypto.Util import Padding
except ImportError:
    sys.exit("Missing library. Run:  pip install pycryptodome")

# The fan's address on its own hotspot: BUGU modules, then newer Midea ones.
HOTSPOT_IPS = ("172.31.254.250", "192.168.1.1")
FAN_TYPE = 0xFA
DISCOVERY_PORTS = (6445, 20086)
SIGN_KEY = b"xhdiwjnchekd4d512chdjx5d8e4c394D2D7S"
ENC_KEY = md5(SIGN_KEY).digest()
DISCOVERY_MSG = bytes.fromhex(
    "5a5a011148009200" + "00" * 32
    + "7f75bd6b3e4f8b762e849c6e578d6590036e9d4342a50f1f569eb8ec918e92e5")

_msg_id = 0


def encrypt(data):
    return AES.new(ENC_KEY, AES.MODE_ECB).encrypt(Padding.pad(data, 16))


def decrypt(data):
    return Padding.unpad(AES.new(ENC_KEY, AES.MODE_ECB).decrypt(data), 16)


def packet(msg_type, device_id, payload):
    global _msg_id
    _msg_id += 1
    n = datetime.now(timezone.utc)
    stamp = bytes([n.microsecond // 10000, n.second, n.minute, n.hour,
                   n.day, n.month, n.year % 100, n.year // 100])
    enc = encrypt(payload)
    body = (b"\x5a\x5a\x01\x11" + struct.pack("<HHI", 56 + len(enc), msg_type, _msg_id)
            + stamp + device_id.to_bytes(6, "little") + bytes(14) + enc)
    return body + md5(body + SIGN_KEY).digest()


class UnsignedReply(bytes):
    """A reply whose signature didn't verify, so its status byte isn't certain."""


def recv_exact(s, n):
    data = b""
    while len(data) < n:
        chunk = s.recv(n - len(data))
        if not chunk:
            raise ConnectionError("the fan closed the connection")
        data += chunk
    return data


def request(s, msg_type, device_id, payload):
    s.sendall(packet(msg_type, device_id, payload))
    while True:
        head = recv_exact(s, 6)
        if head[:2] != b"\x5a\x5a":
            sys.exit(f"Unexpected reply from the fan: {head.hex()}")
        pkt = head + recv_exact(s, struct.unpack_from("<H", head, 4)[0] - 6)
        reply_type = struct.unpack_from("<H", pkt, 6)[0]
        signed = md5(pkt[:-16] + SIGN_KEY).digest() == pkt[-16:]
        payload = None
        # Older modules may leave the reply unsigned and/or unencrypted.
        for body in (pkt[40:-16], pkt[40:]):
            if body and len(body) % 16 == 0:
                try:
                    payload = decrypt(body)
                    break
                except ValueError:
                    pass
        if payload is None:
            payload = pkt[40:-16] if signed else pkt[40:]
        print(f"reply: type=0x{reply_type:04x} header={pkt[2:4].hex()} length={len(pkt)} "
              f"signed={'yes' if signed else 'no'} data={payload[:8].hex() or '(empty)'}")
        if reply_type == (msg_type | 0x8000):
            return payload if signed else UnsignedReply(payload)


def discover(*ips):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(2)
    data = None
    for _ in range(5):
        for ip in ips:
            for port in DISCOVERY_PORTS:
                try:
                    s.sendto(DISCOVERY_MSG, (ip, port))
                except OSError:     # no route to this candidate address
                    pass
        # Windows reports "port unreachable" on recvfrom, so read a few times.
        for _ in range(len(ips) * len(DISCOVERY_PORTS) + 1):
            try:
                data, addr = s.recvfrom(4096)
                break
            except socket.timeout:
                break
            except OSError:
                continue
        if data is not None:
            break
    s.close()
    if data is None:
        print(f"No discovery answer from {' or '.join(ips)}. Testing its control port:")
        for ip in ips:
            try:
                socket.create_connection((ip, 6444), timeout=3).close()
                print(f"  {ip}:6444 is OPEN")
            except OSError as e:
                print(f"  {ip}:6444 failed ({e})")
        sys.exit("Unplug any network cable, turn off any VPN, and check you're still on the "
                 "right Wi-Fi.")
    if data[:5] == b"<?xml":
        sys.exit("This is a very old V1 module, which this script doesn't handle.\n"
                 + data.decode(errors="replace"))
    return parse(data, addr[0])


def parse(data, ip):
    protocol = 2
    if data[:2] == b"\x83\x70":
        protocol, data = 3, data[8:-16]
    if data[:2] != b"\x5a\x5a":
        sys.exit(f"Unrecognised reply: {data[:16].hex()}")
    p = decrypt(data[40:-16])
    n = p[40]
    ssid = p[41:41 + n].decode(errors="replace")

    def at(off, size=1):
        return p[off + n:off + n + size]

    sn = p[8:40].decode("ascii", errors="replace")
    mac = at(63, 6)
    if len(mac) != 6:
        mac = bytes.fromhex(sn[16:28]) if re.fullmatch(r"[0-9A-Fa-f]{12}", sn[16:28]) else b""
    m = re.search(r"_([0-9A-Fa-f]{2})_", ssid)
    f1 = (at(43) or b"\0")[0]
    f2 = (at(44) or b"\0")[0]
    extra = bool(f1 & 0x80)
    return {"ip": ip, "protocol": protocol, "device_id": int.from_bytes(data[20:26], "little"),
            "port": int.from_bytes(p[4:6], "little") or 6444, "sn": sn, "ssid": ssid,
            "type": int(m.group(1), 16) if m else (at(55) or b"\0")[0],
            "subtype": int.from_bytes(at(57, 2), "little"), "mac": mac,
            "setup": int.from_bytes(at(45, 4), "little"), "flags": f"{f1:02x} {f2:02x}",
            "want_channel": extra and bool(f1 & 0x02), "want_region": extra and bool(f1 & 0x20),
            "want_functions": extra and bool(f2 & 0x01)}


def show(d):
    # Serial is masked so this block is safe to paste into a chat.
    print(f"found {d['ssid']}  type=0x{d['type']:02x}  subtype={d['subtype']}  id={d['device_id']}")
    print(f"      address={d['ip']}")
    print(f"      serial={d['sn'][:17]}...  port={d['port']}  protocol=V{d['protocol']}")
    print(f"      setup version={d['setup']}  flags={d['flags']}")


def blocker(d):
    if d["type"] != FAN_TYPE:
        return f"this is device type 0x{d['type']:02x}, not a fan (0xfa)"
    if d["setup"] not in (0, 2):
        return f"setup version {d['setup']} isn't supported by this script"
    if d["want_region"] or d["want_functions"]:
        return "the module wants region/server fields this script doesn't send"
    return None


def cmd_check(args):
    d = discover(*([args.ip] if args.ip else HOTSPOT_IPS))
    show(d)
    why = blocker(d)
    print(f"\nSTOP: {why}." if why else "\nOK: this script knows how to set it up. Next: wifi")


def ask_wifi():
    ssid = input("Your 2.4 GHz Wi-Fi name (exact, case-sensitive): ")
    psk = getpass.getpass("Wi-Fi password (hidden as you type): ")
    if not 1 <= len(ssid.encode()) <= 32 or not 8 <= len(psk.encode()) <= 63:
        sys.exit("The name must be 1-32 characters and the password 8-63.")
    return ssid, psk


def java_hash(text):
    h = 0
    for c in text:
        h = (31 * h + ord(c)) & 0xFFFFFFFF
    return h


def cmd_wifi(args):
    d = discover(*([args.ip] if args.ip else HOTSPOT_IPS))
    show(d)
    why = blocker(d)
    if why:
        sys.exit(f"STOP: {why}. Nothing was changed.")
    ssid, psk = ask_wifi()
    ssid_b, psk_b = ssid.encode(), psk.encode()
    bssid = b""
    channel = 0
    if d["setup"] == 2:
        raw = input("Router's 2.4 GHz BSSID (like aa:bb:cc:dd:ee:ff): ")
        raw = re.sub(r"[^0-9A-Fa-f]", "", raw)
        if len(raw) != 12:
            sys.exit("That isn't a valid BSSID. Nothing was changed.")
        bssid = bytes.fromhex(raw)
        if d["want_channel"]:
            channel = int(input("Router's 2.4 GHz channel (1-13): "))
            if not 1 <= channel <= 13:
                sys.exit("The channel must be 1-13. Nothing was changed.")

    s = socket.create_connection((d["ip"], d["port"]), timeout=10)
    if d["setup"] == 0:
        dev = d["device_id"]
        if dev == 0:
            new = java_hash(d["sn"]).to_bytes(4, "little") + bytes([FAN_TYPE, 0xFF])
            request(s, 0x0043, 0, d["sn"].encode().ljust(32, b"\0")[:32] + new)
            dev = int.from_bytes(new, "little")
        reply = request(s, 0x0068, dev, bytes([2, len(ssid_b), len(psk_b)]) + ssid_b + psk_b)
        if not reply or reply[0] != 0:
            sys.exit(f"The fan rejected the Wi-Fi details (reply {reply.hex()}).")
        try:
            request(s, 0x0081, dev, b"\x02")
        except OSError:
            pass                    # expected: the hotspot disappears
    else:
        gbk = ssid.encode("gbk")
        code = os.urandom(2) + md5(bssid + psk_b).digest()[:14]
        payload = (code + bytes([len(ssid_b)]) + ssid_b + bytes([len(psk_b)]) + psk_b
                   + b"\x06" + bssid + bytes([len(gbk)]) + gbk
                   + (bytes([channel]) if d["want_channel"] else b"") + b"\x01\x01\x01")
        try:
            reply = request(s, 0x0070, d["device_id"], payload)
        except OSError as e:
            print(f"No readable reply ({e}). It may still have worked.")
            reply = UnsignedReply()
        if isinstance(reply, UnsignedReply):
            print("The reply couldn't be verified, so check whether the fan joined.")
        elif not reply or reply[0] != 0:
            hint = "wrong password or BSSID" if reply[:1] == b"\x04" else f"reply {reply.hex()}"
            sys.exit(f"The fan rejected the Wi-Fi details ({hint}).")
    s.close()
    print(f"\nSent. The fan should now join {ssid}. In your router, look for "
          f"{d['mac'].hex(':') or 'a new device'} and give it a fixed IP.\n"
          "Rejoin your own Wi-Fi, wait a minute, then run:  find")


def cmd_find(_args):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("192.0.2.1", 9))     # sends nothing; just reveals our own address
    me = s.getsockname()[0]
    s.close()
    net = me.rsplit(".", 1)[0]
    print(f"Looking for Midea devices on {net}.x (about 10 seconds)...\n")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(0.02)
    seen = {}

    def read():
        try:
            data, addr = s.recvfrom(4096)
        except socket.timeout:
            return
        except OSError:
            return
        if addr[0] not in seen:
            try:
                seen[addr[0]] = parse(data, addr[0])
            except (SystemExit, ValueError, IndexError):
                seen[addr[0]] = None

    for _ in range(2):
        for host in range(1, 255):
            try:
                s.sendto(DISCOVERY_MSG, (f"{net}.{host}", DISCOVERY_PORTS[0]))
            except OSError:
                pass
            read()
    end = time.monotonic() + 3
    while time.monotonic() < end:
        read()
    s.close()
    for ip, d in seen.items():
        if d:
            show(d)
        else:
            print(f"{ip} answered in a format this script doesn't know")
    if not seen:
        print("Nothing answered.")


def cmd_key(args):
    d = discover(args.ip)
    show(d)
    token = key = b""
    if d["protocol"] == 3:
        print("\nV3 module: testing the key made from your Wi-Fi details.")
        ssid, psk = ask_wifi()
        r3 = sha256(ssid.encode() + psk.encode() + d["mac"]).digest()
        key = os.urandom(32)
        token = AES.new(r3, AES.MODE_CBC, bytes(16)).encrypt(key) + sha256(key).digest()
        s = socket.create_connection((args.ip, d["port"]), timeout=10)
        s.sendall(bytes.fromhex("8370004020000000") + token)
        try:
            reply = s.recv(256)
        except OSError:
            reply = b""
        s.close()
        ok = len(reply) >= 72 and sha256(
            AES.new(key, AES.MODE_CBC, bytes(16)).decrypt(reply[8:40])).digest() == reply[40:72]
        if not ok:
            sys.exit(f"The fan refused the key (reply {reply[:16].hex() or 'none'}). Check the Wi-Fi "
                     "name and password. If they're right, block the fan's internet access in your "
                     "router, reset the fan, get it back on Wi-Fi and run this again.")
        print("The fan accepted it.")
    print("\nEnter these in Home Assistant (Midea AC LAN > Configure manually):")
    print(f"  Appliance code / ID : {d['device_id']}\n  Appliance type      : Fan (FA)")
    print(f"  IP address          : {args.ip}\n  Port                : {d['port']}")
    print(f"  Model               : {d['sn'][9:17]}")
    print(f"  Protocol version    : {d['protocol']}\n  Subtype (if asked)  : {d['subtype']}")
    print(f"  Token               : {token.hex() or '(leave blank)'}")
    print(f"  Key                 : {key.hex() or '(leave blank)'}")
    if key:
        print("\nKeep the token and key private: they allow control of the fan.")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    for name, func in (("check", cmd_check), ("wifi", cmd_wifi)):
        p = sub.add_parser(name)
        p.add_argument("ip", nargs="?", help="the fan's address on its hotspot")
        p.set_defaults(func=func)
    sub.add_parser("find").set_defaults(func=cmd_find)
    k = sub.add_parser("key")
    k.add_argument("ip")
    k.set_defaults(func=cmd_key)
    args = ap.parse_args()
    try:
        args.func(args)
    except OSError as e:
        sys.exit(f"Network error: {e}")


if __name__ == "__main__":
    main()
