"""Build animated GitHub cards and refresh featured projects from live data.

Writes SVG cards to card/ and updates the marked featured-work section in README.md.

Env:
  GH_USER        GitHub username (default: yahyasami1147)
  GITHUB_TOKEN   classic token with `repo` + `read:user` -> counts PRIVATE repos too
  OUT_DIR        output folder (default: card)
  AVATAR_FILE    optional local image for the portrait
Portrait: assets/photo.(png|jpg|jpeg|webp) if you add one, else the built-in portrait.
Only counts and language shares of private repos are used. Private repo names never appear.
"""
import base64
import glob
import io
import math
import os
import re
import sys
import zlib
from datetime import datetime, timezone
from html import escape
from urllib.parse import quote

import requests
from PIL import Image, ImageFilter, ImageOps

USER = os.environ.get("GH_USER", "yahyasami1147")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "card")
HERE = os.path.dirname(os.path.abspath(__file__))
FEATURED_START = "<!-- AUTO_FEATURED_WORK:START -->"
FEATURED_END = "<!-- AUTO_FEATURED_WORK:END -->"
# Brand glyphs come from the simple-icons npm package (installed by the workflow).
# Anything without a glyph falls back to a 2-letter badge.
SI_DIR = os.path.join(HERE, "..", "node_modules", "simple-icons", "icons")
SLUGS = {
    "TypeScript": "typescript", "JavaScript": "javascript", "HTML": "html5", "Python": "python",
    "Java": "openjdk", "C": "c", "C++": "cplusplus", "PHP": "php", "Go": "go", "Rust": "rust",
    "Ruby": "ruby", "Swift": "swift", "Kotlin": "kotlin", "Dart": "dart", "Shell": "gnubash",
    "Jupyter Notebook": "jupyter", "Vue": "vuedotjs", "SCSS": "sass", "Sass": "sass",
    "Dockerfile": "docker", "Lua": "lua", "R": "r", "TeX": "latex", "Svelte": "svelte",
    "Astro": "astro", "Haskell": "haskell", "Scala": "scala", "Elixir": "elixir", "Perl": "perl",
    "C#": "dotnet", "@github": "github", "@x": "x", "@instagram": "instagram",
    "@youtube": "youtube", "@facebook": "facebook", "@discord": "discord", "@twitch": "twitch",
    "@mastodon": "mastodon", "@gitlab": "gitlab",
}
ICONS = {}
for _name, _slug in SLUGS.items():
    try:
        with open(os.path.join(SI_DIR, _slug + ".svg"), encoding="utf-8") as _f:
            ICONS[_name] = re.search(r' d="([^"]+)"', _f.read()).group(1)
    except (OSError, AttributeError):
        pass
ICONS["CSS"] = "M0 0v20.16A3.84 3.84 0 0 0 3.84 24h16.32A3.84 3.84 0 0 0 24 20.16V3.84A3.84 3.84 0 0 0 20.16 0Zm14.256 13.08c1.56 0 2.28 1.08 2.304 2.64h-1.608c.024-.288-.048-.6-.144-.84-.096-.192-.288-.264-.552-.264-.456 0-.696.264-.696.84-.024.576.288.888.768 1.08.72.288 1.608.744 1.92 1.296q.432.648.432 1.656c0 1.608-.912 2.592-2.496 2.592-1.656 0-2.4-1.032-2.424-2.688h1.68c0 .792.264 1.176.792 1.176.264 0 .456-.072.552-.24.192-.312.24-1.176-.048-1.512-.312-.408-.912-.6-1.32-.816q-.828-.396-1.224-.936c-.24-.36-.36-.888-.36-1.536 0-1.44.936-2.472 2.424-2.448m5.4 0c1.584 0 2.304 1.08 2.328 2.64h-1.608c0-.288-.048-.6-.168-.84-.096-.192-.264-.264-.528-.264-.48 0-.72.264-.72.84s.288.888.792 1.08c.696.288 1.608.744 1.92 1.296.264.432.408.984.408 1.656.024 1.608-.888 2.592-2.472 2.592-1.68 0-2.424-1.056-2.448-2.688h1.68c0 .744.264 1.176.792 1.176.264 0 .456-.072.552-.24.216-.312.264-1.176-.048-1.512-.288-.408-.888-.6-1.32-.816-.552-.264-.96-.576-1.2-.936s-.36-.888-.36-1.536c-.024-1.44.912-2.472 2.4-2.448m-11.031.018c.711-.006 1.419.198 1.839.63.432.432.672 1.128.648 1.992H9.336c.024-.456-.096-.792-.432-.96-.312-.144-.768-.048-.888.24-.12.264-.192.576-.168.864v3.504c0 .744.264 1.128.768 1.128a.65.65 0 0 0 .552-.264c.168-.24.192-.552.168-.84h1.776c.096 1.632-.984 2.712-2.568 2.688-1.536 0-2.496-.864-2.472-2.472v-4.032c0-.816.24-1.44.696-1.848.432-.408 1.146-.624 1.857-.63"

