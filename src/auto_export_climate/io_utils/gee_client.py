from __future__ import annotations

from pathlib import Path

from ..config import load_credentials
from ..logging_setup import get_logger

log = get_logger(__name__)

_INITIALIZED = False


def init_ee() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    try:
        import ee
    except ImportError as e:
        raise RuntimeError(
            "earthengine-api not installed. Run: pip install earthengine-api==0.1.408"
        ) from e

    creds = load_credentials()
    key_file = creds.gee_key_file
    if not key_file or not Path(key_file).exists():
        raise FileNotFoundError(
            f"GEE key file not found at `{key_file}`. "
            "Check GEE_KEY_FILE in credentials.env. It should point at the "
            "service-account JSON key, kept outside this repository."
        )
    if not creds.gee_service_account:
        raise ValueError(
            "GEE_SERVICE_ACCOUNT missing in credentials.env. Format is "
            "name@project-id.iam.gserviceaccount.com"
        )

    try:
        sa_creds = ee.ServiceAccountCredentials(creds.gee_service_account, key_file)
        ee.Initialize(credentials=sa_creds, project=creds.gee_project_id)
    except Exception as e:
        raise RuntimeError(
            f"GEE init failed: {e}. "
            f"Check that the service account `{creds.gee_service_account}` "
            f"has access to project `{creds.gee_project_id}` "
            "and that the key file is valid JSON."
        ) from e

    log.info(f"GEE initialized, project={creds.gee_project_id}")
    _INITIALIZED = True


def is_initialized() -> bool:
    return _INITIALIZED
