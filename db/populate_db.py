"""Incremental population pipeline for Neo4j with persistent state."""

from __future__ import annotations

import logging
import re

from database import neo4j_conn
from settings import LOG_LEVEL
from wpscan_api import WPScanAuthError, WPScanQuotaExceeded, WPScanRequestError, wordpress, wpscan
from wpscan_scraper import extract_plugins


VALID_VERSION_PATTERN = re.compile(r"^\d+(?:\.\d+){1,2}$")
VALID_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
LOGGER = logging.getLogger(__name__)


def normalize_version(value):
    if value is None:
        return None

    normalized = str(value).strip()
    if not VALID_VERSION_PATTERN.fullmatch(normalized):
        return None
    if normalized.count(".") == 1:
        return f"{normalized}.0"
    return normalized


def normalize_slug(value):
    if value is None:
        return None

    normalized = str(value).strip().lower()
    if not VALID_SLUG_PATTERN.fullmatch(normalized):
        return None
    return normalized


def insert_wordpress_version(version, release_date, changelog_url, status):
    normalized_version = normalize_version(version)
    if not normalized_version:
        return

    query = """
    MERGE (wp:WordPressVersion {version: $version})
    SET wp.release_date = $release_date,
        wp.changelog_url = $changelog_url,
        wp.status = $status
    """
    neo4j_conn.query(
        query,
        {
            "version": normalized_version,
            "release_date": release_date,
            "changelog_url": changelog_url,
            "status": status,
        },
    )


def insert_plugin(
    slug,
    name,
    version,
    author,
    last_updated_wp,
    rating,
    num_ratings,
    downloaded,
    active_installs,
    homepage,
    short_description,
    latest_version_wpscan=None,
    last_updated_wpscan=None,
    popular_wpscan=None,
):
    normalized_slug = normalize_slug(slug)
    if not normalized_slug:
        return

    normalized_version = normalize_version(version) if version else None

    query = """
    MERGE (p:Plugin {slug: $slug})
    SET p.name = COALESCE($name, p.name),
        p.version = COALESCE($version, p.version),
        p.author = COALESCE($author, p.author),
        p.last_updated_wp = COALESCE($last_updated_wp, p.last_updated_wp),
        p.rating = COALESCE($rating, p.rating),
        p.num_ratings = COALESCE($num_ratings, p.num_ratings),
        p.downloaded = COALESCE($downloaded, p.downloaded),
        p.active_installs = COALESCE($active_installs, p.active_installs),
        p.homepage = COALESCE($homepage, p.homepage),
        p.short_description = COALESCE($short_description, p.short_description),
        p.latest_version_wpscan = COALESCE($latest_version_wpscan, p.latest_version_wpscan),
        p.last_updated_wpscan = COALESCE($last_updated_wpscan, p.last_updated_wpscan),
        p.popular_wpscan = COALESCE($popular_wpscan, p.popular_wpscan)
    """

    params = {
        "slug": normalized_slug,
        "name": name,
        "version": normalized_version,
        "author": author,
        "last_updated_wp": last_updated_wp,
        "rating": rating,
        "num_ratings": num_ratings,
        "downloaded": downloaded,
        "active_installs": active_installs,
        "homepage": homepage,
        "short_description": short_description,
        "latest_version_wpscan": normalize_version(latest_version_wpscan)
        if latest_version_wpscan
        else None,
        "last_updated_wpscan": last_updated_wpscan,
        "popular_wpscan": popular_wpscan,
    }

    neo4j_conn.query(query, params)


def insert_plugin_relationships(plugin_slug, vulnerabilities):
    normalized_slug = normalize_slug(plugin_slug)
    if not normalized_slug:
        return

    for vulnerability in vulnerabilities:
        vulnerability_id = vulnerability.get("id")
        if not vulnerability_id:
            continue

        query = """
        MATCH (p:Plugin {slug: $plugin_slug}), (v:Vulnerability {id: $v_id})
        MERGE (p)-[:HAS_VULNERABILITY]->(v)
        """
        neo4j_conn.query(query, {"plugin_slug": normalized_slug, "v_id": vulnerability_id})