BG, FG, MUTED, ACCENT = "#080c18", "#edf4ff", "#93a6c4", "#779dff"

# ----------------------------------------------------------------- data ----
GQL = """
query($login:String!, $after:String){
  user(login:$login){
    name login location websiteUrl twitterUsername avatarUrl createdAt
    socialAccounts(first:10){nodes{provider displayName url}}
    followers{totalCount}
    following{totalCount}
    pinnedItems(first:6, types:REPOSITORY){nodes{... on Repository{
      name description stargazerCount createdAt pushedAt isPrivate isFork
      primaryLanguage{name color}}}}
    pubRepos: repositories(ownerAffiliations:OWNER, privacy:PUBLIC){totalCount}
    privRepos: repositories(ownerAffiliations:OWNER, privacy:PRIVATE){totalCount}
    contributionsCollection{
      totalCommitContributions totalPullRequestContributions
      totalIssueContributions restrictedContributionsCount
      contributionCalendar{totalContributions
        weeks{contributionDays{date contributionCount weekday}}}
    }
    repositories(ownerAffiliations:OWNER, first:50, after:$after,
                 orderBy:{field:PUSHED_AT, direction:DESC}){
      pageInfo{hasNextPage endCursor}
      nodes{name description stargazerCount forkCount createdAt pushedAt isPrivate isFork
        primaryLanguage{name color}
        languages(first:10, orderBy:{field:SIZE, direction:DESC}){
          edges{size node{name color}}}}
    }
  }
}"""


def choose_featured(pinned, candidates, limit=4):
    """Keep manually pinned projects first, then fill slots with recently pushed work."""
    featured, seen = [], set()
    for project in pinned:
        if project["name"] not in seen and len(featured) < limit:
            featured.append(project)
            seen.add(project["name"])
    recent = sorted(candidates, key=lambda project: project["pushed"], reverse=True)
    for project in recent:
        if len(featured) == limit:
            break
        if project["name"] not in seen:
            featured.append(project)
            seen.add(project["name"])
    return featured


def fetch():
    hdr = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        hdr["Authorization"] = f"Bearer {TOKEN}"
    else:
        sys.exit("GITHUB_TOKEN is required")
    nodes, after = [], None
    while True:
        r = requests.post("https://api.github.com/graphql", headers=hdr, timeout=60,
                          json={"query": GQL, "variables": {"login": USER, "after": after}})
        r.raise_for_status()
        js = r.json()
        if "errors" in js:
            sys.exit(f"GraphQL error: {js['errors']}")
        u = js["data"]["user"]
        nodes += u["repositories"]["nodes"]
        pi = u["repositories"]["pageInfo"]
        if not pi["hasNextPage"]:
            break
        after = pi["endCursor"]

    lang_bytes, lang_color = {}, {}
    for n in nodes:
        if n["isFork"]:
            continue
        for e in n["languages"]["edges"]:
            nm = e["node"]["name"]
            lang_bytes[nm] = lang_bytes.get(nm, 0) + e["size"]
            lang_color[nm] = e["node"]["color"]
    langs = [(k, lang_color[k], v) for k, v in sorted(lang_bytes.items(), key=lambda x: -x[1])]

    def repo(n):
        pl = n.get("primaryLanguage") or {}
        return {"name": n["name"], "desc": (n.get("description") or "").strip(),
                "stars": n["stargazerCount"], "created": n["createdAt"],
                "pushed": n.get("pushedAt") or n["createdAt"],
                "lang": pl.get("name"), "color": pl.get("color")}

    pinned = [repo(n) for n in u["pinnedItems"]["nodes"] if n and not n["isPrivate"]]
    candidates = [repo(n) for n in nodes
                  if not n["isPrivate"] and not n["isFork"] and n["name"] != u["login"]]
    featured = choose_featured(pinned, candidates)

    cc = u["contributionsCollection"]
    days = [(d["date"], d["contributionCount"], d["weekday"], wi)
            for wi, w in enumerate(cc["contributionCalendar"]["weeks"])
            for d in w["contributionDays"]]
    return {
        "login": u["login"], "name": u["name"] or u["login"], "location": u["location"] or "",
        "avatar": u["avatarUrl"], "created": u["createdAt"], "website": u["websiteUrl"] or "",
        "twitter": u["twitterUsername"] or "",
        "socials": [(s["provider"], s["url"], s["displayName"]) for s in u["socialAccounts"]["nodes"]],
        "followers": u["followers"]["totalCount"], "following": u["following"]["totalCount"],
        "repos_public": u["pubRepos"]["totalCount"], "repos_private": u["privRepos"]["totalCount"],
        "stars": sum(n["stargazerCount"] for n in nodes),
        "forks": sum(n["forkCount"] for n in nodes),
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": cc["totalPullRequestContributions"], "issues": cc["totalIssueContributions"],
        "days": days, "langs": langs, "featured": featured,
    }


