#!/usr/bin/env python3
"""Generate self-hosted GitHub stats cards (SVG) for the profile README.

Standard library only. Modes:
  (default)       fetch live data from the GitHub GraphQL API and write the SVGs
  --demo          draw with made-up sample data (for checking the layout)
  --placeholder   draw "will appear after the first run" cards
  --out DIR       write to DIR instead of ../assets

If the API call fails, the script exits with an error BEFORE writing anything,
so the last good images stay in the repo.
"""
import datetime
import json
import math
import os
import random
import sys
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

LOGIN = os.environ.get("LOGIN", "dav-cip")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "'Segoe UI',system-ui,-apple-system,Roboto,Helvetica,Arial,sans-serif"
FALLBACK_COLORS = ["#38BDF8", "#A78BFA", "#34D399", "#F59E0B", "#F472B6"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


# ---------------------------------------------------------------- data
def fetch():
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is not set.")
    req = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json",
                 "User-Agent": "profile-stats"},
    )
    with urlopen(req, timeout=30) as r:
        payload = json.load(r)
    user = (payload.get("data") or {}).get("user")
    if payload.get("errors") or not user:
        raise SystemExit(f"GitHub API error: {payload.get('errors')}")

    cc = user["contributionsCollection"]
    repos = user["repositories"]["nodes"]
    langs = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            entry = langs.setdefault(name, {"size": 0, "color": edge["node"]["color"]})
            entry["size"] += edge["size"]
    weeks = []
    for w in cc["contributionCalendar"]["weeks"]:
        days = w["contributionDays"]
        if days:
            weeks.append({"start": days[0]["date"], "total": sum(d["contributionCount"] for d in days)})
    return {
        "commits": cc["totalCommitContributions"],
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["issues"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "langs": langs,
        "weeks": weeks,
        "total": cc["contributionCalendar"]["totalContributions"],
    }


def demo_data():
    rnd = random.Random(7)
    start = datetime.date.today() - datetime.timedelta(weeks=52)
    weeks = []
    for i in range(53):
        d = start + datetime.timedelta(weeks=i)
        weeks.append({"start": d.isoformat(), "total": max(0, int(rnd.gauss(14, 11)))})
    return {
        "commits": 412, "prs": 23, "issues": 9, "stars": 6,
        "langs": {
            "TypeScript": {"size": 410, "color": "#3178c6"}, "Python": {"size": 240, "color": "#3572A5"},
            "Java": {"size": 140, "color": "#b07219"}, "CSS": {"size": 90, "color": "#563d7c"},
            "HTML": {"size": 70, "color": "#e34c26"},
        },
        "weeks": weeks, "total": sum(w["total"] for w in weeks),
    }


# ---------------------------------------------------------------- drawing
def svg_open(w, h, label, extra_defs=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{escape(label)}">\n<title>{escape(label)}</title>\n'
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#0A0F1E"/><stop offset="1" stop-color="#131C3A"/></linearGradient>'
        f'{extra_defs}</defs>\n'
        f'<rect width="{w}" height="{h}" rx="18" fill="url(#bg)"/>\n'
        f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="17.5" fill="none" stroke="#1E293B"/>\n'
    )


def title_text(text, x=32, y=48):
    return f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="17" fill="#38BDF8">&gt; {escape(text)}</text>\n'


def updated_text(w, h):
    stamp = datetime.date.today().isoformat()
    return (f'<text x="{w-32}" y="{h-14}" text-anchor="end" font-family="{MONO}" font-size="11" '
            f'fill="#475569">updated {stamp}</text>\n')


def fmt(n):
    return f"{n:,}"


def stats_card(d):
    w, h = 520, 256
    o = svg_open(w, h, "GitHub stats") + title_text("stats")
    cells = [
        (d["commits"], "Commits, past year", 32, 110),
        (d["prs"], "Pull requests", 290, 110),
        (d["issues"], "Issues", 32, 188),
        (d["stars"], "Stars earned", 290, 188),
    ]
    for value, label, x, y in cells:
        o += (f'<text x="{x}" y="{y}" font-family="{SANS}" font-size="36" font-weight="700" '
              f'fill="#F8FAFC">{fmt(value)}</text>\n'
              f'<text x="{x}" y="{y+22}" font-family="{SANS}" font-size="14" fill="#94A3B8">{escape(label)}</text>\n')
    o += '<rect x="32" y="58" width="48" height="3" rx="1.5" fill="#A78BFA"/>\n'
    return o + updated_text(w, h) + "</svg>\n"


def languages_card(d):
    w, h = 520, 256
    o = svg_open(w, h, "Top languages") + title_text("languages")
    langs = sorted(d["langs"].items(), key=lambda kv: kv[1]["size"], reverse=True)[:5]
    total = sum(v["size"] for v in d["langs"].values())
    if not langs or total == 0:
        o += (f'<text x="32" y="120" font-family="{SANS}" font-size="15" fill="#94A3B8">'
              'No language data yet.</text>\n')
    track_x, track_w = 168, 262
    for i, (name, v) in enumerate(langs):
        y = 94 + i * 27
        pct = 100 * v["size"] / total
        color = v["color"] or FALLBACK_COLORS[i % len(FALLBACK_COLORS)]
        o += (f'<text x="32" y="{y}" font-family="{SANS}" font-size="14" fill="#E2E8F0">{escape(name)}</text>\n'
              f'<rect x="{track_x}" y="{y-9}" width="{track_w}" height="8" rx="4" fill="#1E293B"/>\n'
              f'<rect x="{track_x}" y="{y-9}" width="{max(6, track_w*pct/100):.1f}" height="8" rx="4" fill="{escape(color)}"/>\n'
              f'<text x="{w-32}" y="{y}" text-anchor="end" font-family="{MONO}" font-size="12" '
              f'fill="#94A3B8">{pct:.1f}%</text>\n')
    return o + updated_text(w, h) + "</svg>\n"


def activity_card(d):
    w, h = 1040, 270
    extra = ('<linearGradient id="area" x1="0" y1="0" x2="0" y2="1">'
             '<stop offset="0" stop-color="#38BDF8" stop-opacity=".45"/>'
             '<stop offset="1" stop-color="#38BDF8" stop-opacity="0"/></linearGradient>')
    o = svg_open(w, h, "Contribution activity", extra) + title_text("activity")
    o += (f'<text x="{w-32}" y="48" text-anchor="end" font-family="{SANS}" font-size="14" fill="#94A3B8">'
          f'{fmt(d["total"])} contributions in the last year</text>\n')

    weeks = d["weeks"]
    x0, x1, y0, y1 = 64, w - 40, 84, h - 66
    totals = [wk["total"] for wk in weeks] or [0]
    m = max(totals)
    ymax = 4 if m <= 4 else int(math.ceil(m / 4) * 4)
    n = len(weeks)
    step = (x1 - x0) / max(1, n - 1)

    for frac in (0, 0.5, 1):
        y = y1 - frac * (y1 - y0)
        o += (f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="#1E293B" stroke-width="1"/>\n'
              f'<text x="{x0-10}" y="{y+4:.1f}" text-anchor="end" font-family="{MONO}" font-size="11" '
              f'fill="#64748B">{int(ymax*frac)}</text>\n')

    pts = [(x0 + i * step, y1 - (t / ymax) * (y1 - y0)) for i, t in enumerate(totals)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    o += (f'<polygon points="{x0},{y1} {line} {pts[-1][0]:.1f},{y1}" fill="url(#area)"/>\n'
          f'<polyline points="{line}" fill="none" stroke="#38BDF8" stroke-width="2" '
          'stroke-linejoin="round" stroke-linecap="round"/>\n'
          f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="4.5" fill="#A78BFA"/>\n')

    last_x, prev_month = -999, None
    for i, wk in enumerate(weeks):
        month = int(wk["start"][5:7])
        if month != prev_month:
            x = x0 + i * step
            if x - last_x >= 44:
                o += (f'<text x="{x:.1f}" y="{h-38}" font-family="{MONO}" font-size="11" '
                      f'fill="#64748B">{MONTHS[month-1]}</text>\n')
                last_x = x
            prev_month = month
    return o + updated_text(w, h) + "</svg>\n"


def placeholder(name, w, h):
    o = svg_open(w, h, f"{name} (updates after first workflow run)")
    o += title_text(name.lower())
    o += (f'<text x="{w/2}" y="{h/2+6}" text-anchor="middle" font-family="{SANS}" font-size="15" '
          'fill="#94A3B8">Appears after the first workflow run</text>\n')
    return o + "</svg>\n"


# ---------------------------------------------------------------- main
def main():
    args = sys.argv[1:]
    out = os.path.join(ROOT, "assets")
    if "--out" in args:
        out = args[args.index("--out") + 1]
    os.makedirs(out, exist_ok=True)

    if "--placeholder" in args:
        files = {"stats.svg": placeholder("Stats", 520, 256),
                 "languages.svg": placeholder("Languages", 520, 256),
                 "activity.svg": placeholder("Activity", 1040, 270)}
    else:
        data = demo_data() if "--demo" in args else fetch()
        files = {"stats.svg": stats_card(data),
                 "languages.svg": languages_card(data),
                 "activity.svg": activity_card(data)}

    for name, content in files.items():
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(content)
    print("wrote", ", ".join(files), "to", out)


if __name__ == "__main__":
    main()
