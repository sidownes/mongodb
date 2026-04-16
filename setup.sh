#!/usr/bin/env bash
set -euo pipefail

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env — edit it now and fill in STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET,"
  echo "then re-run: ./setup.sh"
  exit 0
fi

if ! grep -q '^STRAVA_CLIENT_ID=.\+' .env; then
  echo "Please fill in STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET in .env, then re-run."
  exit 1
fi

if ! grep -q '^STRAVA_REFRESH_TOKEN=.\+' .env; then
  python strava_auth.py
fi

python strava_sync.py
