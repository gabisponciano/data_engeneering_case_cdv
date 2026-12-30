"""Download ONS wind constrained-off data."""

import logging
import os
import sys
import time
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

logger = logging.getLogger(__name__)

WIND_COFF_RESTRICTIONS_URL = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_tm/RESTRICAO_COFF_EOLICA_{year}_{month}.parquet"
WIND_COFF_RESTRICTIONS_DETAIL_URL = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_detail_tm/RESTRICAO_COFF_EOLICA_DETAIL_{year}_{month}.parquet"
URLS = {"raw_usi": WIND_COFF_RESTRICTIONS_URL, "raw_detail": WIND_COFF_RESTRICTIONS_DETAIL_URL}
RETRY_DELAYS = (2, 4, 0)


def download_file(url: str, path: Path) -> None:
    """Download url to path if the server copy changed, retrying transient failures."""
    for delay in RETRY_DELAYS:
        try:
            with urlopen(url, timeout=60) as response:
                modified_at = parsedate_to_datetime(response.headers["Last-Modified"]).timestamp()
                if path.exists() and path.stat().st_mtime == modified_at:
                    logger.info("Unchanged: %s", path.name)
                    return
                path.write_bytes(response.read())
            os.utime(path, (modified_at, modified_at))
            logger.info("Downloaded: %s", path.name)
            return
        except (OSError, HTTPException) as error:
            logger.warning("Download failed: %s (%s)", path.name, error)
            if isinstance(error, HTTPError) and error.code < 500:
                return
            time.sleep(delay)


def extract_data(start: int, end: int, output_dir: Path) -> dict[str, list[Path]]:
    """Download every month from start to end and return the available files per raw table."""
    logger.info("Starting extract")
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {table: [] for table in URLS}
    for month_index in range(start, end + 1):
        year, month = divmod(month_index, 12)
        for table, template in URLS.items():
            url = template.format(year=year, month=f"{month + 1:02d}")
            path = output_dir / url.rsplit("/", 1)[-1]
            download_file(url, path)
            if path.exists():
                files[table].append(path)
    if not all(files.values()):
        logger.error("No files available for the requested period")
        sys.exit(1)
    return files
