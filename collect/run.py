"""Start the collection server.

Example:
  python -m collect.run --data-dir "~/Library/CloudStorage/OneDrive-<your Sunway folder>/MESA/data/raw"
"""
import argparse
import os
import secrets
import socket
from pathlib import Path

import uvicorn


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=os.environ.get("MESA_DATA_DIR", "data/raw"))
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--local-only", action="store_true",
                    help="single-computer mode: listen on this computer only (use with /session)")
    a = ap.parse_args()

    d = Path(a.data_dir).expanduser().resolve()
    d.mkdir(parents=True, exist_ok=True)
    os.environ["MESA_DATA_DIR"] = str(d)
    pin = os.environ.get("MESA_PIN") or f"{secrets.randbelow(10000):04d}"
    os.environ["MESA_PIN"] = pin

    existing = sum(1 for p in d.iterdir() if p.is_dir() and p.name.startswith("STU"))
    print("\nMESA collection server")
    print(f"  Data folder : {d}  ({existing} participants so far)")
    if "onedrive" not in str(d).lower():
        print("  WARNING     : this path does not look like a OneDrive folder, so files will NOT sync to OneDrive.")
    print(f"  Session app : http://localhost:{a.port}/session   (whole session on this computer)")
    print(f"  Remote app  : http://localhost:{a.port}/take   (self-guided, e-consent)")
    print(f"  Access code : {pin}   (participants type it on /take, or /survey)")
    if not a.local_only:
        print(f"  Participants: http://{lan_ip()}:{a.port}/survey   (same private Wi-Fi only)")
        print(f"  Interviewer : http://localhost:{a.port}/interview   (this computer only)")
    else:
        print("  Local-only  : not reachable from other devices")
    print()
    uvicorn.run("collect.server:app", host="127.0.0.1" if a.local_only else "0.0.0.0", port=a.port)


if __name__ == "__main__":
    main()
