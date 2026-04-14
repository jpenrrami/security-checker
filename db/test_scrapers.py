"""Basic smoke checks for scraper/API modules."""

from __future__ import annotations

import logging

from wpscan_api import wordpress
from wpscan_scraper import extract_slugs


LOGGER = logging.getLogger(__name__)


def test_scraper_output(scraper_func, scraper_name):
    LOGGER.info("Checking scraper %s", scraper_name)
    result = scraper_func()
    if isinstance(result, list) and len(result) > 0:
        LOGGER.info("%s returned %s items", scraper_name, len(result))
    else:
        LOGGER.error("%s returned an invalid or empty list", scraper_name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    test_scraper_output(extract_slugs, "wpscan_scraper.extract_slugs")
    test_scraper_output(wordpress.get_all_versions, "wpscan_api.get_all_versions")
    test_scraper_output(wordpress.get_all_plugins, "wpscan_api.get_all_plugins")