# -------------------------------------------------------------- helpers ----
def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def vivid(color, fallback="#779dff"):
    """Language colours that vanish on the dark background are blended toward light blue."""
    c = color or fallback
    r = hex_rgb(c)
    if lum(r) < 70:
        b = hex_rgb("#93a6c4")
        r = tuple(int(r[i] * .4 + b[i] * .6) for i in range(3))
        return "#%02x%02x%02x" % r
    return c


def trunc(s, n):
    return s if len(s) <= n else s[:max(1, n)]


def icon(name, x, y, size, color, radius=7):
    """Rounded tile with a brand glyph (or a 2-letter badge when no glyph exists)."""
    col = vivid(color)
    out = (f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{radius}" fill="{col}" '
           f'fill-opacity=".16" stroke="{col}" stroke-opacity=".58"/>')
    p = ICONS.get(name)
    if p:
        out += f'<path d="{p}" transform="translate({x} {y}) scale({size / 24})" fill="{col}"/>'
    else:
        out += (f'<text x="{x + size / 2}" y="{y + size * .66:.2f}" text-anchor="middle" fill="{col}" '
                f'font-family="monospace" font-weight="900" font-size="{size * .46:.2f}">'
                f'{escape(name[:2].upper())}</text>')
    return out


STYLE = """<style>
@keyframes orbit{to{transform:rotate(360deg)}}
@keyframes flow{to{stroke-dashoffset:-104}}
@keyframes twinkle{50%{fill-opacity:.35}}
@keyframes reveal{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:translateY(0)}}
@keyframes draw{0%{stroke-dashoffset:1}35%,80%{stroke-dashoffset:0}100%{stroke-dashoffset:-1}}
@keyframes pulse{50%{fill-opacity:.32;stroke-opacity:.5}}
@keyframes pulser{50%{r:14;fill-opacity:.5}}
@keyframes beam{to{stroke-dashoffset:-900}}
.orbit{animation:orbit 18s linear infinite}.flow{animation:flow 5s linear infinite}
.twinkle{animation:twinkle 4s ease-in-out infinite}.reveal{animation:reveal .8s ease-out backwards}
.draw{stroke-dasharray:1;animation:draw 7s ease-in-out infinite}
.pulse{animation:pulse 6s ease-in-out infinite}.pulser{animation:pulser 3.5s ease-in-out infinite}
.beam{animation:beam 12s linear infinite}
@media(prefers-reduced-motion:reduce){.pulse,.pulser,.beam,.orbit,.flow,.twinkle,.reveal,.draw{animation:none}.draw{stroke-dasharray:none}}
</style>"""

STAMP = datetime.now(timezone.utc).strftime("%Y-%m-%d")


def panel(title, eyebrow, heading, body, d):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="490" viewBox="0 0 1000 490">'
            f'<title>{escape(title)}</title>{STYLE}'
            f'<rect width="1000" height="490" rx="24" fill="{BG}"/>'
            f'<rect x="1" y="1" width="998" height="488" rx="23" fill="none" stroke="{ACCENT}" stroke-opacity=".3"/>'
            f'<g font-family="monospace">'
            f'<text x="40" y="43" fill="{MUTED}" font-size="11" letter-spacing="3">{escape(eyebrow)}</text>'
            f'<text x="40" y="83" fill="{FG}" font-size="26">{escape(heading)}</text>'
            f'{body}'
            f'<path class="flow" d="M40 112H960" stroke="{ACCENT}" stroke-opacity=".3" stroke-dasharray="8 18" fill="none"/>'
            f'<text x="960" y="472" text-anchor="end" fill="{MUTED}" font-size="9">@{escape(d["login"])} · updated {STAMP}</text>'
            f'</g></svg>')


