"""Generate an animated GitHub profile card (card.svg) from live GitHub data.

Env vars:
  GH_USER        GitHub username (default: yahyasami1147)
  GITHUB_TOKEN   token for the API (needed for contribution count + higher rate limit)
  AVATAR_FILE    optional local image to use instead of downloading the avatar
"""
import io
import os
import sys
from html import escape

import requests
from PIL import Image, ImageFilter, ImageOps

USER = os.environ.get("GH_USER", "yahyasami1147")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT", "card.svg")
W, H = 860, 408
CX, CY = 600, 172          # portrait circle centre
LANG_COUNT = 3

HEAD = {"Accept": "application/vnd.github+json"}
if TOKEN:
    HEAD["Authorization"] = f"Bearer {TOKEN}"


def get(url, **kw):
    r = requests.get(url, headers=HEAD, timeout=30, **kw)
    r.raise_for_status()
    return r


def fetch_data():
    user = get(f"https://api.github.com/users/{USER}").json()
    repos, page = [], 1
    while True:
        batch = get(
            f"https://api.github.com/users/{USER}/repos",
            params={"per_page": 100, "page": page, "type": "owner"},
        ).json()
        repos += batch
        if len(batch) < 100:
            break
        page += 1

    stars = sum(r["stargazers_count"] for r in repos)
    langs = {}
    for r in repos:
        if r["fork"] or not r["language"]:
            continue
        langs[r["language"]] = langs.get(r["language"], 0) + 1
    top = [l for l, _ in sorted(langs.items(), key=lambda x: -x[1])[:LANG_COUNT]]

    contributions = None
    if TOKEN:
        q = """query($login:String!){user(login:$login){contributionsCollection{
               contributionCalendar{totalContributions}}}}"""
        try:
            r = requests.post(
                "https://api.github.com/graphql",
                json={"query": q, "variables": {"login": USER}},
                headers=HEAD, timeout=30,
            )
            contributions = (r.json()["data"]["user"]["contributionsCollection"]
                             ["contributionCalendar"]["totalContributions"])
        except Exception as e:  # keep going without it
            print("contributions unavailable:", e, file=sys.stderr)

    return {
        "name": user.get("name") or USER,
        "location": user.get("location") or "",
        "avatar": user["avatar_url"],
        "repos": user["public_repos"],
        "stars": stars,
        "followers": user["followers"],
        "contributions": contributions,
        "langs": top or ["GitHub"],
    }


def load_avatar(url):
    path = os.environ.get("AVATAR_FILE")
    if path:
        return Image.open(path).convert("RGB")
    raw = get(url + ("&" if "?" in url else "?") + "s=400").content
    return Image.open(io.BytesIO(raw)).convert("RGB")


