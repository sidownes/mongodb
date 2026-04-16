import json
import os
import sqlite3
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

load_dotenv()

STRAVA_CLIENT_ID = os.environ["STRAVA_CLIENT_ID"]
STRAVA_CLIENT_SECRET = os.environ["STRAVA_CLIENT_SECRET"]
STRAVA_REFRESH_TOKEN = os.environ["STRAVA_REFRESH_TOKEN"]
DB_PATH = os.environ.get("DB_PATH", "strava.db")

STRAVA_TOKEN_URL = "https://www.strava.com/api/v3/oauth/token"
STRAVA_ACTIVITIES_URL = "https://www.strava.com/api/v3/athlete/activities"


def get_access_token() -> str:
    resp = requests.post(
        STRAVA_TOKEN_URL,
        data={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET,
            "grant_type": "refresh_token",
            "refresh_token": STRAVA_REFRESH_TOKEN,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_activities(access_token: str, after: int | None = None):
    headers = {"Authorization": f"Bearer {access_token}"}
    page = 1
    while True:
        params = {"per_page": 100, "page": page}
        if after is not None:
            params["after"] = after
        resp = requests.get(
            STRAVA_ACTIVITIES_URL, headers=headers, params=params, timeout=30
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            return
        yield from batch
        page += 1
        time.sleep(0.2)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS activities (
            id INTEGER PRIMARY KEY,
            name TEXT,
            type TEXT,
            start_date TEXT,
            distance REAL,
            moving_time INTEGER,
            elapsed_time INTEGER,
            total_elevation_gain REAL,
            average_speed REAL,
            raw TEXT
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_start_date ON activities(start_date)")
    conn.commit()


def latest_start_epoch(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT MAX(start_date) FROM activities").fetchone()
    if not row or not row[0]:
        return None
    dt = datetime.fromisoformat(row[0].replace("Z", "+00:00"))
    return int(dt.astimezone(timezone.utc).timestamp())


def upsert(conn: sqlite3.Connection, activity: dict) -> None:
    conn.execute(
        """
        INSERT INTO activities (id, name, type, start_date, distance, moving_time,
                                elapsed_time, total_elevation_gain, average_speed, raw)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name=excluded.name, type=excluded.type, start_date=excluded.start_date,
            distance=excluded.distance, moving_time=excluded.moving_time,
            elapsed_time=excluded.elapsed_time,
            total_elevation_gain=excluded.total_elevation_gain,
            average_speed=excluded.average_speed, raw=excluded.raw
        """,
        (
            activity["id"],
            activity.get("name"),
            activity.get("type"),
            activity.get("start_date"),
            activity.get("distance"),
            activity.get("moving_time"),
            activity.get("elapsed_time"),
            activity.get("total_elevation_gain"),
            activity.get("average_speed"),
            json.dumps(activity),
        ),
    )


def sync():
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    after = latest_start_epoch(conn)
    token = get_access_token()

    total = 0
    for activity in fetch_activities(token, after=after):
        upsert(conn, activity)
        total += 1
        if total % 100 == 0:
            conn.commit()
    conn.commit()
    conn.close()

    print(f"Upserted {total} activities into {DB_PATH}")


if __name__ == "__main__":
    sync()
