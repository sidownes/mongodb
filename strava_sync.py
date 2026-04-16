import os
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne

load_dotenv()

STRAVA_CLIENT_ID = os.environ["STRAVA_CLIENT_ID"]
STRAVA_CLIENT_SECRET = os.environ["STRAVA_CLIENT_SECRET"]
STRAVA_REFRESH_TOKEN = os.environ["STRAVA_REFRESH_TOKEN"]
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.environ.get("MONGO_DB", "strava")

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


def latest_start_epoch(collection) -> int | None:
    doc = collection.find_one(sort=[("start_date", -1)], projection=["start_date"])
    if not doc or "start_date" not in doc:
        return None
    dt = datetime.fromisoformat(doc["start_date"].replace("Z", "+00:00"))
    return int(dt.astimezone(timezone.utc).timestamp())


def sync():
    client = MongoClient(MONGO_URI)
    activities = client[MONGO_DB]["activities"]
    activities.create_index("id", unique=True)

    after = latest_start_epoch(activities)
    token = get_access_token()

    ops, total = [], 0
    for activity in fetch_activities(token, after=after):
        ops.append(UpdateOne({"id": activity["id"]}, {"$set": activity}, upsert=True))
        if len(ops) >= 100:
            activities.bulk_write(ops, ordered=False)
            total += len(ops)
            ops = []
    if ops:
        activities.bulk_write(ops, ordered=False)
        total += len(ops)

    print(f"Upserted {total} activities into {MONGO_DB}.activities")


if __name__ == "__main__":
    sync()
