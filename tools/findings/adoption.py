#!/usr/bin/env python3
"""Adoption figures for Symbolic World, written as a dated record.

  python3 tools/findings/adoption.py            # writes docs/adoption/<today>.json
  python3 tools/findings/adoption.py --stdout   # prints the record, writes nothing
  python3 tools/findings/adoption.py --force    # overwrites today's record

Sources, all read-only:
  Zenodo     public REST API, no login. The concept DOI 10.5281/zenodo.21631523
             is fetched at /api/records/<concept recid>, which Zenodo resolves to
             the latest version's record; that record is then fetched by its own
             id. Each carries Zenodo's `stats` block, recorded field for field as
             reported. In that block, views, unique_views, downloads and
             unique_downloads cover all versions under the concept; the version_*
             fields cover the one version.
  GitHub     `gh api` on the public repo damianspendel/symbolic-world: stars
             (stargazers_count), forks (forks_count), watchers
             (subscribers_count; GitHub's watchers_count is a legacy alias of
             stars), and issues open and closed, pull requests excluded. Issues
             opened by anyone other than the owner are counted separately; no
             author login is recorded.
  Cloudflare Web Analytics visits for the last 30 days, through the GraphQL
             API, only when CF_API_TOKEN, CF_ACCOUNT_ID and CF_SITE_TAG are all
             set. Otherwise the record says it was not collected. This path has
             not run yet: no token is set on this machine.

Every figure carries its value, its source and the UTC time it was fetched.
The record holds counts only, no personal data.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(ROOT, "docs", "adoption")

CONCEPT_RECID = "21631523"          # concept DOI 10.5281/zenodo.21631523
KNOWN_LATEST_RECID = "24201995"     # v2.4.1, 10.5281/zenodo.24201995, latest when this was written
REPO = "damianspendel/symbolic-world"
OWNER = "damianspendel"
ZENODO_STATS = ("views", "unique_views", "downloads", "unique_downloads",
                "version_views", "version_unique_views", "version_downloads", "version_unique_downloads")
CF_NOT_COLLECTED = "not collected (no API token set)"
CF_ENV = ("CF_API_TOKEN", "CF_ACCOUNT_ID", "CF_SITE_TAG")
UA = "symbolic-world-adoption-figures/1.0"


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fig(value, source, fetched):
    return {"value": value, "source": source, "fetched": fetched}


def http_json(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "application/json",
                                                          **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.geturl(), json.load(r)


def zenodo_record(recid):
    url = f"https://zenodo.org/api/records/{recid}"
    resolved, d = http_json(url)
    t = now()
    src = url if resolved == url else f"{url} (resolved to {resolved})"
    out = {"requested": url, "resolved": resolved, "fetched": t,
           "recid": str(d.get("id")), "doi": d.get("doi"), "conceptdoi": d.get("conceptdoi"),
           "version": (d.get("metadata") or {}).get("version"), "figures": {}}
    stats = d.get("stats") or {}
    for k in ZENODO_STATS:
        if k in stats:
            out["figures"][k] = fig(stats[k], f"{src} stats.{k}", t)
    return out


def gh_api(path, paginate=False, jq=None):
    cmd = ["gh", "api", path] + (["--paginate"] if paginate else []) + (["--jq", jq] if jq else [])
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def github():
    src = f"gh api repos/{REPO}"
    repo = json.loads(gh_api(f"repos/{REPO}"))
    t = now()
    figures = {
        "stars": fig(repo["stargazers_count"], f"{src} .stargazers_count", t),
        "forks": fig(repo["forks_count"], f"{src} .forks_count", t),
        "watchers": fig(repo["subscribers_count"], f"{src} .subscribers_count", t),
    }
    isrc = f"gh api repos/{REPO}/issues?state=all --paginate (pull requests excluded)"
    # one line per issue: state and whether the owner opened it; logins go no further
    lines = gh_api(f"repos/{REPO}/issues?state=all&per_page=100", paginate=True,
                   jq=f'.[] | select(.pull_request == null) | "\\(.state) \\(.user.login == "{OWNER}")"')
    t = now()
    rows = [ln.split() for ln in lines.splitlines() if ln.strip()]
    count = lambda state=None, owner=None: sum(1 for s, o in rows if (state is None or s == state)
                                               and (owner is None or (o == "true") == owner))
    figures.update({
        "issues_open": fig(count("open"), isrc, t),
        "issues_closed": fig(count("closed"), isrc, t),
        "issues_by_others_open": fig(count("open", owner=False), f"{isrc}; author is not {OWNER}", t),
        "issues_by_others_closed": fig(count("closed", owner=False), f"{isrc}; author is not {OWNER}", t),
        "issues_by_others_total": fig(count(owner=False), f"{isrc}; author is not {OWNER}", t),
    })
    return {"repo": REPO, "figures": figures}


def cloudflare():
    if not all(os.environ.get(k) for k in CF_ENV):
        return {"status": CF_NOT_COLLECTED, "needs": list(CF_ENV)}
    end = datetime.date.today()
    start = end - datetime.timedelta(days=30)
    query = """query($account: String!, $site: String!, $start: Date!, $end: Date!) {
  viewer { accounts(filter: {accountTag: $account}) {
    rumPageloadEventsAdaptiveGroups(limit: 1, filter: {siteTag: $site, date_geq: $start, date_leq: $end}) {
      count sum { visits } } } } }"""
    body = json.dumps({"query": query, "variables": {
        "account": os.environ["CF_ACCOUNT_ID"], "site": os.environ["CF_SITE_TAG"],
        "start": start.isoformat(), "end": end.isoformat()}}).encode()
    url = "https://api.cloudflare.com/client/v4/graphql"
    _, d = http_json(url, data=body, headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN']}",
                                              "Content-Type": "application/json"})
    t = now()
    if d.get("errors"):
        return {"status": "error", "errors": [e.get("message") for e in d["errors"]], "fetched": t}
    groups = d["data"]["viewer"]["accounts"][0]["rumPageloadEventsAdaptiveGroups"]
    g = groups[0] if groups else {"count": 0, "sum": {"visits": 0}}
    src = f"{url} rumPageloadEventsAdaptiveGroups, {start} to {end}"
    return {"status": "collected", "window": {"start": start.isoformat(), "end": end.isoformat()},
            "figures": {"visits": fig(g["sum"]["visits"], f"{src} sum.visits", t),
                        "page_views": fig(g["count"], f"{src} count", t)}}


def collect():
    concept = zenodo_record(CONCEPT_RECID)
    latest = zenodo_record(concept["recid"])
    return {
        "date": datetime.date.today().isoformat(),
        "written_by": "tools/findings/adoption.py",
        "zenodo": {
            "concept": dict(concept, note="the concept record URL resolves to the latest version's record"),
            "latest_version": dict(latest, note=("latest version as resolved from the concept"
                                                 + ("" if latest["recid"] == KNOWN_LATEST_RECID
                                                    else f"; newer than v2.4.1 ({KNOWN_LATEST_RECID})"))),
            "reading": "views, unique_views, downloads, unique_downloads: all versions under the concept; "
                       "version_*: this version only",
        },
        "github": github(),
        "cloudflare_web_analytics": cloudflare(),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stdout", action="store_true", help="print the record and write nothing")
    ap.add_argument("--force", action="store_true", help="overwrite today's record if it exists")
    args = ap.parse_args(argv)
    rec = collect()
    text = json.dumps(rec, indent=1) + "\n"
    if args.stdout:
        sys.stdout.write(text)
        return 0
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, f"{rec['date']}.json")
    if os.path.exists(out) and not args.force:
        print(f"{os.path.relpath(out, ROOT)} exists; pass --force to overwrite", file=sys.stderr)
        return 1
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"wrote {os.path.relpath(out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
