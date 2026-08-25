from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv

from .io_utils.paths import get_paths

RANDOM_SEED: int = 42

# storage thresholds in bytes, see Execution Safety C
STORAGE_WARN_BYTES: int = 8 * 1024**3
STORAGE_STOP_BYTES: int = 10 * 1024**3

# AOI reference periods
HISTORICAL_START: str = "2015-01-01"
HISTORICAL_END: str = "2025-12-31"
PROJECTION_HORIZONS = (2030, 2040, 2050)
RCP_SCENARIOS = ("rcp45", "rcp85")

# top-6 buyer countries by 2022-2024 share, ISO3
# this is the seed list, may be revised in GRUP 3 after UN Comtrade pull
BUYER_ISO3 = ("PHL", "VNM", "SAU", "MEX", "THA", "AUS")


@dataclass(frozen=True)
class Credentials:
    cds_api_url: Optional[str]
    cds_api_key: Optional[str]
    gee_project_id: Optional[str]
    gee_service_account: Optional[str]
    gee_key_file: Optional[str]
    copernicus_user: Optional[str]
    copernicus_pass: Optional[str]


def load_credentials() -> Credentials:
    paths = get_paths()
    if paths.credentials_env.exists():
        load_dotenv(paths.credentials_env, override=False)
    return Credentials(
        cds_api_url=os.getenv("CDS_API_URL"),
        cds_api_key=os.getenv("CDS_API_KEY"),
        # No default project id. A wrong one fails with a confusing
        # permissions error rather than a missing-setting error, and
        # hardcoding a personal project leaks it into the repository.
        gee_project_id=os.getenv("GEE_PROJECT_ID", ""),
        gee_service_account=os.getenv("GEE_SERVICE_ACCOUNT"),
        gee_key_file=os.getenv("GEE_KEY_FILE"),
        copernicus_user=os.getenv("COPERNICUS_USER"),
        copernicus_pass=os.getenv("COPERNICUS_PASS"),
    )