def render_featured_work(d):
    projects = d["featured"][:4]
    rows = []
    for offset in range(0, len(projects), 2):
        cells = []
        for project in projects[offset:offset + 2]:
            url = "https://github.com/{}/{}".format(
                quote(d["login"], safe=""), quote(project["name"], safe=""))
            description = project["desc"] or "Open the repository to explore this project."
            language = project["lang"] or "Repository"
            cells.append(
                f'<td width="50%" valign="top"><h3><a href="{escape(url, quote=True)}">'
                f'{escape(project["name"])}</a></h3><p>{escape(description)}</p>'
                f'<p><sub>{escape(language)} &nbsp;·&nbsp; ★ {num(project["stars"])} stars</sub></p></td>')
        if len(cells) == 1:
            cells.append('<td width="50%"></td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")

    content = (
        '<img src="./card/projects.svg" alt="Animated map of featured repositories" width="100%" />\n\n'
        '<p><sub>Pinned repositories come first; open slots feature your most recently pushed public projects.</sub></p>\n\n'
        '<table width="100%"><tbody>' + "".join(rows) + '</tbody></table>'
        if projects else
        '<p>No public projects are available to feature yet. '
        f'<a href="https://github.com/{escape(d["login"], quote=True)}?tab=repositories">'
        'Browse all repositories.</a></p>')
    return f"{FEATURED_START}\n{content}\n{FEATURED_END}"


def replace_featured_work(readme, d):
    if readme.count(FEATURED_START) != 1 or readme.count(FEATURED_END) != 1:
        raise ValueError("README must contain exactly one featured-work marker pair")
    start = readme.index(FEATURED_START)
    end = readme.index(FEATURED_END)
    if end < start:
        raise ValueError("README featured-work markers are out of order")
    return readme[:start] + render_featured_work(d) + readme[end + len(FEATURED_END):]


def update_featured_work(d):
    readme_path = os.path.join(HERE, "..", "README.md")
    with open(readme_path, encoding="utf-8") as readme_file:
        readme = readme_file.read()
    updated = replace_featured_work(readme, d)
    if updated != readme:
        with open(readme_path, "w", encoding="utf-8") as readme_file:
            readme_file.write(updated)


def num(v):
    return f"{v:,}"


# ----------------------------------------------------------------- hero ----
# Ready-made colour ASCII portrait (50x59 cells). Used unless assets/photo.png|jpg exists.
PORTRAIT = """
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
"""


def embedded_portrait():
    raw = zlib.decompress(base64.b64decode("".join(PORTRAIT.split())))
    out = []
    for k in range(0, len(raw), 6):
        c, r, plus, R, G, B = raw[k:k + 6]
        out.append(f'<text x="{c * 5:.1f}" y="{r * 5:.1f}" fill="#{R:02x}{G:02x}{B:02x}" '
                   f'opacity="1" font-size="5.8">{"+" if plus else "#"}</text>')
    return "".join(out)


def load_photo(url=None):
    """Your own photo (assets/photo.*) if present, else None -> embedded portrait."""
    path = os.environ.get("AVATAR_FILE")
    if not path:
        found = sorted(glob.glob(os.path.join(HERE, "..", "assets", "photo.*")))
        path = found[0] if found else None
    return Image.open(path).convert("RGB") if path else None


def ascii_portrait(img, size=290, step=5):
    """Colour ASCII portrait: subject cut from background, '#' dark tones, '+' light tones."""
    img = ImageOps.fit(img, (size, size), centering=(0.5, 0.38))
    n = size // step
    small = img.filter(ImageFilter.GaussianBlur(.8)).resize((n, n), Image.BOX)
    border = [small.getpixel((i, j)) for i in range(n) for j in range(n)
              if i in (0, n - 1) or j in (0, n - 1)]
    bg = tuple(sorted(c[k] for c in border)[len(border) // 2] for k in range(3))
    cells = {}
    for j in range(n):
        for i in range(n):
            if (i - n / 2 + .5) ** 2 + (j - n / 2 + .5) ** 2 > (n / 2 - .5) ** 2:
                continue
            c = small.getpixel((i, j))
            if sum((c[k] - bg[k]) ** 2 for k in range(3)) ** .5 / 441 < .10:
                continue
            cells[(i, j)] = c
    if not cells:
        return ""
    ls = sorted(lum(c) for c in cells.values())
    lo, hi = ls[int(len(ls) * .04)], ls[int(len(ls) * .97)]
    out = []
    ox, oy = 160 - size / 2, 165 - size / 2
    for (i, j), c in sorted(cells.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        t = max(0, min(1, (lum(c) - lo) / max(1, hi - lo)))
        lift = int(45 * (1 - lum(c) / 255))
        col = "#%02x%02x%02x" % tuple(min(255, v + lift) for v in c)
        out.append(f'<text x="{ox + i * step:.1f}" y="{oy + j * step + step:.1f}" fill="{col}" '
                   f'opacity="1" font-size="5.8">{"+" if t > .5 else "#"}</text>')
    return "".join(out)


def hero(d, photo):
    top = vivid(d["langs"][0][1] if d["langs"] else None, "#3178c6")
    first, _, rest = d["name"].partition(" ")
    fs = min(68, int(520 / (.6 * max(len(first), len(rest), 1))))
    langs = " / ".join(l[0] for l in d["langs"][:3]) or "GitHub"
    stats = [("REPOSITORIES", d["repos_public"] + d["repos_private"]), ("STARS", d["stars"]),
             ("CONTRIBUTIONS", d["contributions"]), ("FOLLOWERS", d["followers"])]
    st = "".join(
        f'<g transform="translate({42 + 240 * i} 490)" font-family="monospace">'
        f'<text fill="#8a9bb9" font-size="10" letter-spacing="2">{k}</text>'
        f'<text y="38" fill="#ecf4ff" font-size="28">{num(v)}</text>'
        f'<circle class="pulser" cx="190" cy="-4" r="3" fill="{top}"/></g>' for i, (k, v) in enumerate(stats))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="570" viewBox="0 0 1000 570" role="img">
<title>{escape(d["name"])} — Living Identity</title>
<defs><linearGradient id="edge"><stop stop-color="{top}"/><stop offset="1" stop-color="#b594ff"/></linearGradient><pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="#8a9bb9" stroke-opacity=".08"/></pattern><pattern id="ascii" width="5" height="7" patternUnits="userSpaceOnUse"><text y="6" font-family="monospace" font-size="7" fill="#ecf4ff">#</text></pattern><radialGradient id="halo"><stop stop-color="{top}" stop-opacity=".16"/><stop offset="1" stop-color="{top}" stop-opacity="0"/></radialGradient></defs>
<style>
@keyframes arrive{{0%,5%{{opacity:0;transform:translateY(18px)}}24%,92%{{opacity:1;transform:translateY(0)}}100%{{opacity:0;transform:translateY(0)}}}}
@keyframes name{{0%,18%{{opacity:0;transform:translateX(-15px)}}34%,92%{{opacity:1;transform:translateX(0)}}100%{{opacity:0}}}}
@keyframes scan{{0%{{transform:translateY(0);opacity:0}}8%{{opacity:.8}}30%{{transform:translateY(330px);opacity:0}}100%{{transform:translateY(330px);opacity:0}}}}
@keyframes orbit{{to{{transform:rotate(360deg)}}}}
@keyframes breathe{{50%{{opacity:.35}}}}
.portrait{{animation:arrive 16s ease-in-out infinite}}.name{{animation:name 16s ease-in-out infinite}}.scan{{animation:scan 16s linear infinite}}.orbit{{transform-origin:790px 250px;animation:orbit 48s linear infinite}}.pulser{{animation:breathe 5s ease-in-out infinite}}
@media(prefers-reduced-motion:reduce){{.portrait,.name,.scan,.orbit,.pulser{{animation:none}}.scan{{display:none}}}}
</style>
<rect width="1000" height="570" rx="24" fill="{BG}"/><rect x="1" y="1" width="998" height="568" rx="23" fill="url(#grid)" stroke="{top}" stroke-opacity=".3"/>
<ellipse cx="790" cy="245" rx="260" ry="245" fill="url(#halo)"/>
<g font-family="monospace" fill="#8a9bb9"><text x="40" y="44" font-size="11" letter-spacing="3">PROFILE / LIVING IDENTITY</text><text x="960" y="44" text-anchor="end" font-size="11">@{escape(d["login"])}</text></g>
<g class="orbit" fill="none" stroke="url(#edge)" stroke-opacity=".5"><circle cx="790" cy="250" r="181" stroke-dasharray="90 28 2 28"/><circle cx="790" cy="250" r="190" stroke-opacity=".15"/></g>
<g transform="translate(630 98)"><g class="portrait" font-family="monospace">{ascii_portrait(photo) if photo is not None else embedded_portrait()}</g><path class="scan" d="M0 0H320" stroke="{top}" stroke-width="2"/></g>
<g class="name"><text x="42" y="122" fill="{top}" font-family="monospace" font-size="11" letter-spacing="4">HELLO, WORLD. I'M</text>
<text x="42" y="205" font-family="monospace" font-weight="900" font-size="{fs}" fill="url(#ascii)" stroke="#ecf4ff" stroke-width=".3">{escape(first)}</text>
<text x="42" y="285" font-family="monospace" font-weight="900" font-size="{fs}" fill="url(#ascii)" stroke="#ecf4ff" stroke-width=".3">{escape(rest)}</text>
<path d="M42 324H170" stroke="url(#edge)" stroke-width="3"/>
<text x="42" y="358" fill="#ecf4ff" font-size="16" font-family="monospace">{escape(langs)}</text>
<text x="42" y="386" fill="#8a9bb9" font-size="12" font-family="monospace">{escape(d["location"])}</text></g>
<path d="M40 451H960" stroke="#8a9bb9" stroke-opacity=".25"/>{st}
<text x="960" y="556" text-anchor="end" fill="#8a9bb9" font-family="monospace" font-size="9">updated {STAMP}</text>
</svg>'''


# ---------------------------------------------------------------- stats ----
def stats(d):
    items = [("REPOSITORIES", d["repos_public"] + d["repos_private"]), ("STARS", d["stars"]),
             ("CONTRIBUTIONS", d["contributions"]), ("FOLLOWERS", d["followers"]),
             ("PUBLIC REPOS", d["repos_public"]), ("PRIVATE REPOS", d["repos_private"]),
             ("COMMITS", d["commits"]), ("PULL REQUESTS", d["prs"])]
    b = ""
    for i, (k, v) in enumerate(items):
        row, col = divmod(i, 4)
        x = 48 + 238 * col
        y = 175 + 140 * row
        b += (f'<g class="reveal" style="animation-delay:{i * .1:.1f}s">'
              f'<text x="{x}" y="{y}" fill="{FG}" font-size="32">{num(v)}</text>'
              f'<text x="{x}" y="{y + 35}" fill="{MUTED}" font-size="11">{k}</text>'
              f'<circle class="pulse" cx="{x + 16}" cy="{y + 95}" r="10" fill="{ACCENT}" fill-opacity=".2" stroke="{ACCENT}"/>'
              f'<path class="flow" stroke-dasharray="14 12" d="M{x + 42} {y + 95}h145" stroke="{ACCENT}" stroke-opacity=".25"/></g>')
    return panel("Momentum, made visible", "PROFILE SIGNAL", "Momentum, made visible", b, d)


# ---------------------------------------------------------------- stack ----
def stack(d):
    total = sum(l[2] for l in d["langs"]) or 1
    top = d["langs"][:8]
    label = "of your code" if d["repos_private"] else "of public code"
    b = ""
    for i, (name, color, size) in enumerate(top):
        row, col = divmod(i, 4)
        x, y = 48 + 238 * col, 141 + 135 * row
        pct = max(1, round(size / total * 100))
        c = vivid(color)
        b += (f'<g class="reveal" style="animation-delay:{i * .12:.2f}s">{icon(name, x + 4, y, 28, color)}'
              f'<text x="{x}" y="{y + 56}" fill="{FG}" font-size="16">{escape(trunc(name, 16))}</text>'
              f'<text x="{x}" y="{y + 79}" fill="{MUTED}" font-size="11">{pct}% {label}</text>'
              f'<path d="M{x} {y + 98}h190" stroke="{MUTED}" stroke-opacity=".2"/>'
              f'<path class="draw" pathLength="1" d="M{x} {y + 98}h{190 * pct / 100:.1f}" stroke="{c}" stroke-width="3"/></g>')
    return panel("The tools behind the work", "TECHNOLOGY SPECTRUM", "The tools behind the work", b, d)


# -------------------------------------------------------------- heatmap ----
def heatmap(d):
    b = ""
    for i, (date, cnt, wd, wi) in enumerate(d["days"]):
        x, y = 48 + 17 * wi, 172 + 30 * wd
        delay = f'-{(i * .21) % 4:.2f}s'
        if cnt == 0:
            b += (f'<circle style="animation-delay:{delay}" cx="{x}" cy="{y}" r="2" fill="{MUTED}" opacity="0.16">'
                  f'<title>{date}: 0 contributions</title></circle>')
        else:
            r = min(9, 3 + .25 * cnt)
            o = min(1, .35 + cnt * .65 / 24)
            b += (f'<circle class="twinkle" style="animation-delay:{delay}" cx="{x}" cy="{y}" r="{r:g}" '
                  f'fill="{ACCENT}" opacity="{o:.3f}"><title>{date}: {cnt} contributions</title></circle>')
    b += (f'<path class="beam" d="M48 392H940" stroke="{ACCENT}" stroke-width="2" stroke-dasharray="80 820"/>'
          f'<text x="48" y="435" fill="{MUTED}" font-size="12">{num(d["contributions"])} contributions · brighter stars mark busier days</text>')
    return panel("Every day leaves a trace", "CONTRIBUTION ENERGY", "Every day leaves a trace", b, d)


# ----------------------------------------------------------- highlights ----
def highlights(d):
    b = ""
    for i, (name, _, _) in enumerate(d["langs"][:3]):
        x = 48 + 310 * i
        sub = "Current focus" if i == 0 else "In the build queue"
        b += (f'<g class="reveal" style="animation-delay:{i * .2:.1f}s">'
              f'<text x="{x}" y="165" fill="{ACCENT}" font-size="36">{i + 1:02d}</text>'
              f'<path class="draw" pathLength="1" style="animation-delay:{i * .7:.1f}s" d="M{x} 195h260" stroke="{ACCENT}" stroke-opacity=".3"/>'
              f'<text x="{x}" y="236" fill="{FG}" font-size="19">{escape(trunc(name, 20))}</text>'
              f'<text x="{x}" y="273" fill="{MUTED}" font-size="13">{sub}</text></g>')
    return panel("Ideas taking shape", "CURRENT FOCUS", "Ideas taking shape", b, d)


# ------------------------------------------------------------- projects ----
def month(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%b %Y")


def sub(f):
    return f'{f["lang"] or "Repository"}  ·  {f["stars"]} stars'


def constellation(d):
    fs = d["featured"][:5]
    n = len(fs)
    if not n:
        return panel("A universe of work", "PROJECT CONSTELLATION", "A universe of work",
                     f'<text x="500" y="250" text-anchor="middle" fill="{MUTED}" font-size="13">No public repositories yet</text>', d)
    fs = sorted(fs, key=lambda f: -f["stars"])
    xs = [500] if n == 1 else [150 + 700 * i / (n - 1) for i in range(n)]
    gap = 700 / max(1, n - 1) if n > 1 else 400
    b = ""
    pts = []
    for i, f in enumerate(fs):
        cx = xs[i]
        cy = 240 if n == 1 else 240 + (-35 if i % 2 == 0 else 35)
        pts.append((cx, cy))
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        b += f'<path class="flow" d="M{x1:.0f} {y1}L{x2:.0f} {y2}" stroke="{ACCENT}" stroke-opacity=".25" stroke-dasharray="8 12"/>'
    for i, f in enumerate(fs):
        cx, cy = pts[i]
        col = vivid(f["color"])
        r = 60 if n == 1 else 34 + min(20, f["stars"] * 2)
        ts = 18 if n == 1 else 13
        maxc = int(min(26, (gap * .95) / (ts * .6))) if n > 1 else 26
        b += (f'<g class="reveal" style="animation-delay:{i * .15:.2f}s">'
              f'<circle class="orbit" style="transform-origin:{cx:.0f}px {cy}px" stroke-dasharray="22 12" cx="{cx:.0f}" cy="{cy}" r="{r + 12}" fill="none" stroke="{col}" stroke-opacity=".3"/>'
              f'<circle class="pulse" style="animation-delay:{i * .5}s" cx="{cx:.0f}" cy="{cy}" r="{r}" fill="{col}" fill-opacity=".18" stroke="{col}"/>'
              f'{icon(f["lang"] or "", round(cx - 13), cy - 13, 26, f["color"], 6.5)}'
              f'<text x="{cx:.0f}" y="{cy + r + 36}" text-anchor="middle" fill="{FG}" font-size="{ts}">{escape(trunc(f["name"].upper(), maxc))}</text>'
              f'<text x="{cx:.0f}" y="{cy + r + 57}" text-anchor="middle" fill="{MUTED}" font-size="11">{escape(f["lang"] or "Repository")} · {f["stars"]} stars</text></g>')
    return panel("A universe of work", "PROJECT CONSTELLATION", "A universe of work", b, d)


def timeline(d):
    fs = sorted(d["featured"][:5], key=lambda f: f["created"])
    n = len(fs)
    if not n:
        return panel("Where the work went next", "PROJECT LAUNCH SEQUENCE", "Where the work went next",
                     f'<text x="40" y="450" fill="{MUTED}" font-size="12">No public repositories yet</text>', d)
    xs = [120] if n == 1 else [120 + 760 * i / (n - 1) for i in range(n)]
    gap = 760 / max(1, n - 1) if n > 1 else 760
    b = f'<path d="M70 265H930" stroke="{MUTED}" stroke-opacity=".18" stroke-width="1"/>'
    for i, f in enumerate(fs):
        x = xs[i]
        col = vivid(f["color"])
        maxc = int(min(22, (gap * .92) / (17 * .6))) if n > 1 else 22
        desc = f["desc"] or (f["lang"] or "Repository")
        b += (f'<g class="reveal" style="animation-delay:{i * .2:.1f}s">'
              f'<circle class="orbit" style="transform-origin:{x:.0f}px 265px" cx="{x:.0f}" cy="265" r="30" fill="{col}" fill-opacity=".18" stroke="{col}" stroke-width="2" stroke-dasharray="18 9"/>'
              f'<circle class="pulser" cx="{x:.0f}" cy="265" r="8" fill="{col}"/>'
              f'{icon(f["lang"] or "", round(x - 12), 253, 24, f["color"], 6)}'
              f'<text x="{x:.0f}" y="167" text-anchor="middle" fill="{MUTED}" font-size="10">{i + 1:02d}  /  {month(f["created"])}</text>'
              f'<text x="{x:.0f}" y="194" text-anchor="middle" fill="{FG}" font-size="17">{escape(trunc(f["name"].upper(), maxc))}</text>'
              f'<text x="{x:.0f}" y="216" text-anchor="middle" fill="{MUTED}" font-size="11">{escape(trunc(desc, max(8, int(maxc * 1.4))))}</text>'
              f'<text x="{x:.0f}" y="236" text-anchor="middle" fill="{col}" font-size="10">{escape(f["lang"] or "Repository")}  ·  {f["stars"]} stars</text></g>')
    b += (f'<path d="M40 420H960" stroke="{ACCENT}" stroke-opacity=".25" stroke-dasharray="2 14"/>'
          f'<text x="40" y="450" text-anchor="start" fill="{MUTED}" font-size="12">{n} featured repositories · follow the line from first signal to latest motion</text>')
    return panel("Project launch sequence", "PROJECT LAUNCH SEQUENCE", "Where the work went next", b, d)


# --------------------------------------------------------------- social ----
GLOBE = ("M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm0 2c1.4 1.6 2.4 3.7 2.8 6H9.2C9.6 7.7 10.6 5.6 12 4z"
         "M4.3 10h3c-.1.6-.1 1.3-.1 2s0 1.4.1 2h-3a8 8 0 0 1 0-4zm4.9 4h5.6c-.4 2.3-1.4 4.4-2.8 6-1.4-1.6-2.4-3.7-2.8-6z"
         "m7.5-2c0-.7 0-1.4-.1-2h3a8 8 0 0 1 0 4h-3c.1-.6.1-1.3.1-2z")


def social(d):
    rows = [("GITHUB", "@" + d["login"], "@github")]
    if d["twitter"]:
        rows.append(("X", "@" + d["twitter"], "@x"))
    for prov, url, disp in d["socials"]:
        p = prov.upper()
        if p in ("TWITTER", "GENERIC") and (p == "TWITTER" or "twitter.com" in url):
            continue
        key = "@" + prov.lower()
        shown = disp or url.rstrip("/").split("/")[-1]
        rows.append((p, trunc(shown, 30), key if key in ICONS else "in" if p == "LINKEDIN" else None))
    if d["website"]:
        rows.append(("WEB", trunc(d["website"].replace("https://", "").replace("http://", "").rstrip("/"), 30), "@web"))
    b = (f'<circle class="pulse" cx="835" cy="230" r="84" fill="{ACCENT}" fill-opacity=".08" stroke="{ACCENT}"/>'
         f'<circle class="orbit" style="transform-origin:835px 230px" stroke-dasharray="45 18" cx="835" cy="230" r="64" fill="none" stroke="{ACCENT}" stroke-opacity=".3"/>')
    for i, (label, val, key) in enumerate(rows[:6]):
        y = 139 + 49 * i
        b += (f'<g class="reveal" style="animation-delay:{i * .15:.2f}s">'
              f'<rect x="48" y="{y}" width="24" height="24" rx="6" fill="{ACCENT}" fill-opacity=".16" stroke="{ACCENT}" stroke-opacity=".58"/>')
        if key == "@web":
            b += f'<path d="{GLOBE}" transform="translate(48 {y})" fill="{ACCENT}"/>'
        elif key in ICONS:
            b += f'<path d="{ICONS[key]}" transform="translate(48 {y})" fill="{ACCENT}"/>'
        else:
            b += f'<text x="60" y="{y + 16}" text-anchor="middle" fill="{ACCENT}" font-weight="900" font-size="11">{escape((key or label[:2]).upper() if key != "in" else "in")}</text>'
        b += (f'<text x="94" y="{y + 18}" fill="{MUTED}" font-size="10">{escape(label)}</text>'
              f'<text x="230" y="{y + 18}" fill="{FG}" font-size="14">{escape(val)}</text></g>')
    return panel("Build the next chapter", "OPEN CHANNEL", "Build the next chapter", b, d)


# ----------------------------------------------------------------- main ----
ICONS.setdefault("@web", GLOBE)


def build(d, photo):
    os.makedirs(OUT, exist_ok=True)
    files = {"hero": hero(d, photo), "stats": stats(d), "stack": stack(d), "heatmap": heatmap(d),
             "highlights": highlights(d), "projects": constellation(d),
             "projects-timeline": timeline(d), "social": social(d)}
    for k, v in files.items():
        with open(os.path.join(OUT, k + ".svg"), "w", encoding="utf-8") as f:
            f.write(v)
    update_featured_work(d)
    return files


if __name__ == "__main__":
    data = fetch()
    build(data, load_photo(data["avatar"]))
    print("built", OUT, "|", data["repos_public"], "public +", data["repos_private"], "private repos,",
          data["stars"], "stars,", data["contributions"], "contributions")