def version_to_int(version):
    """
    Convierte una cadena de versión en un entero usando la fórmula:
      entero = major * 10000 + minor * 100 + patch.
    Si algún componente no es numérico, se toma como 0.
    """
    normalized = normalize_version(version)
    if not normalized:
        return 0

    parts = normalized.split(".")

    def safe_int(value):
        try:
            return int(value)
        except ValueError:
            return 0

    major = safe_int(parts[0])
    minor = safe_int(parts[1])
    patch = safe_int(parts[2])
    return major * 10000 + minor * 100 + patch


def extraer_rango_compatibilidad(plugin):
    """
    A partir de los atributos 'requires' y 'tested' del plugin,
    devuelve una tupla (requires_full, tested_full) en formato x.y.z.
    """
    requires_full = normalize_version(plugin.get("requires"))
    tested_full = normalize_version(plugin.get("tested"))
    return requires_full, tested_full


def sync_wordpress_plugins():
    if is_stage_completed("wordpress_plugins_catalog_sync"):
        LOGGER.info("WordPress.org plugin catalog already synced; skipping")
        return

    plugins = wordpress.get_all_plugins()
    synced = 0

    for plugin in plugins:
        slug = normalize_slug(plugin.get("slug"))
        if not slug:
            continue

        insert_plugin(
            slug=slug,
            name=plugin.get("name"),
            version=plugin.get("version"),
            author=plugin.get("author"),
            last_updated_wp=plugin.get("last_updated"),
            rating=plugin.get("rating"),
            num_ratings=plugin.get("num_ratings"),
            downloaded=plugin.get("downloaded"),
            active_installs=plugin.get("active_installs"),
            homepage=plugin.get("homepage"),
            short_description=plugin.get("short_description"),
        )

        requires_full, tested_full = extraer_rango_compatibilidad(plugin)

        if requires_full is None and tested_full is None:
            lower_int = 0
            upper_int = 999999
        elif requires_full and tested_full:
            lower_int = version_to_int(requires_full)
            upper_int = version_to_int(tested_full)
        elif requires_full and not tested_full:
            lower_int = version_to_int(requires_full)
            upper_int = 999999
        elif not requires_full and tested_full:
            lower_int = 0
            upper_int = version_to_int(tested_full)
        else:
            lower_int = 0
            upper_int = 999999

        update_query = """
            MATCH (p:Plugin {slug: $slug})
            MATCH (wp:WordPressVersion)
            WITH p, wp,
              (toInteger(split(wp.version, '.')[0]) * 10000 +
               toInteger(split(wp.version, '.')[1]) * 100 +
               toInteger(split(wp.version, '.')[2])) AS wp_int
            WHERE wp_int >= $lower_int AND wp_int <= $upper_int
            MERGE (p)-[r:IS_COMPATIBLE]->(wp)
            SET r.compatible = true
        """
        neo4j_conn.query(
            update_query,
            {
                "slug": slug,
                "lower_int": lower_int,
                "upper_int": upper_int,
            },
        )
        synced += 1

    mark_stage_completed("wordpress_plugins_catalog_sync")
    LOGGER.info("Synced %s plugins from WordPress.org", synced)


