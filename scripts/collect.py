"""Collect GitHub statistics for the profile README.

Writes aggregate numbers only to data/stats.json. Repository names of private
repositories are never written to disk or printed to the log.

Token resolution:
  STATS_TOKEN   read-only token of the profile owner (full mode: private totals)
  GITHUB_TOKEN  Actions token (public mode: calendar + public repos only)
  `gh auth token` as a local fallback

Every section is collected independently. A failed section keeps the last
successful value from the previous data/stats.json.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATS = ROOT / "data" / "stats.json"
PROFILE = json.loads((ROOT / "data" / "profile.json").read_text(encoding="utf-8"))
USER = PROFILE["user"]
API = "https://api.github.com"


class RateLimited(RuntimeError):
    pass


def log(msg: str) -> None:
    print(f"[collect] {msg}", flush=True)


def token() -> tuple[str, str]:
    for name in ("STATS_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(name):
            return os.environ[name], name
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True)
        return out.stdout.strip(), "gh"
    except Exception:
        return "", "none"


TOKEN, TOKEN_SOURCE = token()


def request(method: str, url: str, body: dict | None = None, attempts: int = 4):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "profile-stats-generator",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps(body).encode() if body is not None else None
    delay = 2.0
    for attempt in range(attempts):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return resp.status, dict(resp.headers), (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as err:
            remaining = err.headers.get("X-RateLimit-Remaining")
            if err.code in (403, 429) and (remaining == "0" or err.headers.get("Retry-After")):
                raise RateLimited(f"rate limited (HTTP {err.code})") from None
            if err.code >= 500 and attempt < attempts - 1:
                time.sleep(delay)
                delay *= 2
                continue
            return err.code, dict(err.headers), None
        except (urllib.error.URLError, TimeoutError):
            if attempt < attempts - 1:
                time.sleep(delay)
                delay *= 2
                continue
            raise
    return 0, {}, None


def rest(path: str):
    status, headers, body = request("GET", f"{API}{path}")
    return status, headers, body


def rest_all(path: str) -> list:
    items, page = [], 1
    while True:
        sep = "&" if "?" in path else "?"
        status, _, body = rest(f"{path}{sep}per_page=100&page={page}")
        if status != 200 or not isinstance(body, list):
            if page == 1:
                raise RuntimeError(f"list request failed (HTTP {status})")
            break
        items += body
        if len(body) < 100:
            break
        page += 1
    return items


def graphql(query: str, variables: dict | None = None) -> dict:
    status, _, body = request("POST", f"{API}/graphql", {"query": query, "variables": variables or {}})
    if status != 200 or not body or body.get("errors"):
        msg = (body or {}).get("errors", [{}])[0].get("message", f"HTTP {status}") if body else f"HTTP {status}"
        raise RuntimeError(f"graphql failed: {msg[:120]}")
    return body["data"]


# --------------------------------------------------------------------------- sections


def is_full_mode() -> bool:
    try:
        return graphql("{ viewer { login } }")["viewer"]["login"].lower() == USER.lower()
    except Exception:
        return False


def collect_calendar() -> dict:
    meta = graphql(
        "query($u:String!){ user(login:$u){ createdAt contributionsCollection{ contributionYears } } }",
        {"u": USER},
    )["user"]
    days: dict[str, int] = {}
    lifetime = 0
    for year in meta["contributionsCollection"]["contributionYears"]:
        frm = f"{year}-01-01T00:00:00Z"
        to = f"{year}-12-31T23:59:59Z"
        cal = graphql(
            "query($u:String!,$f:DateTime!,$t:DateTime!){ user(login:$u){ contributionsCollection(from:$f,to:$t){"
            " contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }",
            {"u": USER, "f": frm, "t": to},
        )["user"]["contributionsCollection"]["contributionCalendar"]
        lifetime += cal["totalContributions"]
        for week in cal["weeks"]:
            for d in week["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    last = graphql(
        "query($u:String!){ user(login:$u){ contributionsCollection{ contributionCalendar{ totalContributions"
        " weeks{ contributionDays{ date contributionCount weekday } } } } } }",
        {"u": USER},
    )["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [[[d["date"], d["contributionCount"]] for d in w["contributionDays"]] for w in last["weeks"]]

    today = dt.datetime.now(dt.timezone.utc).date()
    ordered = sorted(days)
    longest = run = 0
    prev = None
    for key in ordered:
        day = dt.date.fromisoformat(key)
        if days[key] > 0:
            run = run + 1 if prev and (day - prev).days == 1 and days.get(prev.isoformat(), 0) > 0 else 1
            longest = max(longest, run)
        prev = day
    current = 0
    cursor = today if days.get(today.isoformat(), 0) > 0 else today - dt.timedelta(days=1)
    while days.get(cursor.isoformat(), 0) > 0:
        current += 1
        cursor -= dt.timedelta(days=1)
    return {
        "created_year": int(meta["createdAt"][:4]),
        "lifetime_contributions": lifetime,
        "last_year_contributions": last["totalContributions"],
        "current_streak": current,
        "longest_streak": longest,
        "weeks": weeks,
    }


def link_last_page(headers: dict) -> int | None:
    link = headers.get("Link") or headers.get("link") or ""
    m = re.search(r'[?&]page=(\d+)>; rel="last"', link)
    return int(m.group(1)) if m else None


def count_commits(full_name: str) -> int | None:
    status, headers, body = rest(f"/repos/{full_name}/commits?author={USER}&per_page=1")
    if status == 409:  # empty repository
        return 0
    if status != 200 or body is None:
        return None
    last = link_last_page(headers)
    return last if last is not None else len(body)


def repo_lines(full_name: str) -> int | None:
    for _ in range(5):
        status, _, body = rest(f"/repos/{full_name}/stats/contributors")
        if status == 202:
            time.sleep(4)
            continue
        if status == 204:
            return 0
        if status != 200 or not isinstance(body, list):
            return None
        for entry in body:
            if (entry.get("author") or {}).get("login", "").lower() == USER.lower():
                return sum(w.get("a", 0) + w.get("d", 0) for w in entry.get("weeks", []))
        return 0
    return None


def collect_private_totals(owned: list) -> tuple[dict, dict]:
    """Full-mode numbers. Returns (totals, languages)."""
    source = [r for r in owned if not r["fork"]]
    languages: dict[str, int] = {}
    commits = 0
    commit_repos = 0
    lines_total = 0
    lines_complete = True
    for repo in source:
        status, _, langs = rest(f"/repos/{repo['full_name']}/languages")
        if status != 200 or langs is None:
            raise RuntimeError("language request failed")
        for k, v in langs.items():
            languages[k] = languages.get(k, 0) + v
        n = count_commits(repo["full_name"])
        if n is None:
            raise RuntimeError("commit count failed")
        commits += n
        commit_repos += 1 if n > 0 else 0
        loc = repo_lines(repo["full_name"])
        if loc is None:
            lines_complete = False
        else:
            lines_total += loc
    ext = graphql(
        "query($u:String!){ user(login:$u){"
        " repositoriesContributedTo(first:100, includeUserRepositories:false,"
        "  contributionTypes:[COMMIT,PULL_REQUEST,PULL_REQUEST_REVIEW,ISSUE]){ totalCount nodes{ nameWithOwner } }"
        " opened: pullRequests{ totalCount } merged: pullRequests(states:MERGED){ totalCount }"
        " issues{ totalCount } } }",
        {"u": USER},
    )["user"]
    for node in ext["repositoriesContributedTo"]["nodes"]:
        n = count_commits(node["nameWithOwner"])
        commits += n or 0
    totals = {
        "commits": commits,
        "pull_requests": ext["opened"]["totalCount"],
        "pull_requests_merged": ext["merged"]["totalCount"],
        "issues": ext["issues"]["totalCount"],
        "repos_contributed": commit_repos + ext["repositoriesContributedTo"]["totalCount"],
        "repos_owned": len(source),
        "stars": sum(r["stargazers_count"] for r in source),
        "forks": sum(r["forks_count"] for r in source),
    }
    if lines_complete:
        totals["lines_changed"] = lines_total
    return totals, languages


def collect_featured() -> list:
    repos = rest_all(f"/users/{USER}/repos?type=owner&sort=pushed")
    excluded = {x.lower() for x in PROFILE.get("featured_exclude", [])}
    out = []
    now = dt.datetime.now(dt.timezone.utc)
    for r in repos:
        if r["private"] or r["fork"] or r["archived"] or r["name"].lower() in excluded:
            continue
        pushed = dt.datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))
        age_days = (now - pushed).days
        score = r["stargazers_count"] * 6 + r["forks_count"] * 4 + max(0, 365 - age_days) / 30
        score += 3 if r.get("description") else 0
        score += min(r.get("size", 0), 20000) / 4000
        out.append({
            "name": r["name"],
            "url": r["html_url"],
            "description": r.get("description") or "",
            "language": r.get("language") or "",
            "stars": r["stargazers_count"],
            "forks": r["forks_count"],
            "pushed": r["pushed_at"][:10],
            "score": round(score, 2),
        })
    out.sort(key=lambda x: -x["score"])
    return out[:6]


def private_names(owned: list) -> list[str]:
    return [r["name"] for r in owned if r["private"]]


def main() -> int:
    previous = json.loads(STATS.read_text(encoding="utf-8")) if STATS.exists() else {}
    data = json.loads(json.dumps(previous))
    data.setdefault("sections", {})
    full = is_full_mode()
    log(f"token={TOKEN_SOURCE} mode={'full' if full else 'public'}")
    ok_any = False
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()

    def run(name: str, fn):
        nonlocal ok_any
        try:
            value = fn()
        except RateLimited as err:
            log(f"{name}: {err}; keeping previous value")
            return None
        except Exception as err:  # noqa: BLE001 - keep last good data
            log(f"{name}: failed ({type(err).__name__}); keeping previous value")
            return None
        ok_any = True
        return value

    cal = run("calendar", collect_calendar)
    if cal:
        changed = {k: v for k, v in cal.items()} != data.get("calendar")
        data["calendar"] = cal
        if changed:
            data["sections"]["calendar"] = today

    feat = run("featured", collect_featured)
    if feat is not None:
        if feat != data.get("featured"):
            data["sections"]["featured"] = today
        data["featured"] = feat

    guard: list[str] = []
    if full:
        owned = run("repositories", lambda: rest_all("/user/repos?affiliation=owner&sort=full_name"))
        if owned:
            guard = private_names(owned)
            res = run("totals", lambda: collect_private_totals(owned))
            if res:
                totals, langs = res
                old = data.get("totals", {})
                if "lines_changed" not in totals and "lines_changed" in old:
                    totals["lines_changed"] = old["lines_changed"]
                    totals["lines_changed_stale"] = True
                if totals != old:
                    data["sections"]["totals"] = today
                if langs != data.get("languages"):
                    data["sections"]["languages"] = today
                data["totals"] = totals
                data["languages"] = langs
                data["includes_private"] = True
    else:
        log("public mode: private totals and languages kept from the last full run")

    if not ok_any:
        log("no section succeeded; data unchanged")
        return 0
    data["updated"] = max(data["sections"].values()) if data["sections"] else today

    blob = json.dumps(data, indent=1, sort_keys=True)
    lowered = blob.lower()
    leaked = [n for n in guard if len(n.strip("-_")) >= 4 and n.strip("-_").lower() in lowered]
    if leaked or re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", blob):
        log(f"privacy guard tripped ({len(leaked)} name hits); refusing to write")
        return 2
    if blob + "\n" != (STATS.read_text(encoding="utf-8") if STATS.exists() else ""):
        STATS.write_text(blob + "\n", encoding="utf-8")
        log("data/stats.json updated")
    else:
        log("data/stats.json unchanged")
    # names for the render-time guard, kept in memory of this job only
    if guard:
        os.environ["PROFILE_PRIVATE_GUARD"] = "\n".join(guard)
        guard_file = os.environ.get("PROFILE_GUARD_FILE")
        if guard_file:
            Path(guard_file).write_text("\n".join(guard), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
