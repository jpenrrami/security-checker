#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${ROOT_DIR}/.venv"
PYTHON_BIN="${PYTHON_BIN:-python3}"
ENV_FILE="${ROOT_DIR}/.env"

log() {
  printf '[setup] %s\n' "$1"
}

warn() {
  printf '[setup][warn] %s\n' "$1"
}

die() {
  printf '[setup][error] %s\n' "$1" >&2
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "Missing required command: $1"
}

load_env_file() {
  if [[ -f "${ENV_FILE}" ]]; then
    log "Loading environment from .env"
    set -a
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
    set +a
  else
    warn "No .env file found. Copy .env.example to .env and fill the required values."
  fi
}

validate_required_env() {
  local missing=0
  for key in API_KEY NEO4J_URI NEO4J_USER NEO4J_PASSWORD; do
    if [[ -z "${!key:-}" ]]; then
      warn "Environment variable ${key} is not set"
      missing=1
    fi
  done

  if [[ "${missing}" -ne 0 ]]; then
    warn "Backend population will be skipped until required variables are configured."
    return 1
  fi

  return 0
}

create_venv() {
  require_cmd "${PYTHON_BIN}"
  if [[ ! -d "${VENV_DIR}" ]]; then
    log "Creating Python virtual environment in ${VENV_DIR}"
    "${PYTHON_BIN}" -m venv "${VENV_DIR}"
  fi

  # shellcheck disable=SC1091
  source "${VENV_DIR}/bin/activate"
  python -m pip install --upgrade pip
  pip install -r "${ROOT_DIR}/requirements.txt"
}

validate_python_code() {
  log "Validating Python syntax"
  python -m py_compile \
    "${ROOT_DIR}/db/settings.py" \
    "${ROOT_DIR}/db/database.py" \
    "${ROOT_DIR}/db/wpscan_api.py" \
    "${ROOT_DIR}/db/wpscan_scraper.py" \
    "${ROOT_DIR}/db/populate_db.py" \
    "${ROOT_DIR}/db/test_scrapers.py"
}

install_php_dependencies() {
  if command -v composer >/dev/null 2>&1; then
    log "Installing PHP dependencies with Composer"
    composer install --no-interaction --working-dir="${ROOT_DIR}/SecurityCheck"
  else
    warn "Composer not found. If SecurityCheck/vendor is absent, install Composer and run: composer install --working-dir=SecurityCheck"
  fi
}

validate_php_code() {
  require_cmd php
  log "Validating PHP syntax"
  php -l "${ROOT_DIR}/SecurityCheck/SecurityChecker.php" >/dev/null
  php -l "${ROOT_DIR}/SecurityCheck/src/Neo4jConnector.php" >/dev/null
  php -l "${ROOT_DIR}/SecurityCheck/src/functions.php" >/dev/null
  for view in "${ROOT_DIR}"/SecurityCheck/src/views/*.php; do
    php -l "${view}" >/dev/null
  done
}

check_neo4j_reachability() {
  if [[ -z "${NEO4J_URI:-}" ]]; then
    return 1
  fi

  python - <<'PY'
import os
from urllib.parse import urlparse
import socket

uri = os.environ.get("NEO4J_URI", "")
parsed = urlparse(uri)
host = parsed.hostname or "127.0.0.1"
port = parsed.port or 7687
sock = socket.socket()
sock.settimeout(3)
try:
    sock.connect((host, port))
except OSError:
    raise SystemExit(1)
finally:
    sock.close()
PY
}

populate_database() {
  log "Running database population script"
  (cd "${ROOT_DIR}/db" && python populate_db.py)
}

print_next_steps() {
  cat <<'EOF'

Next steps for WordPress:
1. Copy the plugin directory `SecurityCheck/` into `wp-content/plugins/`.
2. Ensure the WordPress PHP runtime has access to the Neo4j environment variables:
   - NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD
   or
   - SECURITY_CHECKER_NEO4J_URI
3. Activate the plugin "Security Checker" from the WordPress admin panel.
4. Open the Security Checker admin page and validate the views:
   - home
   - plugins_list
   - vulnerable_plugins
   - vulnerabilities
   - plugin_view
   - update_comparison

If Neo4j is not running yet:
- Local install: start Neo4j manually and ensure Bolt is reachable on the host/port in NEO4J_URI.
- Docker: use `docker compose up -d neo4j`.
EOF
}

main() {
  require_cmd bash
  load_env_file
  create_venv
  validate_python_code
  install_php_dependencies
  validate_php_code

  if validate_required_env; then
    if check_neo4j_reachability; then
      populate_database
    else
      warn "Neo4j is not reachable from this machine. Skipping population."
    fi
  fi

  print_next_steps
}

main "$@"
