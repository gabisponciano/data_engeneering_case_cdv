"""Download ONS wind constrained-off data."""

import logging
import os
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

logger = logging.getLogger(__name__)

WIND_COFF_RESTRICTIONS_URL = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_tm/RESTRICAO_COFF_EOLICA_{year}_{month}.parquet"
WIND_COFF_RESTRICTIONS_DETAIL_URL = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_detail_tm/RESTRICAO_COFF_EOLICA_DETAIL_{year}_{month}.parquet"


def download_file(url: str, path: Path) -> None:
    """Download url to path unless the local copy has the server's modification date."""
    try:
        with urlopen(url, timeout=60) as response:
            modified_at = parsedate_to_datetime(response.headers["Last-Modified"]).timestamp()
            if path.exists() and path.stat().st_mtime == modified_at:
                logger.info("Unchanged: %s", path.name)
                return
            path.write_bytes(response.read())
        os.utime(path, (modified_at, modified_at))
        logger.info("Downloaded: %s", path.name)
    except HTTPError as error:
        if error.code != 404:
            raise
        logger.warning("Not available: %s", path.name)


def extract_data(start: int, end: int, output_dir: Path) -> None:
    """Download both datasets for every month index from start to end, inclusive."""
    output_dir.mkdir(parents=True, exist_ok=True)
    for month_index in range(start, end + 1):
        year, month = divmod(month_index, 12)
        for template in (WIND_COFF_RESTRICTIONS_URL, WIND_COFF_RESTRICTIONS_DETAIL_URL):
            url = template.format(year=year, month=f"{month + 1:02d}")
            download_file(url, output_dir / url.rsplit("/", 1)[-1])