def insert_vulnerability(vulnerability):
    vulnerability_id = vulnerability.get("id", "unknown")
    query = """
    MERGE (v:Vulnerability {id: $id})
    SET v.title = $title
    """

    params = {
        "id": vulnerability_id,
        "title": vulnerability.get("title", "No title available"),
        "created_at": vulnerability.get("created_at"),
        "updated_at": vulnerability.get("updated_at"),
        "published_date": vulnerability.get("published_date"),
        "description": vulnerability.get("description"),
        "vuln_type": vulnerability.get("vuln_type"),
        "url": vulnerability.get("references", {}).get("url"),
        "cve": vulnerability.get("references", {}).get("cve"),
        "score": vulnerability.get("cvss", {}).get("score")
        if vulnerability.get("cvss")
        else None,
        "cvss_score": vulnerability.get("cvss", {}).get("score")
        if vulnerability.get("cvss")
        else None,
        "vector": vulnerability.get("cvss", {}).get("vector")
        if vulnerability.get("cvss")
        else None,
        "severity": vulnerability.get("cvss", {}).get("severity")
        if vulnerability.get("cvss")
        else None,
        "verified": vulnerability.get("verified"),
        "fixed_in": normalize_version(vulnerability.get("fixed_in"))
        if vulnerability.get("fixed_in")
        else None,
        "introduced_in": normalize_version(vulnerability.get("introduced_in"))
        if vulnerability.get("introduced_in")
        else None,
        "closed_reason": vulnerability.get("closed", {}).get("closed_reason"),
    }
    params = {key: value for key, value in params.items() if value is not None}

    if params:
        query += "\nSET " + ",\n    ".join(
            [f"v.{key} = ${key}" for key in params.keys() if key not in ["id", "title"]]
        )

    neo4j_conn.query(query, params)


def insert_relationships(version, vulnerabilities):
    normalized_version = normalize_version(version)
    if not normalized_version:
        return

    for vulnerability in vulnerabilities:
        vulnerability_id = vulnerability.get("id")
        if not vulnerability_id:
            continue

        query = """
        MATCH (wp:WordPressVersion {version: $version}), (v:Vulnerability {id: $v_id})
        MERGE (wp)-[:HAS_VULNERABILITY]->(v)
        """
        neo4j_conn.query(
            query,
            {
                "version": normalized_version,
                "v_id": vulnerability_id,
            },
        )


def populate_wordpress(version):
    normalized_version = normalize_version(version)
    if not normalized_version:
        LOGGER.warning("Discarded invalid WordPress version %r", version)
        return

    data = wpscan.get_wordpress_version(normalized_version)
    if data:
        for wp_version, details in data.items():
            insert_wordpress_version(
                wp_version,
                details.get("release_date"),
                details.get("changelog_url"),
                details.get("status"),
            )
            vulnerabilities = details.get("vulnerabilities", [])
            for vulnerability in vulnerabilities:
                insert_vulnerability(vulnerability)
            insert_relationships(wp_version, vulnerabilities)
        neo4j_conn.query(
            """
            MATCH (wp:WordPressVersion {version: $version})
            SET wp.wpscan_checked = true
            """,
            {"version": normalized_version},
        )
        LOGGER.info("Inserted WordPress version %s into Neo4j", normalized_version)
    else:
        LOGGER.warning("WPScan returned no data for WordPress version %s", normalized_version)


def populate_plugin(plugin_slug):
    normalized_slug = normalize_slug(plugin_slug)
    if not normalized_slug:
        LOGGER.warning("Discarded invalid plugin slug %r", plugin_slug)
        return

    data = wpscan.get_plugin(normalized_slug)

    if not data or normalized_slug not in data:
        neo4j_conn.query(
            """
            MATCH (p:Plugin {slug: $slug})
            SET p.wpscan_checked = true,
                p.wpscan_found = false
            """,
            {"slug": normalized_slug},
        )
        LOGGER.info("Plugin %s was not found in WPScan and was marked as checked", normalized_slug)
        return

    details = data[normalized_slug]

    insert_plugin(
        slug=normalized_slug,
        name=None,
        version=None,
        author=None,
        last_updated_wp=None,
        rating=None,
        num_ratings=None,
        downloaded=None,
        active_installs=None,
        homepage=None,
        short_description=None,
        latest_version_wpscan=details.get("latest_version"),
        last_updated_wpscan=details.get("last_updated"),
        popular_wpscan=details.get("popular"),
    )

    vulnerabilities = details.get("vulnerabilities", [])
    for vulnerability in vulnerabilities:
        insert_vulnerability(vulnerability)
    insert_plugin_relationships(normalized_slug, vulnerabilities)
    neo4j_conn.query(
        """
        MATCH (p:Plugin {slug: $slug})
        SET p.wpscan_checked = true,
            p.wpscan_found = true
        """,
        {"slug": normalized_slug},
    )
    LOGGER.info("Plugin %s synced from WPScan", normalized_slug)


