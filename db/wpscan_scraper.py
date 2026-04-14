"""Controlled Selenium scraper with persistent plugin cache."""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from settings import (
    CHROME_BIN,
    CHROMEDRIVER_PATH,
    FORCE_REFRESH_PLUGINS,
    PLUGINS_CACHE_PATH,
    SCRAPER_PAGE_DELAY_SECONDS,
    SCRAPER_WAIT_TIMEOUT,
)
from state_store import load_json_file, save_json_file


BASE_URL = "https://wpscan.com/plugins"
VALID_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
LOGGER = logging.getLogger(__name__)


def _build_driver():
    options = Options()
    options.binary_location = CHROME_BIN
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument(
        "--user-agent=security-checker/1.0 (educational-use; low-rate-scraper)"
    )
    service = Service(CHROMEDRIVER_PATH)
    driver = webdriver.Chrome(service=service, options=options)
    return driver


def _wait_for_table(driver):
    WebDriverWait(driver, SCRAPER_WAIT_TIMEOUT).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "div.vulnerabilities__table--body"))
    )


def _build_filter_url(filter_value, page):
    if filter_value is None:
        return f"{BASE_URL}?page={page}&get"
    if page == 1:
        return f"{BASE_URL}?get={filter_value}"
    return f"{BASE_URL}?page={page}&get={filter_value}"


def extract_slugs():
    """Recorre los filtros alfabéticos de WPScan y devuelve slugs válidos."""
    driver = _build_driver()
    all_slugs = []
    filters = [None] + list("abcdefghijklmnopqrstuvwxyz")

    try:
        for filter_value in filters:
            filter_label = filter_value if filter_value is not None else "0-9"
            first_url = _build_filter_url(filter_value, 1)
            LOGGER.info("Scraping WPScan filter %s", filter_label)

            try:
                driver.get(first_url)
                _wait_for_table(driver)
            except (TimeoutException, WebDriverException):
                LOGGER.warning("Failed to load %s", first_url)
                continue

            pagination_links = driver.find_elements(
                By.CSS_SELECTOR, "ul.vulnerabilities__pagination li a"
            )
            page_numbers = []
            for link in pagination_links:
                text = link.text.strip()
                if text.isdigit():
                    page_numbers.append(int(text))

            filter_max = max(page_numbers) if page_numbers else 1
            LOGGER.info("WPScan filter %s has %s pages", filter_label, filter_max)

            for page in range(1, filter_max + 1):
                url = _build_filter_url(filter_value, page)
                try:
                    driver.get(url)
                    _wait_for_table(driver)
                except (TimeoutException, WebDriverException):
                    LOGGER.warning("Failed to load %s", url)
                    break

                rows = driver.find_elements(By.CSS_SELECTOR, "div.vulnerabilities__table--row")
                if not rows:
                    LOGGER.info("No rows found for %s", url)
                    break

                for row in rows:
                    try:
                        slug_elem = row.find_element(
                            By.CSS_SELECTOR, "div.vulnerabilities__table--slug a"
                        )
                    except NoSuchElementException:
                        continue

                    slug = slug_elem.text.strip().lower()
                    if slug and VALID_SLUG_PATTERN.fullmatch(slug):
                        all_slugs.append(slug)

                time.sleep(max(SCRAPER_PAGE_DELAY_SECONDS, 0.0))
    finally:
        driver.quit()

    return all_slugs


def _cache_default():
    return {"generated_at": None, "plugins": []}


def load_plugins_cache():
    data = load_json_file(PLUGINS_CACHE_PATH, _cache_default())
    plugins = [
        slug
        for slug in data.get("plugins", [])
        if isinstance(slug, str) and VALID_SLUG_PATTERN.fullmatch(slug)
    ]
    return sorted(set(plugins))


def save_plugins_cache(plugins):
    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "plugins": sorted(set(plugins)),
    }
    save_json_file(PLUGINS_CACHE_PATH, data)


def extract_plugins():
    if not FORCE_REFRESH_PLUGINS:
        cached_plugins = load_plugins_cache()
        if cached_plugins:
            LOGGER.info(
                "Using plugin cache from %s with %s plugins",
                PLUGINS_CACHE_PATH,
                len(cached_plugins),
            )
            return cached_plugins

    LOGGER.info("Plugin cache missing or refresh requested; running Selenium scraper")
    plugins = sorted(set(extract_slugs()))
    save_plugins_cache(plugins)
    LOGGER.info("Stored plugin cache in %s with %s plugins", PLUGINS_CACHE_PATH, len(plugins))
    return plugins


if __name__ == "__main__":
    raise SystemExit(0)
