"""API clients with rate limiting and persisted WPScan daily quota state."""

from __future__ import annotations

import logging
import re
import time
from datetime import date

import requests
from bs4 import BeautifulSoup
from packaging import version as packaging_version

from settings import (
    API_KEY,
    BASE_URL,
    WORDPRESS_API_TIMEOUT,
    WORDPRESS_RATE_LIMIT_SECONDS,
    WPSCAN_DAILY_LIMIT,
    WPSCAN_RATE_LIMIT_SECONDS,
    WPSCAN_STATE_PATH,
    WPSCAN_TIMEOUT,
)
from state_store import load_json_file, save_json_file


LOGGER = logging.getLogger(__name__)


class WPScanQuotaExceeded(RuntimeError):
    """Raised when the persisted daily WPScan quota is exhausted."""


class WPScanAuthError(RuntimeError):
    """Raised when WPScan rejects the configured API credentials."""


class WPScanRequestError(RuntimeError):
    """Raised for non-authentication WPScan request failures."""


class RateLimitedSession:
    def __init__(self, min_interval_seconds, timeout):
        self.min_interval_seconds = max(float(min_interval_seconds), 0.0)
        self.timeout = timeout
        self._last_request_at = 0.0
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "security-checker/1.0 "
                    "(educational-use; contact-site-admin-before-heavy-use)"
                )
            }
        )

    def get(self, url, **kwargs):
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.min_interval_seconds:
            time.sleep(self.min_interval_seconds - elapsed)

        kwargs.setdefault("timeout", self.timeout)
        response = self.session.get(url, **kwargs)
        self._last_request_at = time.monotonic()
        return response


class WPScanQuotaManager:
    def __init__(self, state_path, daily_limit):
        self.state_path = state_path
        self.daily_limit = daily_limit
        self._state = self._load_state()

    def _default_state(self):
        return {
            "date": date.today().isoformat(),
            "daily_limit": self.daily_limit,
            "requests_made": 0,
        }

    def _load_state(self):
        state = load_json_file(self.state_path, self._default_state())
        today = date.today().isoformat()
        if state.get("date") != today:
            state = self._default_state()
            self._save_state(state)
        return state

    def _save_state(self, state):
        self._state = state
        save_json_file(self.state_path, state)

    def remaining(self):
        self._state = self._load_state()
        return max(self.daily_limit - int(self._state.get("requests_made", 0)), 0)

    def can_consume(self):
        return self.remaining() > 0

    def consume(self):
        state = self._load_state()
        requests_made = int(state.get("requests_made", 0))
        if requests_made >= self.daily_limit:
            raise WPScanQuotaExceeded(
                f"WPScan daily quota exhausted for {state['date']} "
                f"({requests_made}/{self.daily_limit})"
            )

        state["requests_made"] = requests_made + 1
        state["daily_limit"] = self.daily_limit
        self._save_state(state)
        return state["requests_made"]


def _normalize_wp_version(version):
    if version is None:
        return None

    normalized = str(version).strip()
    if not re.fullmatch(r"\d+(?:\.\d+){1,2}", normalized):
        return None
    return normalized


def _normalize_plugin_slug(plugin_slug):
    if plugin_slug is None:
        return None

    normalized = str(plugin_slug).strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", normalized):
        return None
    return normalized


