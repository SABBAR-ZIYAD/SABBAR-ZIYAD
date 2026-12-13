"""Add the account owner's private and current-day counts to a git-koi snapshot."""

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  viewer { login }
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def graphql(login: str, start: date, end: date, token: str) -> dict:
    payload = json.dumps({
        "query": QUERY,
        "variables": {
            "login": login,
            "from": f"{start.isoformat()}T00:00:00Z",
            "to": f"{end.isoformat()}T23:59:59Z",
        },
    }).encode("utf-8")
    request = Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "profile-koi-refresh",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
    except (HTTPError, URLError) as exc:
        raise RuntimeError(f"GitHub GraphQL request failed: {exc}") from exc
    if result.get("errors"):
        raise RuntimeError(f"GitHub GraphQL returned: {result['errors']}")
    return result["data"]


def calendar_days(login: str, first: date, last: date, token: str) -> list[dict]:
    counts: dict[date, int] = {}
    cursor = first
    while cursor <= last:
        end = min(cursor + timedelta(days=364), last)
        data = graphql(login, cursor, end, token)
        if data["viewer"]["login"].casefold() != login.casefold():
            raise RuntimeError("KOI_READ_USER_TOKEN belongs to another GitHub account")
        calendar = data["user"]["contributionsCollection"]["contributionCalendar"]
        for week in calendar["weeks"]:
            for day in week["contributionDays"]:
                day_date = date.fromisoformat(day["date"])
                if cursor <= day_date <= end:
                    count = day["contributionCount"]
                    if not isinstance(count, int) or count < 0:
                        raise RuntimeError(f"Invalid contribution count on {day_date}")
                    previous = counts.setdefault(day_date, count)
                    if previous != count:
                        raise RuntimeError(f"Conflicting contribution count on {day_date}")
        cursor = end + timedelta(days=1)

    expected = (last - first).days + 1
    if len(counts) != expected:
        raise RuntimeError(f"Incomplete contribution calendar: {len(counts)} of {expected} days")
    return [
        {"date": day.isoformat(), "contribution_count": counts[day]}
        for day in sorted(counts)
    ]


def main() -> None:
    snapshot_path = Path(sys.argv[1])
    login = sys.argv[2]
    token = os.environ["KOI_READ_USER_TOKEN"]
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    history = snapshot["contribution_history"]
    first = date.fromisoformat(history["days"][0]["date"])
    today = datetime.now(timezone.utc).date()
    history["days"] = calendar_days(login, first, today, token)
    history["observed_on"] = today.isoformat()
    temporary_path = snapshot_path.with_suffix(".private-today.tmp")
    temporary_path.write_text(json.dumps(snapshot, separators=(",", ":")), encoding="utf-8")
    temporary_path.replace(snapshot_path)
    print(f"Koi history refreshed through {today.isoformat()} UTC")


if __name__ == "__main__":
    try:
        main()
    except (IndexError, KeyError, ValueError, RuntimeError) as exc:
        print(f"Cannot refresh koi history: {exc}", file=sys.stderr)
        sys.exit(1)
