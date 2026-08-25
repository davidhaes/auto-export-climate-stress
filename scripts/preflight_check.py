from __future__ import annotations

import socket
import sys
import urllib.request
from pathlib import Path

from auto_export_climate.config import load_credentials
from auto_export_climate.io_utils.cds_client import ping_cds
from auto_export_climate.io_utils.gee_client import init_ee
from auto_export_climate.io_utils.paths import get_paths
from auto_export_climate.io_utils.storage_guard import assert_under_cap, humanize, total_data_bytes
from auto_export_climate.logging_setup import get_logger

log = get_logger("preflight")

# multiple endpoints, preflight passes if any one resolves + responds
GADM_PROBES = [
    "https://data.humdata.org/",
    "https://raw.githubusercontent.com/",
    "https://www.openstreetmap.org/",
]


def check_python() -> tuple[bool, str]:
    v = sys.version_info
    ok = v.major == 3 and v.minor == 11
    msg = f"Python {v.major}.{v.minor}.{v.micro}"
    if not ok:
        msg += " (expected 3.11.x; create a 3.11 venv)"
    return ok, msg


def check_credentials_file() -> tuple[bool, str]:
    p = get_paths().credentials_env
    if not p.exists():
        return False, f"credentials.env not found at {p}. Copy credentials.env.example."
    return True, f"credentials.env found at {p}"


def check_gee() -> tuple[bool, str]:
    try:
        init_ee()
        return True, "GEE init OK via service account"
    except Exception as e:
        return False, f"GEE init failed: {e}"


def check_cds() -> tuple[bool, str]:
    creds = load_credentials()
    if not creds.cds_api_key:
        return False, "CDS_API_KEY missing in credentials.env"
    reachable = ping_cds()
    if not reachable:
        return False, "CDS host not resolvable, check internet or DNS"
    return True, "CDS host reachable, key present"


def check_internet_gadm() -> tuple[bool, str]:
    # generic internet reachability; AOI script has its own multi-source fallback
    hosts = ["github.com", "raw.githubusercontent.com", "data.humdata.org",
             "cds.climate.copernicus.eu"]
    for host in hosts:
        try:
            socket.gethostbyname(host)
            req = urllib.request.Request(
                f"https://{host}/", method="GET",
                headers={"Range": "bytes=0-0", "User-Agent": "preflight/0.1"},
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                if 200 <= r.status < 500:
                    return True, f"internet ok via {host} (status {r.status})"
        except Exception:
            continue
    return False, "no reachable internet endpoint among github/humdata/cds"


def check_writable() -> tuple[bool, str]:
    p = get_paths()
    p.ensure()
    probe = p.logs / ".write_probe"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True, f"writable: {p.logs}"
    except OSError as e:
        return False, f"cannot write to logs folder: {e}"


def check_initial_storage() -> tuple[bool, str]:
    try:
        total = total_data_bytes()
        assert_under_cap("preflight")
        return True, f"initial storage: {humanize(total)}"
    except Exception as e:
        return False, f"storage check failed: {e}"


def main() -> int:
    checks = [
        ("python", check_python),
        ("credentials.env", check_credentials_file),
        ("writable folders", check_writable),
        ("internet/GADM", check_internet_gadm),
        ("CDS", check_cds),
        ("GEE", check_gee),
        ("storage", check_initial_storage),
    ]
    failures: list[str] = []
    for name, fn in checks:
        ok, msg = fn()
        if ok:
            log.info(f"[OK]   {name}: {msg}")
        else:
            log.error(f"[FAIL] {name}: {msg}")
            failures.append(name)

    if failures:
        log.error(f"preflight failed: {failures}. Pipeline will not run until resolved.")
        return 1
    log.info("preflight passed, ready to run pipeline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
