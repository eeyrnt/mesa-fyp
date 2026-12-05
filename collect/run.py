"""Start the collection server.

Example:
  python -m collect.run --data-dir "~/Library/CloudStorage/OneDrive-<your Sunway folder>/MESA/data/raw"
"""
import argparse
import os
import secrets
from pathlib import Path

import uvicorn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=os.environ.get("MESA_DATA_DIR", "data/raw"))
    ap.add_argument("--port", type=int, default=8000)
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
    print(f"  Self-guided : http://localhost:{a.port}/take   (participant on this laptop, e-consent)")
    print(f"  Access code : {pin}   (the participant types it on /take)")
    print("  Local only  : not reachable from other devices\n")
    uvicorn.run("collect.server:app", host="127.0.0.1", port=a.port)


if __name__ == "__main__":
    main()