class WPScanAPI:
    def __init__(self):
        self.base_url = BASE_URL.rstrip("/")
        self.api_key = API_KEY
        self.quota = WPScanQuotaManager(WPSCAN_STATE_PATH, WPSCAN_DAILY_LIMIT)
        self.session = RateLimitedSession(
            min_interval_seconds=WPSCAN_RATE_LIMIT_SECONDS,
            timeout=WPSCAN_TIMEOUT,
        )

    def _headers(self):
        if not self.api_key:
            raise RuntimeError(
                "WPSCAN_API_KEY is not configured. Export the environment variable first."
            )
        return {"Authorization": f"Token token={self.api_key}"}

    def get_wordpress_version(self, version):
        """
        Obtiene los detalles de una versión específica de WordPress desde la API de WPScan.
        """
        normalized_version = _normalize_wp_version(version)
        if not normalized_version:
            LOGGER.warning("Invalid WordPress version provided: %r", version)
            return None

        url = f"{self.base_url}/wordpresses/{normalized_version}"
        try:
            self.quota.consume()
            response = self.session.get(url, headers=self._headers())
            if response.status_code in {401, 403}:
                raise WPScanAuthError(
                    "WPScan rejected the configured API key with "
                    f"HTTP {response.status_code}"
                )
            response.raise_for_status()
        except WPScanAuthError:
            raise
        except requests.RequestException as exc:
            raise WPScanRequestError(
                f"Failed to retrieve WordPress version {normalized_version} from WPScan: {exc}"
            ) from exc

        return response.json()

    def get_plugin(self, plugin_slug):
        """
        Obtiene los detalles de un plugin específico desde la API de WPScan.
        """
        normalized_slug = _normalize_plugin_slug(plugin_slug)
        if not normalized_slug:
            LOGGER.warning("Invalid plugin slug provided: %r", plugin_slug)
            return None

        url = f"{self.base_url}/plugins/{normalized_slug}"
        try:
            self.quota.consume()
            response = self.session.get(url, headers=self._headers())
            if response.status_code == 404:
                return None
            if response.status_code in {401, 403}:
                raise WPScanAuthError(
                    "WPScan rejected the configured API key with "
                    f"HTTP {response.status_code}"
                )
            response.raise_for_status()
        except WPScanAuthError:
            raise
        except requests.RequestException as exc:
            raise WPScanRequestError(
                f"Failed to retrieve plugin {normalized_slug} from WPScan: {exc}"
            ) from exc

        return response.json()


class WordpressAPI:
    def __init__(self):
        self.base_url = "https://api.wordpress.org/plugins/info/1.2/"
        self.per_page = 250
        self.session = RateLimitedSession(
            min_interval_seconds=WORDPRESS_RATE_LIMIT_SECONDS,
            timeout=WORDPRESS_API_TIMEOUT,
        )

    def get_all_plugins(self):
        page = 1
        all_plugins = []
        campos = [
            "slug",
            "version",
            "author",
            "author_profile",
            "requires",
            "tested",
            "requires_php",
            "rating",
            "ratings",
            "num_ratings",
            "support_threads",
            "support_threads_resolved",
            "active_installs",
            "downloaded",
            "last_updated",
            "added",
            "homepage",
            "short_description",
            "description",
            "download_link",
            "tags",
            "donate_link",
            "icons",
        ]

        while True:
            LOGGER.info("Retrieving WordPress.org plugins page %s", page)
            params = {
                "action": "query_plugins",
                "request[page]": page,
                "request[per_page]": self.per_page,
            }
            for campo in campos:
                params[f"request[fields][{campo}]"] = True

            try:
                response = self.session.get(self.base_url, params=params)
                response.raise_for_status()
            except requests.RequestException as exc:
                LOGGER.error("Error retrieving plugins page %s: %s", page, exc)
                break

            data = response.json()
            if "plugins" not in data or not data["plugins"]:
                LOGGER.info("No more WordPress.org plugin pages available")
                break

            all_plugins.extend(data["plugins"])
            page += 1

        return all_plugins

    def get_all_versions(self):
        """
        Scrapea la página oficial de WordPress con el archivo histórico de versiones
        y devuelve una lista completa filtrada con versiones solo del tipo n.n.n.
        """
        url = "https://wordpress.org/download/releases/"
        try:
            response = self.session.get(url)
            response.raise_for_status()
        except requests.RequestException as exc:
            LOGGER.error("Error retrieving WordPress versions from %s: %s", url, exc)
            return []

        soup = BeautifulSoup(response.text, "html.parser")
        versions_set = set()

        sections = soup.select("div.wp-block-wporg-release-tables__section")

        for section in sections:
            rows = section.select("table tbody tr")
            for row in rows:
                version_cell = row.find("th", class_="wp-block-wporg-release-tables__cell-version")
                if version_cell:
                    version_text = version_cell.get_text(strip=True)
                    normalized_version = _normalize_wp_version(version_text)
                    if normalized_version and normalized_version.count(".") == 2:
                        versions_set.add(normalized_version)

        filtered_versions = list(versions_set)
        filtered_versions.sort(key=packaging_version.parse, reverse=True)

        LOGGER.info("Collected %s WordPress versions from wordpress.org", len(filtered_versions))
        return filtered_versions


wpscan = WPScanAPI()
wordpress = WordpressAPI()


if __name__ == "__main__":
    raise SystemExit(0)
