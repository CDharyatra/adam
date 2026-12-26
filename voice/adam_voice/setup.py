"""`python -m adam_voice.setup`: the only part of Adam that uses the network."""

from __future__ import annotations

import sys
from pathlib import Path

from .assets import ensure, load_manifest

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    assets = load_manifest(ROOT / "assets.toml")
    total = sum(a.size for a in assets)
    print(f"{len(assets)} assets, {total / 1e9:.2f} GB in total")
    failed = 0
    for asset in assets:
        print(f"  {asset.name} ({asset.size / 1e6:.0f} MB) ...", end=" ", flush=True)
        try:
            ensure(asset, ROOT / "models")
            print("ok" if asset.sha256 else "ok (size only: publisher gives no checksum)")
        except Exception as e:  # report every asset, then fail
            failed += 1
            print(f"FAILED: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