def ensure_constraints():
    neo4j_conn.query(
        "CREATE CONSTRAINT plugin_slug_unique IF NOT EXISTS FOR (p:Plugin) REQUIRE p.slug IS UNIQUE"
    )
    neo4j_conn.query(
        "CREATE CONSTRAINT wordpress_version_unique IF NOT EXISTS FOR (wp:WordPressVersion) REQUIRE wp.version IS UNIQUE"
    )
    neo4j_conn.query(
        "CREATE CONSTRAINT vulnerability_id_unique IF NOT EXISTS FOR (v:Vulnerability) REQUIRE v.id IS UNIQUE"
    )


def is_stage_completed(stage_name):
    rows = neo4j_conn.fetch_query(
        """
        MERGE (s:SystemState {name: $name})
        ON CREATE SET s.completed = false
        RETURN s.completed AS completed
        """,
        {"name": stage_name},
    )
    return bool(rows and rows[0].get("completed"))


def mark_stage_completed(stage_name):
    neo4j_conn.query(
        """
        MERGE (s:SystemState {name: $name})
        SET s.completed = true,
            s.completed_at = datetime()
        """,
        {"name": stage_name},
    )


def sync_wordpress_versions():
    if is_stage_completed("wordpress_versions_sync"):
        LOGGER.info("WordPress version catalog already synced; skipping")
        return

    versions = wordpress.get_all_versions()
    synced = 0

    for version in versions:
        normalized_version = normalize_version(version)
        if not normalized_version:
            continue
        insert_wordpress_version(normalized_version, None, None, None)
        synced += 1

    mark_stage_completed("wordpress_versions_sync")
    LOGGER.info("Synced %s WordPress versions from wordpress.org", synced)


def sync_scraped_plugins():
    plugins = extract_plugins()
    synced = 0

    for plugin_slug in plugins:
        normalized_slug = normalize_slug(plugin_slug)
        if not normalized_slug:
            continue
        neo4j_conn.query(
            """
            MERGE (p:Plugin {slug: $slug})
            ON CREATE SET p.wpscan_checked = NULL
            """,
            {"slug": normalized_slug},
        )
        synced += 1

    LOGGER.info("Ensured %s scraped plugins exist in Neo4j", synced)


def get_pending_plugin_slugs(limit):
    rows = neo4j_conn.fetch_query(
        """
        MATCH (p:Plugin)
        WHERE p.wpscan_checked IS NULL
        RETURN p.slug AS slug
        ORDER BY p.slug
        LIMIT $limit
        """,
        {"limit": int(limit)},
    )
    return [row["slug"] for row in rows if row.get("slug")]


def process_pending_plugins():
    remaining_quota = wpscan.quota.remaining()
    if remaining_quota <= 0:
        LOGGER.info("WPScan quota exhausted for today; nothing to process")
        return

    pending_plugins = get_pending_plugin_slugs(remaining_quota)
    if not pending_plugins:
        LOGGER.info("No pending plugins remain for WPScan processing")
        return

    LOGGER.info(
        "Processing %s pending plugins with %s remaining WPScan requests",
        len(pending_plugins),
        remaining_quota,
    )
    for plugin_slug in pending_plugins:
        try:
            populate_plugin(plugin_slug)
        except WPScanAuthError as exc:
            LOGGER.error("%s", exc)
            LOGGER.error("Stopping WPScan processing until a valid API key is configured")
            break
        except WPScanQuotaExceeded as exc:
            LOGGER.info("%s", exc)
            break
        except WPScanRequestError as exc:
            LOGGER.error("%s", exc)


def configure_logging():
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


if __name__ == "__main__":
    configure_logging()
    ensure_constraints()
    sync_scraped_plugins()
    sync_wordpress_versions()
    sync_wordpress_plugins()
    process_pending_plugins()