def portrait_dots(img, size=232, step=5):
    """Dot-matrix halftone of the avatar, masked to a circle."""
    img = ImageOps.fit(img, (size, size))
    gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=2).filter(
        ImageFilter.GaussianBlur(1.2))
    small = img.resize((size // step, size // step), Image.BOX)
    gsmall = gray.resize((size // step, size // step), Image.BOX)
    n = size // step
    r_mask = n / 2 - 0.5
    ox, oy = CX - size / 2, CY - size / 2
    dots = []
    for j in range(n):
        for i in range(n):
            if (i - n / 2 + 0.5) ** 2 + (j - n / 2 + 0.5) ** 2 > r_mask ** 2:
                continue
            t = gsmall.getpixel((i, j)) / 255
            if t < 0.12:
                continue
            r, g, b = small.getpixel((i, j))
            warm = 1 if r >= b else 0
            col = "#%02x%02x%02x" % (
                int(150 + 105 * t),
                int(135 + 85 * t * warm + 70 * t * (1 - warm)),
                int(125 + 70 * t * warm + 110 * t * (1 - warm)),
            )
            x, y = ox + i * step + step / 2, oy + j * step + step / 2
            delay = ((i * 7 + j * 13) % 40) / 10
            dots.append(
                f'<circle class="d" style="animation-delay:{delay:.1f}s" '
                f'cx="{x:.1f}" cy="{y:.1f}" r="{0.7 + t * 1.9:.2f}" fill="{col}"/>'
            )
    return "\n".join(dots)


def build_svg(d, dots):
    first, _, rest = d["name"].partition(" ")
    rest = rest or ""
    contrib = f"{d['contributions']:,}" if d["contributions"] is not None else "-"
    stats = [("REPOSITORIES", d["repos"]), ("STARS", d["stars"]),
             ("CONTRIBUTIONS", contrib), ("FOLLOWERS", d["followers"])]
    st = ""
    for i, (label, val) in enumerate(stats):
        x = 36 + i * 191
        st += (f'<g class="fade" style="animation-delay:{0.6 + i * 0.15:.2f}s">'
               f'<text x="{x}" y="346" class="lab">{label}</text>'
               f'<circle class="pulse" cx="{x + 150}" cy="344" r="2.6" fill="#2f7fe0"/>'
               f'<text x="{x}" y="378" class="val">{escape(str(val))}</text></g>\n')
    langs = escape(" / ".join(d["langs"]))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(d["name"])} profile card">
<defs>
<pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="#12203a" stroke-width="0.6"/></pattern>
<pattern id="dotfill" width="3" height="3" patternUnits="userSpaceOnUse"><rect width="3" height="3" fill="#1b2433"/><circle cx="1.5" cy="1.5" r="1.05" fill="#dfe6f0"/></pattern>
<radialGradient id="glow" cx="50%" cy="45%" r="55%"><stop offset="0" stop-color="#0f2342"/><stop offset="1" stop-color="#050a16"/></radialGradient>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#070d1c"/><stop offset="1" stop-color="#040812"/></linearGradient>
<style>
text{{font-family:'SFMono-Regular',Consolas,'Liberation Mono','Courier New',monospace}}
.hello{{font-size:10px;letter-spacing:3.4px;fill:#2f7fe0}}
.name{{font-size:62px;font-weight:700;fill:url(#dotfill);stroke:#8d98ab;stroke-width:.8;paint-order:stroke}}
.langs{{font-size:13px;font-weight:700;fill:#f2f5fa}}
.loc{{font-size:10px;fill:#8591a6}}
.lab{{font-size:8.5px;letter-spacing:2.2px;fill:#6c7a92}}
.val{{font-size:22px;font-weight:700;fill:#f2f5fa}}
.ring1{{transform-origin:{CX}px {CY}px;animation:spin 40s linear infinite}}
.ring2{{transform-origin:{CX}px {CY}px;animation:spin 60s linear infinite reverse}}
.fade{{opacity:0;animation:fade .8s ease-out forwards}}
.slide{{opacity:0;animation:slide .9s ease-out forwards}}
.pulse{{animation:pulse 2.4s ease-in-out infinite}}
.d{{opacity:0;animation:twinkle 5s ease-in-out infinite}}
.scan{{animation:scan 6s ease-in-out infinite}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
@keyframes fade{{to{{opacity:1}}}}
@keyframes slide{{from{{opacity:0;transform:translateX(-14px)}}to{{opacity:1;transform:none}}}}
@keyframes pulse{{50%{{opacity:.25}}}}
@keyframes twinkle{{0%{{opacity:0}}15%,70%{{opacity:1}}85%{{opacity:.55}}100%{{opacity:1}}}}
@keyframes scan{{0%,100%{{transform:translateY(-110px);opacity:0}}20%,80%{{opacity:.5}}50%{{transform:translateY(110px)}}}}
</style>
<clipPath id="pc"><circle cx="{CX}" cy="{CY}" r="122"/></clipPath>
</defs>
<rect width="{W}" height="{H}" rx="14" fill="url(#bg)"/>
<rect width="{W}" height="{H}" rx="14" fill="url(#grid)"/>
<circle cx="{CX}" cy="{CY}" r="122" fill="url(#glow)"/>
<circle cx="{CX}" cy="{CY}" r="146" fill="none" stroke="#1a2a4a"/>
<g class="ring1"><circle cx="{CX}" cy="{CY}" r="140" fill="none" stroke="#5a6aa8" stroke-width="1.4" stroke-dasharray="90 150 40 230" stroke-linecap="round"/></g>
<g class="ring2"><circle cx="{CX}" cy="{CY}" r="131" fill="none" stroke="#2a3a66" stroke-dasharray="3 9"/></g>
<g>{dots}</g>
<g clip-path="url(#pc)"><rect class="scan" x="{CX - 122}" y="{CY - 1}" width="244" height="2" fill="#4a90e8"/></g>
<text x="36" y="55" class="hello slide">HELLO, WORLD. I'M</text>
<text x="36" y="125" class="name slide" style="animation-delay:.15s">{escape(first)}</text>
<text x="36" y="188" class="name slide" style="animation-delay:.3s">{escape(rest)}</text>
<text x="36" y="245" class="langs slide" style="animation-delay:.45s">{langs}</text>
<text x="36" y="265" class="loc slide" style="animation-delay:.55s">{escape(d["location"])}</text>
<line x1="34" y1="316" x2="767" y2="316" stroke="#1a2740"/>
{st}</svg>'''


if __name__ == "__main__":
    data = fetch_data()
    svg = build_svg(data, portrait_dots(load_avatar(data["avatar"])))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print("wrote", OUT, {k: v for k, v in data.items() if k != "avatar"})
