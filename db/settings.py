"""Security-related runtime settings."""

import os
from pathlib import Path


def _first_env(*names, default=None, required=False):
    for name in names:
        value = os.getenv(name)
        if value is not None and str(value).strip() != "":
            return value

    if required:
        raise RuntimeError(
            f"Missing required environment variable. Define one of: {', '.join(names)}"
        )

    return default


def _get_env(name, default=None, required=False):
    value = os.getenv(name, default)
    if required and (value is None or str(value).strip() == ""):
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _get_bool_env(name, default=False):
    value = str(_get_env(name, str(default))).strip().lower()
    return value in {"1", "true", "yes", "on"}


ROOT_DIR = Path(__file__).resolve().parent
PLUGINS_CACHE_PATH = Path(
    _get_env("PLUGINS_CACHE_PATH", str(ROOT_DIR / "plugins_cache.json"))
).resolve()
WPSCAN_STATE_PATH = Path(
    _get_env("WPSCAN_STATE_PATH", str(ROOT_DIR / "wpscan_state.json"))
).resolve()

# Logging
LOG_LEVEL = _get_env("LOG_LEVEL", "INFO").upper()

# WPScan
API_KEY = _first_env("WPSCAN_API_KEY", "API_KEY")
BASE_URL = _first_env("WPSCAN_BASE_URL", "BASE_URL", default="https://wpscan.com/api/v3")
WPSCAN_TIMEOUT = float(_get_env("WPSCAN_TIMEOUT", "15"))
WPSCAN_RATE_LIMIT_SECONDS = float(_get_env("WPSCAN_RATE_LIMIT_SECONDS", "1"))
WPSCAN_DAILY_LIMIT = int(_get_env("WPSCAN_DAILY_LIMIT", "25"))

# WordPress.org
WORDPRESS_API_TIMEOUT = float(_get_env("WORDPRESS_API_TIMEOUT", "15"))
WORDPRESS_RATE_LIMIT_SECONDS = float(_get_env("WORDPRESS_RATE_LIMIT_SECONDS", "1"))

# Selenium scraper
SCRAPER_PAGE_DELAY_SECONDS = float(_get_env("SCRAPER_PAGE_DELAY_SECONDS", "1.5"))
SCRAPER_WAIT_TIMEOUT = int(_get_env("SCRAPER_WAIT_TIMEOUT", "10"))
FORCE_REFRESH_PLUGINS = _get_bool_env("FORCE_REFRESH_PLUGINS", False)
CHROME_BIN = _get_env("CHROME_BIN", "/usr/bin/chromium")
CHROMEDRIVER_PATH = _get_env("CHROMEDRIVER_PATH", "/usr/bin/chromedriver")

# Neo4j
NEO4J_URI = _first_env("NEO4J_URI", required=True)
NEO4J_USER = _first_env("NEO4J_USER", required=True)
NEO4J_PASSWORD = _first_env("NEO4J_PASSWORD", required=True)
