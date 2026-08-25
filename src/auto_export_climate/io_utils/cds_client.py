from __future__ import annotations

from ..config import load_credentials
from ..logging_setup import get_logger

log = get_logger(__name__)


def get_cds_client():
    try:
        import cdsapi
    except ImportError as e:
        raise RuntimeError("cdsapi not installed. Run: pip install cdsapi==0.7.0") from e

    creds = load_credentials()
    if not creds.cds_api_url or not creds.cds_api_key:
        raise ValueError(
            "CDS_API_URL or CDS_API_KEY missing in credentials.env. "
            "Get a key at https://cds.climate.copernicus.eu/profile and add it to credentials.env."
        )
    client = cdsapi.Client(url=creds.cds_api_url, key=creds.cds_api_key, quiet=True, verify=True)
    log.info("CDS client constructed")
    return client


def ping_cds() -> bool:
    """Lightweight check, only validates that client can be constructed and url resolves."""
    import socket
    from urllib.parse import urlparse

    creds = load_credentials()
    if not creds.cds_api_url:
        return False
    host = urlparse(creds.cds_api_url).hostname
    if not host:
        return False
    try:
        socket.gethostbyname(host)
        return True
    except OSError:
        return False
