import json
from pathlib import Path

PROFILE_PATH = Path("storage/profile.json")


def get_profile():
    if not PROFILE_PATH.exists():
        return {}
    with open(PROFILE_PATH, "r", encoding="utf-8") as file:
        return json.load(file)
