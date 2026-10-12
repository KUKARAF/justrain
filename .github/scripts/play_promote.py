#!/usr/bin/env python3
"""Promote the latest release on one Google Play track to another.

Copies the newest release (version codes + release notes) from --from-track to
--to-track in a single Play edit and commits it. No rebuild, no re-upload: the
exact bundle testers already ran is what ships.

  PLAY_SERVICE_ACCOUNT_JSON='{...}' \
    python3 play_promote.py --package page.osmosis.justrain \
      --from-track internal --to-track production [--user-fraction 0.2]

--user-fraction (0 < f < 1) makes it a staged rollout ("inProgress"); omit it
for a full rollout ("completed"). --dry-run does everything except commit (the
edit is deleted), which checks the key, Play permissions and the source track
without changing anything. Needs: pip install google-auth requests
"""
import argparse
import json
import os
import sys

from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

API = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications"
SCOPE = "https://www.googleapis.com/auth/androidpublisher"


def check(r):
    if not r.ok:
        sys.exit(f"Play API {r.request.method} {r.url} -> {r.status_code}: {r.text}")
    return r.json() if r.content else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", required=True)
    ap.add_argument("--from-track", required=True)
    ap.add_argument("--to-track", required=True)
    ap.add_argument("--user-fraction", type=float)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.from_track == a.to_track:
        sys.exit("--from-track and --to-track must differ")
    if a.user_fraction is not None and not 0 < a.user_fraction < 1:
        sys.exit("--user-fraction must be between 0 and 1 (exclusive)")

    creds = service_account.Credentials.from_service_account_info(
        json.loads(os.environ["PLAY_SERVICE_ACCOUNT_JSON"]), scopes=[SCOPE])
    s = AuthorizedSession(creds)
    base = f"{API}/{a.package}/edits"

    edit = check(s.post(base))["id"]
    src = check(s.get(f"{base}/{edit}/tracks/{a.from_track}"))
    releases = [r for r in src.get("releases", []) if r.get("versionCodes")]
    if not releases:
        sys.exit(f"No release with version codes on track '{a.from_track}'")
    latest = max(releases, key=lambda r: max(int(v) for v in r["versionCodes"]))

    release = {
        "name": latest.get("name"),
        "versionCodes": latest["versionCodes"],
        "releaseNotes": latest.get("releaseNotes", []),
        "status": "completed",
    }
    if a.user_fraction is not None:
        release.update(status="inProgress", userFraction=a.user_fraction)

    check(s.put(f"{base}/{edit}/tracks/{a.to_track}",
                json={"track": a.to_track, "releases": [release]}))
    if a.dry_run:
        check(s.delete(f"{base}/{edit}"))
    else:
        check(s.post(f"{base}/{edit}:commit"))
    print(("[dry run] would promote" if a.dry_run else "Promoted")
          + f" {release['name']} (versionCodes {', '.join(release['versionCodes'])}) "
          f"{a.from_track} -> {a.to_track} [{release['status']}"
          + (f" {a.user_fraction:.0%}" if a.user_fraction is not None else "") + "]")


if __name__ == "__main__":
    main()
