# Security Checker

Security Checker is a final-degree-project style security toolchain for WordPress environments. It combines a Python backend, a Neo4j graph database and a WordPress admin plugin to collect vulnerability intelligence and display it in a way that helps administrators review WordPress core and plugin exposure.

## Problem It Solves

WordPress administrators often lack a simple way to correlate:

- installed plugins
- WordPress core version
- known vulnerabilities
- upgrade compatibility impact

This project addresses that by:

- collecting vulnerability and plugin metadata from WPScan and WordPress.org
- storing relationships in Neo4j
- exposing an admin-facing WordPress plugin with compatibility and vulnerability views

## Architecture

The project has three main layers:

1. Python backend
   - `db/wpscan_api.py`: WPScan and WordPress.org API access with rate limiting and timeouts
   - `db/wpscan_scraper.py`: controlled Selenium scraping for plugin slugs
   - `db/populate_db.py`: ingestion and Neo4j population

2. Neo4j
   - stores `WordPressVersion`, `Plugin` and `Vulnerability` nodes
   - stores compatibility and vulnerability relationships

3. WordPress plugin
   - `SecurityCheck/`
   - reads Neo4j data and renders admin views for security review

## Repository Layout

```text
.
├── db/
│   ├── database.py
│   ├── populate_db.py
│   ├── settings.py
│   ├── test_scrapers.py
│   ├── wpscan_api.py
│   └── wpscan_scraper.py
├── SecurityCheck/
│   ├── SecurityChecker.php
│   └── src/
├── setup.sh
├── docker-compose.yml
├── .env.example
└── requirements.txt
```

## Technologies

- Python 3
- Selenium
- Requests
- BeautifulSoup
- Neo4j
- PHP 7.4+
- WordPress
- Composer
- Docker Compose (optional)

## Requirements

Minimum local requirements:

- Python 3.10+ recommended
- PHP 7.4+ for the plugin
- Composer
- Neo4j with Bolt enabled
- A WordPress installation
- A valid WPScan API key

Optional:

- Docker and Docker Compose for a containerized setup

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/your-user/security-checker.git
cd security-checker
```

### 2. Create your environment file

```bash
cp .env.example .env
```

Edit `.env` and set at least:

```env
API_KEY=your_wpscan_api_key_here
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=change_this_password
```

Notes:

- The Python backend accepts `API_KEY` and `NEO4J_*`.
- The WordPress plugin accepts `NEO4J_*` and also `SECURITY_CHECKER_NEO4J_*`.
- If your WordPress runtime does not inherit shell variables, define them explicitly in the web server runtime or in Docker Compose.

### 3. Run the setup script

```bash
chmod +x setup.sh
./setup.sh
```

What `setup.sh` does:

- creates a local Python virtual environment in `.venv`
- installs Python requirements
- validates Python syntax
- installs Composer dependencies if Composer is available
- validates PHP syntax
- attempts to populate Neo4j if required environment variables are present and Neo4j is reachable
- prints the WordPress activation steps

## Manual Local Setup

If you prefer to run things manually:

### Python backend

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run validation:

```bash
python -m py_compile db/settings.py db/database.py db/wpscan_api.py db/wpscan_scraper.py db/populate_db.py db/test_scrapers.py
```

Populate Neo4j:

```bash
cd db
python populate_db.py
```

### Neo4j

You need a running Neo4j instance with Bolt enabled.

Example local connection:

```env
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
```

### WordPress plugin

Copy the plugin folder into your WordPress installation:

```bash
cp -R SecurityCheck /path/to/wordpress/wp-content/plugins/
```

Then:

1. open WordPress admin
2. go to `Plugins`
3. activate `Security Checker`
4. open the `Security Checker` menu entry

## WordPress Configuration

The plugin needs access to Neo4j credentials.

Supported variables:

- `NEO4J_URI`
- `NEO4J_USER`
- `NEO4J_PASSWORD`

Optional plugin-specific overrides:

- `SECURITY_CHECKER_NEO4J_URI`
- `SECURITY_CHECKER_NEO4J_HOST`
- `SECURITY_CHECKER_NEO4J_PORT`
- `SECURITY_CHECKER_NEO4J_USER`
- `SECURITY_CHECKER_NEO4J_PASSWORD`

If you run WordPress locally with Apache or PHP-FPM, make sure those variables are visible to PHP. In Docker Compose this is already wired for you.

## Full Usage Flow

Expected end-to-end flow:

1. configure `.env`
2. start Neo4j
3. run `./setup.sh`
4. verify that `db/populate_db.py` completes without configuration errors
5. install and activate the WordPress plugin
6. open the plugin admin page
7. navigate across all views:
   - `home`
   - `plugins_list`
   - `vulnerable_plugins`
   - `vulnerabilities`
   - `plugin_view`
   - `update_comparison`

## Example Usage

Typical local run:

```bash
cp .env.example .env
chmod +x setup.sh
./setup.sh
```

Then in WordPress:

1. activate `Security Checker`
2. open the plugin menu
3. review vulnerability counts and compatibility results
4. inspect individual plugins and upgrade impact

## Docker Compose Option

This repository also includes a basic `docker-compose.yml` for a reproducible environment with:

- Neo4j
- MariaDB
- WordPress
- a Python backend utility container

Start services:

```bash
docker compose up -d
```

Then:

1. open WordPress at `http://localhost:8080`
2. complete the WordPress installation
3. activate the mounted plugin `SecurityCheck`
4. enter the Python container to populate data:

```bash
docker compose exec python-backend bash
cd db
python populate_db.py
```

Neo4j will be available at:

- Browser: `http://localhost:7474`
- Bolt: `bolt://localhost:7687`

## Validation Performed

The current repository was validated with:

- Python syntax compilation for all backend files
- PHP lint for the plugin entrypoint, connector, helpers and all views
- security review for hardcoded credentials, sanitized `$_GET` handling and deployment readiness

Limits of local validation:

- No live WPScan API requests were executed during packaging
- No live Neo4j population run was executed unless your local environment is configured
- No browser-driven WordPress UI run was executed inside this packaging session

The code and deployment assets are prepared so those runtime steps can be performed from a clean checkout with documented configuration only.

## Legal Notice

This project is intended for authorized administrative, educational and research use only.

You are responsible for:

- complying with WPScan and WordPress.org terms of service
- respecting rate limits and acceptable-use rules
- using the tool only in environments you are authorized to assess

## Disclaimer

This project is provided for informational and defensive purposes. It does not guarantee complete vulnerability detection, remediation, legal compliance or production security hardening.

Always validate results independently before making operational or security decisions.

## Data Sources Warning

This project uses external data sources and public endpoints, including:

- WPScan API
- WordPress.org plugin metadata
- WPScan public website content

These sources may change, rate-limit requests, deny access or alter their schema without notice. Treat ingested data as third-party intelligence, not as an absolute source of truth.

## Security Notes

- No credentials should be committed to the repository.
- Use environment variables and keep `.env` out of version control.
- Restrict Neo4j exposure to trusted hosts only.
- The WordPress plugin is intended for admin-only usage.
