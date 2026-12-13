#!/usr/bin/env python3

import json
import os
import re
import shutil
import sys
import urllib.request
import urllib.error

from datetime import datetime, timedelta, timezone
from pathlib import Path


# ============================================================
# Configuration
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

SPRITE_DIR = ROOT / "assets" / "kisara"
OUTPUT_IMAGE = SPRITE_DIR / "current.jpg"
README = ROOT / "README.md"

START_MARKER = "<!-- KISARA-MOOD:START -->"
END_MARKER = "<!-- KISARA-MOOD:END -->"

START_PATTERN = re.compile(
    r"\\?<!--\s*KISARA-MOOD\\?:START\s*-->"
)

END_PATTERN = re.compile(
    r"\\?<!--\s*KISARA-MOOD\\?:END\s*-->"
)


# ============================================================
# GitHub GraphQL API
# ============================================================

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


# ============================================================
# Error handling
# ============================================================

def fail(message):
    print(f"::error::{message}")
    sys.exit(1)


# ============================================================
# Fetch GitHub contributions
# ============================================================

def fetch_contributions(token, username):

    today = datetime.now(timezone.utc).date()
    first_day = today - timedelta(days=6)

    variables = {
        "login": username,
        "from": f"{first_day.isoformat()}T00:00:00Z",
        "to": f"{today.isoformat()}T23:59:59Z",
    }

    payload = json.dumps({
        "query": QUERY,
        "variables": variables,
    }).encode()

    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "User-Agent": "kisara-github-mood",
        },
        method="POST",
    )

    try:

        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode())

    except urllib.error.HTTPError as exc:

        detail = exc.read().decode(errors="replace")

        fail(
            f"GitHub API returned HTTP {exc.code}: {detail}"
        )

    except Exception as exc:

        fail(f"Could not contact GitHub API: {exc}")

    if result.get("errors"):
        fail(f"GitHub GraphQL error: {result['errors']}")

    try:

        collection = result["data"]["user"]["contributionsCollection"]

        weeks = collection["contributionCalendar"]["weeks"]

        contributions = sum(
            day["contributionCount"]
            for week in weeks
            for day in week["contributionDays"]
            if first_day.isoformat()
            <= day["date"]
            <= today.isoformat()
        )

    except (KeyError, TypeError):

        fail("Unexpected GitHub contribution response.")

    return contributions, collection


# ============================================================
# Determine Kisara's mood
# ============================================================

def get_mood(count):

    if count == 0:
        return "sad"

    elif count <= 2:
        return "pout"

    elif count <= 5:
        return "neutral"

    elif count <= 10:
        return "happy"

    else:
        return "smug"


# ============================================================
# Validate and update README
# ============================================================

def update_readme(mood, count):

    if not README.exists():
        fail(f"README.md not found: {README}")

    old = README.read_text(encoding="utf-8")

    starts = list(START_PATTERN.finditer(old))
    ends = list(END_PATTERN.finditer(old))

    # Validate markers before changing anything.

    if len(starts) != 1 or len(ends) != 1:

        print("::error::Could not uniquely locate Kisara markers.")

        print(f"README location: {README}")
        print(f"START markers found: {len(starts)}")
        print(f"END markers found: {len(ends)}")

        print("\nDetected Kisara marker lines:")

        for number, line in enumerate(old.splitlines(), 1):

            if "KISARA-MOOD" in line:
                print(f"Line {number}: {line!r}")

        fail("Please check the Kisara markers in README.md.")

    start = starts[0]
    end = ends[0]

    if start.end() > end.start():
        fail("Kisara START marker appears after END marker.")

    block = f"""\
{START_MARKER}
<p align="center">
  <img src="assets/kisara/current.jpg" width="420" alt="Kisara's current mood">
</p>
<p align="center">
  <b>kisara is feeling {mood}.</b>
  <br>
  <sub>{count} contributions in the last 7 days ♡</sub>
</p>
{END_MARKER}"""

    new = (
        old[:start.start()]
        + block
        + old[end.end():]
    )

    return new


# ============================================================
# Main
# ============================================================

def main():

    print("Kisara is waking up...")

    token = os.environ.get("GH_ACTIVITY_TOKEN", "").strip()
    username = os.environ.get("GH_USERNAME", "").strip()

    if not token:
        fail("Missing GH_ACTIVITY_TOKEN secret.")

    if not username:
        fail("Missing GH_USERNAME repository variable.")

    # Fetch activity.

    print(f"Checking GitHub activity for @{username}...")

    count, collection = fetch_contributions(token, username)

    mood = get_mood(count)

    print(f"Contributions: {count}")
    print(f"Kisara's mood: {mood}")

    # Verify the selected original image exists.

    source = SPRITE_DIR / f"{mood}.jpg"

    if not source.is_file():
        fail(f"Missing sprite: {source.relative_to(ROOT)}")

    # Validate README and prepare its updated contents first.

    print("Validating README markers...")

    updated_readme = update_readme(mood, count)

    # Copy original JPG without decoding or recompression.

    print("Updating Kisara's image...")

    SPRITE_DIR.mkdir(parents=True, exist_ok=True)

    shutil.copyfile(source, OUTPUT_IMAGE)

    # Write updated README.

    README.write_text(updated_readme, encoding="utf-8")

    print("README updated successfully.")

    print("--------------------------------")
    print(f"Kisara is feeling {mood}!")
    print(f"Activity: {count} contributions / 7 days")
    print("Update completed successfully.")
    print("--------------------------------")


if __name__ == "__main__":
    main()
