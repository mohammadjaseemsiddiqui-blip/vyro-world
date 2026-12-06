#!/usr/bin/env python3
"""VYRO WORLD — Stage 2 integration build script.

Reads the WS-A..G source data (JSON + media/videos.html + platform/trust/*.md)
and generates the static site under site/. Python stdlib only.

Deterministic: no timestamps are generated; all dates come from the sources.
Re-running must reproduce the same files byte-for-byte.

Usage: python3 build.py   (run from site/)
"""
import json
import re
import shutil
import sys
from datetime import datetime
from html import escape as esc
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent  # project folder (parent of site/)

BUILD_DATE = "6 Dec 2026"  # all source data is dated 6 Dec 2026
FOOTER_LINE = ("Built 6 Dec 2026 from verified source data. "
               "No domain has been purchased yet.")

# ---------------------------------------------------------------- sources
def load_json(rel):
    with open(ROOT / rel, encoding="utf-8") as f:
        return json.load(f)

SHOPPING = load_json("shopping/catalogue.json")
GAMES = load_json("games/catalogue.json")
NEWS = load_json("news/feed.json")
AI_DIR = load_json("media/ai-directory.json")
EVENTS = load_json("marketing/event-calendar.json")

PRODUCTS = SHOPPING["products"]
GAMES_LIST = GAMES["games"]
NEWS_ITEMS = sorted(NEWS["items"], key=lambda i: i.get("published", ""), reverse=True)
TOOLS = AI_DIR["tools"]
EVENTS_LIST = sorted(EVENTS["events"], key=lambda e: (e.get("start") or "", e.get("name") or ""))

# ---------------------------------------------------------------- videos
class VideoParser(HTMLParser):
    """Extract the 37 verified video cards from media/videos.html."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.videos, self.cur = [], None
        self.in_h3 = self.in_p = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "article" and a.get("class") == "card":
            self.cur = {"cat": a.get("data-cat", ""), "title_attr": a.get("data-title", "")}
        elif self.cur is not None and tag == "iframe":
            self.cur["embed"] = a.get("src", "")
            self.cur["iframe_title"] = a.get("title", "")
        elif self.cur is not None and tag == "h3":
            self.in_h3 = True
        elif self.cur is not None and tag == "p":
            self.in_p = True
        elif self.cur is not None and tag == "a" and self.in_p:
            self.cur["watch"] = a.get("href", "")

    def handle_endtag(self, tag):
        if tag == "article" and self.cur is not None:
            self.videos.append(self.cur)
            self.cur = None
        elif tag == "h3":
            self.in_h3 = False
        elif tag == "p":
            self.in_p = False

    def handle_data(self, data):
        if self.cur is None:
            return
        if self.in_h3:
            self.cur["title"] = self.cur.get("title", "") + data
        elif self.in_p:
            self.cur["ptext"] = self.cur.get("ptext", "") + data

def load_videos():
    p = VideoParser()
    p.feed((ROOT / "media/videos.html").read_text(encoding="utf-8"))
    out = []
    for v in p.videos:
        m = re.search(r"(\d{4}-\d{2}-\d{2})", v.get("ptext", ""))
        out.append({
            "cat": v.get("cat", ""),
            "title": v.get("title", v.get("iframe_title", "")).strip(),
            "embed": v.get("embed", ""),
            "watch": v.get("watch", ""),
            "date": m.group(1) if m else "",
        })
    return out

VIDEOS = load_videos()

# ---------------------------------------------------------------- helpers
def fmt_date(iso):
    """'2026-12-06T14:43:39+00:00' -> '6 Dec 2026, 14:43 UTC' (date only if no time)."""
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return d.strftime("%-d %b %Y, %H:%M UTC") if d.hour or d.minute else d.strftime("%-d %b %Y")
    except ValueError:
        return iso[:10]

def fmt_day(iso):
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso).strftime("%-d %b %Y")
    except ValueError:
        return iso[:10]

def initials(name):
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name or "") if w]
    return "".join(w[0] for w in words[:2]).upper() or "?"

# --- price verification badges (binding honesty rules) -------------------
VERIFIED_PRICES = {
    "NX-ETSY-001": ("PRICE VERIFIED — 6 Dec 2026",
                    "Price verified live 6 Dec 2026 — signed-in live-browser checkout check, 19:32 PKT."),
    "NX-WHOP-001": ("PRICE VERIFIED — 6 Dec 2026",
                    "Price re-verified live on the public Whop page, 6 Dec 2026, 14:37 UTC."),
    "NX-GUM-001": ("PRICE VERIFIED — 6 Dec 2026",
                    "Price re-verified live on the public Gumroad page, 6 Dec 2026, 14:37 UTC."),
}

def price_block(p):
    """Returns (price_html, badge_html). Never shows a price without its badge."""
    pid = p.get("product_id", "")
    price = p.get("price")
    if pid in VERIFIED_PRICES:
        label, note = VERIFIED_PRICES[pid]
        price_html = f"<p class=\"price\">${price:,.2f}</p>" if isinstance(price, (int, float)) else ""
        badge = (f"<p><span class=\"badge badge-verified\">{esc(label)}</span></p>"
                 f"<p class=\"note\">{esc(note)}</p>")
        return price_html, badge
    status = p.get("verification_status", "")
    if p.get("store") == "itch.io" or (isinstance(price, (int, float)) and price == 0):
        # Free game, verified live on itch.io 6 Dec 2026 (catalogue verification_status).
        return ("<p class=\"price\">Free</p>",
                "<p><span class=\"badge badge-verified\">VERIFIED LIVE — 6 Dec 2026</span></p>"
                "<p class=\"note\">Free to play — verified live on itch.io, 6 Dec 2026.</p>")
    day = {"verified-2026-12-04": "4 Dec 2026", "verified-2026-12-03": "3 Dec 2026"}.get(status, "3–4 Dec 2026")
    price_html = f"<p class=\"price\">${price:,.2f}</p>" if isinstance(price, (int, float)) else ""
    orig = ""
    if p.get("original_price") and p.get("verified_discount") is not None:
        orig = f" <span class=\"was-price\">was ${p['original_price']:,.2f}</span>"
        price_html = f"<p class=\"price\">${price:,.2f}{orig}</p>"
    badge = (f"<p><span class=\"badge badge-unverified\">UNVERIFIED — last checked {day}, not re-verified</span></p>"
             f"<p class=\"note\">Catalogue price from the {day} store audit. Re-verify on the store page before relying on it.</p>")
    return price_html, badge

# ---------------------------------------------------------------- shell
NAV = [
    ("index.html", "Home"), ("shopping.html", "Shopping"), ("games.html", "Games"),
    ("news.html", "News"), ("media.html", "VYRO Media"), ("directory.html", "AI Directory"),
    ("utilities.html", "Utilities"), ("events.html", "Events"), ("trust.html", "Trust"),
]

THEME_JS = """<script>
(function () {
  var root = document.documentElement;
  try {
    var saved = localStorage.getItem("vyro-theme");
    if (saved === "dark" || saved === "light") root.setAttribute("data-theme", saved);
    else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) root.setAttribute("data-theme", "dark");
  } catch (e) {}
  var btn = document.getElementById("themeBtn");
  if (btn) btn.addEventListener("click", function () {
    var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("vyro-theme", next); } catch (e) {}
  });
})();
</script>"""

def shell(title, desc, current, body, depth=""):
    nav = "".join(
        f"<li><a href=\"{depth}{href}\"{' aria-current=\"page\"' if href == current else ''}>{label}</a></li>"
        for href, label in NAV)
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} | VYRO WORLD</title>
<meta name="description" content="{esc(desc)}">
<link rel="stylesheet" href="{depth}css/main.css">
<link rel="icon" href="{depth}favicon.ico" sizes="any">
<link rel="icon" type="image/svg+xml" href="{depth}favicon.svg">
</head>
<body>
<a class="skip-link" href="#main">Skip to main content</a>
<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="{depth}index.html" aria-label="VYRO WORLD — home">
      <img class="logo-light" src="{depth}img/logo.svg" alt="" width="40" height="40">
      <img class="logo-dark" src="{depth}img/logo-dark.svg" alt="" width="40" height="40">
      <span>VYRO<small>WORLD</small></span>
    </a>
    <div class="header-actions">
      <span class="visitor-note">Browsing as <strong>Visitor</strong> — no account needed</span>
      <button class="btn btn-ghost btn-icon" type="button" id="themeBtn" aria-label="Switch dark / light theme" title="Dark / light theme">◐</button>
    </div>
  </div>
</header>
<nav class="global-nav" aria-label="Global">
  <div class="wrap">
    <ul>
{nav}
    </ul>
  </div>
</nav>
<main id="main">
{body}
</main>
<footer class="site-footer">
  <div class="wrap">
    <div class="footer-grid">
      <div>
        <h3>VYRO WORLD</h3>
        <p>Free-first platform — games, media, AI, shopping, news, utilities &amp; events.</p>
      </div>
      <div>
        <h3>Explore</h3>
        <ul>
          <li><a href="{depth}games.html">Games</a></li>
          <li><a href="{depth}media.html">VYRO Media</a></li>
          <li><a href="{depth}shopping.html">Shopping</a></li>
          <li><a href="{depth}directory.html">AI Directory</a></li>
          <li><a href="{depth}utilities.html">Utilities</a></li>
        </ul>
      </div>
      <div>
        <h3>Platform</h3>
        <ul>
          <li><a href="{depth}news.html">News</a></li>
          <li><a href="{depth}events.html">Events</a></li>
          <li><a href="{depth}trust.html">Trust &amp; legal (drafts)</a></li>
        </ul>
      </div>
      <div>
        <h3>Trust</h3>
        <ul>
          <li><a href="{depth}trust/about-us.html">About us (draft)</a></li>
          <li><a href="{depth}trust/privacy-policy.html">Privacy (draft)</a></li>
          <li><a href="{depth}trust/terms-of-service.html">Terms (draft)</a></li>
          <li><a href="{depth}trust/contact.html">Contact (draft)</a></li>
        </ul>
      </div>
    </div>
    <div class="footer-base">
      <p>© 2026 VYRO WORLD — {esc(FOOTER_LINE)}</p>
    </div>
  </div>
</footer>
{THEME_JS}
</body>
</html>
"""

def section_head(heading, note, hid, level=2):
    return (f"<div class=\"section-head\"><h{level} id=\"{hid}\">{esc(heading)}</h{level}>"
            f"<p>{esc(note)}</p></div>")

def page_section(sec_id, heading, note, inner, level=2):
    return (f"<section class=\"section\" id=\"{sec_id}\" aria-labelledby=\"{sec_id}H\">"
            f"<div class=\"wrap\">{section_head(heading, note, sec_id + 'H', level)}{inner}</div></section>")

# ---------------------------------------------------------------- markdown
def md_inline(text):
    text = esc(text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)(?: \"[^\"]*\")?\)",
                  lambda m: f"<a href=\"{esc(m.group(2))}\">{m.group(1)}</a>", text)
    return text

def _split_pipe_row(line):
    """'| a | b |' -> ['a', 'b']."""
    return [c.strip() for c in line.strip().strip("|").split("|")]

def _is_table_separator(line):
    """True if the line is a pipe-table separator row (|---|---|)."""
    cells = _split_pipe_row(line)
    return bool(cells) and all(re.match(r"^:?-+:?$", c) for c in cells)

def _render_table(block):
    """Pipe-table block (header, separator, body rows) -> <table> HTML.
    The separator row is consumed, never rendered. Cell text goes through
    md_inline, so bold/links work and HTML is escaped."""
    header = _split_pipe_row(block[0])
    rows = [_split_pipe_row(r) for r in block[2:]]
    head = "".join(f"<th>{md_inline(c)}</th>" for c in header)
    body = "".join(
        "<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in row) + "</tr>"
        for row in rows)
    return (f"<table>\n<thead><tr>{head}</tr></thead>\n"
            f"<tbody>\n{body}\n</tbody>\n</table>")

def md_to_html(md_text):
    """Minimal Markdown -> HTML (headings, blockquotes, lists, pipe tables, paragraphs, rules)."""
    lines, out, para, lst = md_text.splitlines(), [], [], None
    def flush_para():
        nonlocal para
        if para:
            out.append("<p>" + md_inline(" ".join(para)) + "</p>")
            para = []
    def close_list():
        nonlocal lst
        if lst:
            out.append(f"</{lst}>")
            lst = None
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        line = raw.rstrip()
        if not line.strip():
            flush_para(); close_list(); continue
        m = re.match(r"^(#{1,3})\s+(.*)$", line)
        if m:
            flush_para(); close_list()
            out.append(f"<h{len(m.group(1)) + 1}>{md_inline(m.group(2))}</h{len(m.group(1)) + 1}>")
            continue
        if line.strip().startswith(">"):
            flush_para(); close_list()
            out.append("<blockquote><p>" + md_inline(line.strip().lstrip(">").strip()) + "</p></blockquote>")
            continue
        if re.match(r"^---+$", line.strip()):
            flush_para(); close_list(); out.append("<hr>"); continue
        if re.match(r"^\s*[-*]\s+", line):
            flush_para()
            if lst != "ul":
                close_list(); out.append("<ul>"); lst = "ul"
            out.append("<li>" + md_inline(re.sub(r"^\s*[-*]\s+", "", line)) + "</li>")
            continue
        if re.match(r"^\s*\d+[.)]\s+", line):
            flush_para()
            if lst != "ol":
                close_list(); out.append("<ol>"); lst = "ol"
            out.append("<li>" + md_inline(re.sub(r"^\s*\d+[.)]\s+", "", line)) + "</li>")
            continue
        if line.strip().startswith("|") and i < len(lines) and _is_table_separator(lines[i]):
            flush_para(); close_list()
            block = [line]
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i].rstrip())
                i += 1
            out.append(_render_table(block))
            continue
        para.append(line.strip())
    flush_para(); close_list()
    return "\n".join(out)

# ---------------------------------------------------------------- shopping
def product_card(p):
    price_html, badge = price_block(p)
    store = p.get("store", "")
    short = p.get("short_name") or p.get("name", "")
    desc = p.get("description", "")
    url = p.get("original_product_url", "")
    disclosure = p.get("affiliate_disclosure", "")
    # Bundle-parts comparison (only NX-GUM-005/006 carry a verified discount):
    # the badge date (3 Dec 2026) is the live price check; the note's 4 Dec 2026
    # date is the Gumroad audit that reported that check. Render both verbatim.
    discount = ""
    if p.get("discount_note") and p.get("verified_discount") is not None:
        discount = f"<p class=\"note\">{esc(p['discount_note'])}</p>"
    return f"""<article class="card" data-searchable>
<div class="thumb product-thumb" aria-hidden="true"><span>{esc(initials(short))}</span><span class="store-badge">{esc(store)}</span></div>
<h3>{esc(short)}</h3>
<p>{esc(desc)}</p>
<p class="meta">{esc(p.get('category', ''))} · {esc(p.get('format', ''))} · {esc(store)}</p>
{price_html}
{badge}
{discount}
<p><a class="btn btn-sm" href="{esc(url)}" target="_blank" rel="noopener">Buy Now on {esc(store)}</a></p>
<p class="note">{esc(disclosure)}</p>
</article>"""

def build_shopping():
    by_store, order = {}, []
    for p in PRODUCTS:
        by_store.setdefault(p.get("store", "Other"), []).append(p)
        if p.get("store", "Other") not in order:
            order.append(p.get("store", "Other"))
    verified = sum(1 for p in PRODUCTS if p.get("product_id") in VERIFIED_PRICES)
    unverified = sum(1 for p in PRODUCTS
                     if p.get("product_id") not in VERIFIED_PRICES
                     and not (p.get("store") == "itch.io" or p.get("price") == 0))
    free_n = sum(1 for p in PRODUCTS if p.get("store") == "itch.io" or p.get("price") == 0)
    intro = (f"<p>{len(PRODUCTS)} digital products from the owner's own stores "
             f"(Etsy, Whop, Gumroad, itch.io). {verified} prices verified 6 Dec 2026, "
             f"{free_n} free games verified live on itch.io 6 Dec 2026, {unverified} prices "
             f"shown with an UNVERIFIED badge (last checked 3–4 Dec 2026). "
             f"No product has a confirmed image, so every product shows an honest "
             f"placeholder (initials + store badge) — no image is guessed or hotlinked. "
             f"VYRO WORLD takes no payment: every Buy Now link goes to the original store, "
             f"and the price you pay is the store checkout price.</p>")
    sections = [page_section("shopping", "Shopping — Digital Products",
                             "All 24 products, grouped by store. Prices carry their verification badge.",
                             intro, 1)]
    for store in order:
        cards = "".join(product_card(p) for p in by_store[store])
        sections.append(page_section(
            "store-" + re.sub(r"[^a-z0-9]+", "-", store.lower()).strip("-"),
            f"{store} — {len(by_store[store])} product(s)",
            f"Products listed on the owner's own {store} store.",
            f"<div class=\"grid cols-3\">{cards}</div>"))
    body = "\n".join(sections)
    return shell("Shopping — Digital Products",
                 "24 digital products from the owner's own Etsy, Whop, Gumroad and itch.io stores. Prices carry their verification badge; Buy Now links go to the original store.",
                 "shopping.html", body)

# ---------------------------------------------------------------- games
def build_games():
    itch = [g for g in GAMES_LIST if g.get("source") == "itch.io"]
    originals = [g for g in GAMES_LIST if g.get("source") == "original"]
    missing_covers = []
    cards = []
    for g in itch:
        cover = g.get("cover") or ""
        cover_path = SITE / "img" / "covers" / Path(cover).name if cover else None
        if cover and cover_path and cover_path.exists():
            thumb = (f"<img class=\"cover-img\" src=\"img/covers/{esc(Path(cover).name)}\" "
                     f"alt=\"Cover art for {esc(g['title'])}\" width=\"630\" height=\"500\">")
        else:
            missing_covers.append(g["title"])
            thumb = f"<div class=\"thumb\">NO COVER — placeholder</div>"
        cards.append(f"""<article class="card" data-searchable>
{thumb}
<h3>{esc(g['title'])}</h3>
<p>{esc(g.get('description', ''))}</p>
<p class="meta">Category: {esc(g.get('category', ''))} · Free · Published {esc(fmt_day(g.get('published', '')))}</p>
<p><a class="btn btn-sm" href="{esc(g.get('url', ''))}" target="_blank" rel="noopener">Play on itch.io</a></p>
<p class="note">Embed not verified — no in-page player. Play on the game's itch.io page.</p>
</article>""")
    orig_cards = []
    for g in originals:
        slug = g["id"]
        desc = {"memory-match": "Original VYRO WORLD game, built from scratch 6 Dec 2026. Flip cards and match all 8 pairs.",
                "snake-arcade": "Original VYRO WORLD game, built from scratch 6 Dec 2026. Eat the food, grow, don't hit the wall."}.get(slug, g.get("description", ""))
        orig_cards.append(f"""<article class="card" data-searchable>
<div class="thumb green">ORIGINAL</div>
<h3>{esc(g['title'])}</h3>
<p>{esc(desc)}</p>
<p class="meta">Category: {esc(g.get('category', ''))} · Free · Original — plays on this site</p>
<p><a class="btn btn-sm" href="games-original/{esc(slug)}/index.html">Play now</a></p>
</article>""")
    intro = (f"<p>{len(GAMES_LIST)} games: {len(itch)} free browser games published on the owner's "
             f"itch.io account (jaseem-siddiqui.itch.io) and {len(originals)} original games built "
             f"for this platform that play here. Categories are browsing aids assigned from titles, "
             f"not itch.io tags. No ratings, download counts or player counts are "
             f"shown — none are verified. Embed status is UNVERIFIED for all {len(itch)} itch.io "
             f"games, so there are no in-page itch.io players; each game links out to its itch.io page.</p>")
    body = "\n".join([
        page_section("games", "Games", "21 games — 19 free on itch.io, 2 originals that play here.", intro, 1),
        page_section("itch", f"itch.io Games — {len(itch)}",
                     "Free browser games. Real covers from the catalogue; a game with no cover would show a placeholder.",
                     f"<div class=\"grid cols-3\">{''.join(cards)}</div>"),
        page_section("originals", f"Original Games — {len(originals)}",
                     "Built from scratch for VYRO WORLD. No libraries, no copied assets, no external requests.",
                     f"<div class=\"grid cols-3\">{''.join(orig_cards)}</div>"),
    ])
    return shell("Games", "21 games — 19 free browser games on itch.io and 2 original games that play on this site.",
                 "games.html", body), missing_covers

# ---------------------------------------------------------------- news
def build_news():
    shown = NEWS_ITEMS[:60]
    cats = sorted({i.get("category", "Uncategorised") for i in shown})
    buttons = "".join(
        f"<button class=\"filter-btn\" type=\"button\" data-cat=\"{esc(c)}\" aria-pressed=\"{'true' if c == 'All' else 'false'}\">{esc(c)}</button>"
        for c in ["All"] + cats)
    cards = []
    for i in shown:
        summary = i.get("summary") or "No summary provided by the feed."
        cards.append(f"""<article class="card news-card" data-searchable data-cat="{esc(i.get('category', ''))}">
<h3><a href="{esc(i.get('url', ''))}" target="_blank" rel="noopener">{esc(i.get('title', ''))}</a></h3>
<p class="meta">{esc(i.get('source', ''))} · {esc(fmt_date(i.get('published', '')))} · {esc(i.get('category', ''))}</p>
<p>{esc(summary)}</p>
<p class="source"><a href="{esc(i.get('url', ''))}" target="_blank" rel="noopener">Read at {esc(i.get('source', ''))} →</a></p>
</article>""")
    meta = NEWS.get("meta", {})
    intro = (f"<p>Headlines from {meta.get('feeds_ok', '')} verified public RSS feeds, fetched "
             f"{fmt_date(meta.get('fetched_at', ''))}. Showing the latest {len(shown)} of "
             f"{meta.get('items_after_dedup', len(NEWS_ITEMS))} items in the feed — the full feed is "
             f"the source data (news/feed.json); this page does not claim to show all of it. "
             f"Every story links to its original publisher. Nothing here is written by the platform "
             f"and no story is invented.</p>")
    controls = (f"<div class=\"filter-row\" role=\"group\" aria-label=\"Filter by category\">{buttons}</div>"
                f"<p class=\"note\" id=\"newsCount\" aria-live=\"polite\"></p>")
    js = """<script>
(function () {
  var cards = Array.prototype.slice.call(document.querySelectorAll(".news-card"));
  var btns = Array.prototype.slice.call(document.querySelectorAll(".filter-btn"));
  var count = document.getElementById("newsCount");
  function apply(cat) {
    var shown = 0;
    cards.forEach(function (c) {
      var hit = cat === "All" || c.getAttribute("data-cat") === cat;
      c.style.display = hit ? "" : "none";
      if (hit) shown++;
    });
    count.textContent = shown + " of " + cards.length + " stories shown (category: " + cat + ").";
    btns.forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-cat") === cat ? "true" : "false"); });
  }
  btns.forEach(function (b) { b.addEventListener("click", function () { apply(b.getAttribute("data-cat")); }); });
  apply("All");
})();
</script>"""
    body = page_section("news", "News",
                        f"Latest {len(shown)} of {len(NEWS_ITEMS)} feed items. Filter by category.",
                        intro + controls + f"<div class=\"grid cols-3\">{''.join(cards)}</div>", 1) + js
    return shell("News", "Latest headlines from verified public RSS feeds — every story links to its original publisher.",
                 "news.html", body)

# ---------------------------------------------------------------- media
def build_media():
    cats = sorted({v["cat"] for v in VIDEOS})
    buttons = "".join(
        f"<button class=\"filter-btn\" type=\"button\" data-cat=\"{esc(c)}\" aria-pressed=\"{'true' if c == 'All' else 'false'}\">{esc(c)}</button>"
        for c in ["All"] + cats)
    cards = []
    for v in VIDEOS:
        cards.append(f"""<article class="card video-card" data-searchable data-cat="{esc(v['cat'])}">
<iframe src="{esc(v['embed'])}" title="{esc(v['title'])}" loading="lazy" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen></iframe>
<h3>{esc(v['title'])}</h3>
<p class="meta">{esc(v['cat'])} · {esc(fmt_day(v['date']))} · Muhammad Jaseem Siddiqui on YouTube</p>
<p><a href="{esc(v['watch'])}" target="_blank" rel="noopener">Watch on YouTube →</a></p>
</article>""")
    intro = (f"<p>{len(VIDEOS)} verified published Shorts from Muhammad Jaseem Siddiqui on YouTube "
             f"(<a href=\"https://www.youtube.com/@muhammadjaseemsiddiqui\" target=\"_blank\" rel=\"noopener\">"
             f"@muhammadjaseemsiddiqui</a>). Official youtube-nocookie embeds only; fan edits are "
             f"labelled as fan edits. No view or subscriber counts are claimed — none are verified.</p>")
    controls = (f"<div class=\"filter-row\" role=\"group\" aria-label=\"Filter by category\">{buttons}</div>"
                f"<p class=\"note\" id=\"videoCount\" aria-live=\"polite\"></p>")
    js = """<script>
(function () {
  var cards = Array.prototype.slice.call(document.querySelectorAll(".video-card"));
  var btns = Array.prototype.slice.call(document.querySelectorAll(".filter-btn"));
  var count = document.getElementById("videoCount");
  function apply(cat) {
    var shown = 0;
    cards.forEach(function (c) {
      var hit = cat === "All" || c.getAttribute("data-cat") === cat;
      c.style.display = hit ? "" : "none";
      if (hit) shown++;
    });
    count.textContent = shown + " of " + cards.length + " videos shown (category: " + cat + ").";
    btns.forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-cat") === cat ? "true" : "false"); });
  }
  btns.forEach(function (b) { b.addEventListener("click", function () { apply(b.getAttribute("data-cat")); }); });
  apply("All");
})();
</script>"""
    body = page_section("media", "VYRO Media",
                        f"{len(VIDEOS)} verified Shorts — official YouTube embeds only.",
                        intro + controls + f"<div class=\"grid cols-3\">{''.join(cards)}</div>", 1) + js
    return shell("VYRO Media", "37 verified Shorts from Muhammad Jaseem Siddiqui on YouTube — official embeds only.",
                 "media.html", body)

# ---------------------------------------------------------------- directory
def build_directory():
    by_cat, order = {}, []
    for t in TOOLS:
        by_cat.setdefault(t.get("category", "Other"), []).append(t)
        if t.get("category", "Other") not in order:
            order.append(t.get("category", "Other"))
    intro = (f"<p>{len(TOOLS)} AI tools, each with its official URL checked 6 Dec 2026. "
             f"Exact prices are intentionally not recorded — prices change; check the official "
             f"pricing page linked for each tool. {esc(AI_DIR.get('coverage_gap', ''))}</p>")
    sections = [page_section("directory", "AI Directory",
                             f"{len(TOOLS)} tools, official URLs checked 6 Dec 2026. No HR-specific tool verified yet.",
                             intro, 1)]
    for cat in order:
        cards = []
        for t in by_cat[cat]:
            cards.append(f"""<article class="card" data-searchable>
<h3><a href="{esc(t.get('website', ''))}" target="_blank" rel="noopener">{esc(t.get('name', ''))}</a></h3>
<p>{esc(t.get('purpose', ''))}</p>
<p class="meta">{esc(t.get('features', ''))}</p>
<p class="meta">Free tier: {esc(t.get('free_tier', ''))}</p>
<p class="note">{esc(t.get('verification', ''))}</p>
</article>""")
        sections.append(page_section("cat-" + re.sub(r"[^a-z0-9]+", "-", cat.lower()).strip("-"),
                                 cat, f"{len(by_cat[cat])} tool(s).",
                                 f"<div class=\"grid cols-3\">{''.join(cards)}</div>"))
    return shell("AI Directory", "33 AI tools with verified official URLs, checked 6 Dec 2026.",
                 "directory.html", "\n".join(sections))

# ---------------------------------------------------------------- utilities
UTILITIES = [
    ("qr-generator", "QR Code Generator", "Turn any text or URL into a QR code image.",
     "QR image rendered by the free public api.qrserver.com service (no key, no account). Requires internet."),
    ("percentage-calculator", "Percentage Calculator", "X% of Y, X is what % of Y, and percentage change.",
     "Works offline."),
    ("currency-converter", "Currency Converter", "Currency conversion with live free rates and a dated static fallback.",
     "Live rates from open.er-api.com (no key); a clearly-labelled dated static fallback is used if offline."),
    ("invoice-generator", "Invoice Generator", "Line items, tax, totals — print or save as PDF.",
     "Nothing is uploaded; works offline."),
    ("resume-builder", "Resume Builder", "Fill in your details, get a clean resume preview, print or save as PDF.",
     "Nothing is uploaded; works offline."),
]

def build_utilities():
    cards = []
    for slug, name, desc, note in UTILITIES:
        cards.append(f"""<article class="card" data-searchable>
<h3><a href="utilities/{esc(slug)}/index.html">{esc(name)}</a></h3>
<p>{esc(desc)}</p>
<p class="note">{esc(note)}</p>
</article>""")
    intro = ("<p>Five free tools. No signup, no cost, no accounts. The QR and currency tools need "
             "internet (they use the free public services named on each card); the rest work offline.</p>")
    body = page_section("utilities", "Free Utilities",
                        "5 free tools — no signup, no cost, no accounts.",
                        intro + f"<div class=\"grid cols-3\">{''.join(cards)}</div>", 1)
    return shell("Free Utilities", "Five free tools: QR code generator, percentage calculator, currency converter, invoice generator, resume builder.",
                 "utilities.html", body)

# ---------------------------------------------------------------- events
STATUS_LABEL = {
    "verified": "VERIFIED", "fixed": "FIXED DATE", "verified_secondary": "1 SOURCE",
    "lunar_expected": "LUNAR — EXPECTED", "expected": "EXPECTED — TBA",
}
STATUS_CLASS = {
    "verified": "badge-verified", "fixed": "badge-fixed", "verified_secondary": "badge-warn",
    "lunar_expected": "badge-warn", "expected": "badge-unverified",
}

def build_events():
    rows = []
    for ev in EVENTS_LIST:
        st = ev.get("status", "")
        dates = fmt_day(ev.get("start", ""))
        if ev.get("end") and ev.get("end") != ev.get("start"):
            dates += " – " + fmt_day(ev.get("end"))
        if not dates:
            dates = "Date TBA" + (f" — expected {esc(ev['expected_window'])}" if ev.get("expected_window") else "")
        loc = f" · {esc(ev['location'])}" if ev.get("location") else ""
        countries = ", ".join(ev.get("countries", []))
        rows.append(f"""<article class="card" data-searchable>
<h3>{esc(ev.get('name', ''))}</h3>
<p class="meta">{esc(dates)}{loc} · {esc(ev.get('category', ''))} · {esc(countries)}</p>
<p><span class="badge {STATUS_CLASS.get(st, 'badge-unverified')}">{esc(STATUS_LABEL.get(st, st.upper()))}</span></p>
<p class="note">{esc(ev.get('source', ''))}</p>
</article>""")
    key = EVENTS.get("status_key", {})
    legend = "<ul>" + "".join(
        f"<li><strong>{esc(STATUS_LABEL.get(k, k))}:</strong> {esc(v)}</li>"
        for k, v in key.items()) + "</ul>"
    counts = {s: sum(1 for e in EVENTS_LIST if e.get("status") == s) for s in STATUS_LABEL}
    intro = (f"<p>{len(EVENTS_LIST)} events. Verified: {counts['verified']} · Fixed dates: {counts['fixed']} · "
             f"1 source: {counts['verified_secondary']} · Lunar-expected: {counts['lunar_expected']} · "
             f"Expected (TBA): {counts['expected']}. An EXPECTED or TBA event is a planning watch item only — "
             f"never presented as confirmed.</p><h3>What each status means</h3>" + legend)
    body = page_section("events", "Events",
                        f"{len(EVENTS_LIST)} events with their verification status shown.",
                        intro + f"<div class=\"grid cols-3\">{''.join(rows)}</div>", 1)
    return shell("Events", "65 events with verification status — verified, fixed, 1-source, lunar-expected or expected (TBA).",
                 "events.html", body)

# ---------------------------------------------------------------- trust
TRUST_PAGES = [
    ("about-us", "About Us"), ("affiliate-disclosure", "Affiliate Disclosure"),
    ("attribution-code", "Public Attribution & Disclosure Code"),
    ("community-guidelines", "Community Guidelines"), ("contact", "Contact"),
    ("cookie-policy", "Cookie Policy"), ("copyright-policy", "Copyright Policy"),
    ("creator-charter", "Creator Charter"), ("privacy-policy", "Privacy Policy"),
    ("reporting-complaints", "Reporting & Complaints"), ("terms-of-service", "Terms of Service"),
]

def build_trust():
    items = []
    for slug, title in TRUST_PAGES:
        items.append(f"""<article class="card" data-searchable>
<h3><a href="trust/{esc(slug)}.html">{esc(title)}</a></h3>
<p class="note"><span class="badge badge-unverified">DRAFT — NOT FOR PUBLICATION</span> Requires legal review before publish.</p>
</article>""")
    intro = ("<p>All 11 trust and legal pages are <strong>drafts</strong> written 6 Dec 2026. "
             "None has been reviewed by a lawyer. Do not treat any of them as published legal text "
             "until the owner has approved the final wording and a legal review has been completed. "
             "No fact on these pages about traffic, users, revenue, awards or partnerships is verified — none is claimed.</p>")
    body = page_section("trust", "Trust & Legal — Drafts",
                        "11 draft pages. DRAFT + legal review required on every page.",
                        intro + f"<div class=\"grid cols-3\">{''.join(items)}</div>", 1)
    return shell("Trust & Legal", "11 draft trust and legal pages — not for publication until legal review.",
                 "trust.html", body)

def build_trust_pages():
    out = {}
    for slug, title in TRUST_PAGES:
        md = (ROOT / "platform/trust" / f"{slug}.md").read_text(encoding="utf-8")
        html_body = md_to_html(md)
        # Rewrite .md links to the converted .html siblings.
        html_body = re.sub(r'href="([a-z0-9-]+)\.md"', r'href="\1.html"', html_body)
        banner = ("<div class=\"callout\" role=\"note\"><p><strong>DRAFT — NOT FOR PUBLICATION.</strong> "
                  "This page is an original draft written for VYRO WORLD on 6 Dec 2026. It has not been "
                  "reviewed by a lawyer. Do not publish it until the owner has approved the final text "
                  "and a legal review has been completed.</p></div>")
        body = (f"<section class=\"section\" aria-labelledby=\"trustH\"><div class=\"wrap\">"
                f"<h1 id=\"trustH\">{esc(title)}</h1>{banner}"
                f"<div class=\"trust-body\">{html_body}</div>"
                f"<p><a href=\"../trust.html\">← All trust &amp; legal pages</a></p>"
                f"</div></section>")
        out[slug] = shell(f"{title} (Draft)", f"{title} — DRAFT, requires legal review before publish.",
                          "trust.html", body, depth="../")
    return out

# ---------------------------------------------------------------- homepage
def build_homepage():
    ticker_items = NEWS_ITEMS[:3]
    ticker = " · ".join(
        f"{esc(i.get('title', ''))} — {esc(i.get('source', ''))}, {esc(fmt_day(i.get('published', '')[:10]))}"
        for i in ticker_items)
    hero_counts = (f"{len(PRODUCTS)} products · {len(GAMES_LIST)} games · {len(NEWS_ITEMS)} news items · "
                   f"{len(TOOLS)} AI tools · {len(VIDEOS)} videos · {len(UTILITIES)} utilities · {len(EVENTS_LIST)} events")

    # Latest headlines (5)
    news_cards = "".join(
        f"""<article class="card" data-searchable>
<h3><a href="{esc(i.get('url', ''))}" target="_blank" rel="noopener">{esc(i.get('title', ''))}</a></h3>
<p class="meta">{esc(i.get('source', ''))} · {esc(fmt_date(i.get('published', '')))} · {esc(i.get('category', ''))}</p>
<p>{esc(i.get('summary') or 'No summary provided by the feed.')}</p>
</article>""" for i in NEWS_ITEMS[:5])

    # Featured games: first 4 itch.io games with real covers
    game_cards = ""
    for g in [x for x in GAMES_LIST if x.get("source") == "itch.io"][:4]:
        cover = g.get("cover") or ""
        thumb = (f"<img class=\"cover-img\" src=\"img/covers/{esc(Path(cover).name)}\" "
                 f"alt=\"Cover art for {esc(g['title'])}\" width=\"630\" height=\"500\">"
                 if cover and (SITE / "img" / "covers" / Path(cover).name).exists()
                 else "<div class=\"thumb\">NO COVER — placeholder</div>")
        game_cards += f"""<article class="card" data-searchable>
{thumb}
<h3>{esc(g['title'])}</h3>
<p>{esc(g.get('description', ''))}</p>
<p class="meta">{esc(g.get('category', ''))} · Free</p>
<p><a class="btn btn-sm" href="{esc(g.get('url', ''))}" target="_blank" rel="noopener">Play on itch.io</a></p>
</article>"""
    game_cards += """<article class="card" data-searchable>
<div class="thumb green">ORIGINAL</div>
<h3>2 original games play here</h3>
<p>Memory Match and Snake Arcade — built from scratch for VYRO WORLD, no download needed.</p>
<p><a class="btn btn-sm" href="games.html#originals">See original games</a></p>
</article>"""

    # Featured products: the 3 price-verified + 1 unverified example
    featured_ids = ["NX-ETSY-001", "NX-WHOP-001", "NX-GUM-001", "NX-WHOP-002"]
    prod_cards = "".join(product_card(next(p for p in PRODUCTS if p["product_id"] == pid))
                         for pid in featured_ids)

    # AI tools (3)
    tool_cards = "".join(
        f"""<article class="card" data-searchable>
<h3><a href="{esc(t.get('website', ''))}" target="_blank" rel="noopener">{esc(t.get('name', ''))}</a></h3>
<p>{esc(t.get('purpose', ''))}</p>
<p class="meta">{esc(t.get('category', ''))} · Free tier: {esc(t.get('free_tier', ''))}</p>
</article>""" for t in TOOLS[:3])

    # Latest VYRO videos (3, link cards — no embeds on the homepage)
    video_cards = "".join(
        f"""<article class="card" data-searchable>
<h3>{esc(v['title'])}</h3>
<p class="meta">{esc(v['cat'])} · {esc(fmt_day(v['date']))} · Muhammad Jaseem Siddiqui on YouTube</p>
<p><a class="btn btn-sm" href="{esc(v['watch'])}" target="_blank" rel="noopener">Watch on YouTube</a></p>
</article>""" for v in VIDEOS[:3])

    # Utilities (5)
    util_cards = "".join(
        f"""<article class="card" data-searchable>
<h3><a href="utilities/{esc(slug)}/index.html">{esc(name)}</a></h3>
<p>{esc(desc)}</p>
</article>""" for slug, name, desc, _ in UTILITIES)

    # Upcoming events: next 3 by start date on/after 6 Dec 2026
    upcoming = [e for e in EVENTS_LIST if (e.get("start") or "") >= "2026-12-06"][:3]
    event_cards = "".join(
        f"""<article class="card" data-searchable>
<h3>{esc(e.get('name', ''))}</h3>
<p class="meta">{esc(fmt_day(e.get('start', '')))}{(' – ' + esc(fmt_day(e.get('end')))) if e.get('end') and e['end'] != e.get('start') else ''} · {esc(e.get('category', ''))}</p>
<p><span class="badge {STATUS_CLASS.get(e.get('status', ''), 'badge-unverified')}">{esc(STATUS_LABEL.get(e.get('status', ''), e.get('status', '').upper()))}</span></p>
</article>""" for e in upcoming)

    # Newest games by published date (3)
    newest = sorted(GAMES_LIST, key=lambda g: g.get("published", ""), reverse=True)[:3]
    launch_cards = "".join(
        f"""<article class="card" data-searchable>
<h3>{esc(g['title'])}</h3>
<p>{esc(g.get('description', ''))}</p>
<p class="meta">Published {esc(fmt_day(g.get('published', '')))} · {esc(g.get('category', ''))} · Free</p>
</article>""" for g in newest)

    search_js = """<script>
(function () {
  var form = document.getElementById("searchForm");
  var input = document.getElementById("q");
  var status = document.getElementById("searchStatus");
  var items = Array.prototype.slice.call(document.querySelectorAll("[data-searchable]"));
  function runSearch() {
    var term = input.value.trim().toLowerCase();
    var shown = 0;
    items.forEach(function (el) {
      var hit = !term || el.textContent.toLowerCase().indexOf(term) !== -1;
      el.style.display = hit ? "" : "none";
      if (hit) shown++;
    });
    status.textContent = term
      ? shown + " of " + items.length + " cards on this page match \\"" + input.value.trim() + "\\". This searches this page only."
      : "";
  }
  form.addEventListener("submit", function (e) { e.preventDefault(); runSearch(); });
  input.addEventListener("input", runSearch);
})();
</script>"""

    body = f"""
<div class="ticker" role="status" aria-label="Latest headlines">
  <div class="wrap">
    <strong>LATEST</strong>
    <p>{ticker}</p>
  </div>
</div>
<section class="hero" aria-labelledby="heroTitle">
  <div class="wrap">
    <h1 id="heroTitle">One world for games, media, AI, software, shopping &amp; learning.</h1>
    <p>Free-first. {esc(hero_counts)}. YOUR WORLD. UNLIMITED POSSIBILITIES. Everything below is real data from the verified sources, dated 6 Dec 2026; anything still placeholder is labelled PLACEHOLDER.</p>
    <form class="searchbar" role="search" id="searchForm" aria-label="Search this page">
      <label for="q" class="visually-hidden" style="position:absolute;left:-9999px">Search the cards on this page</label>
      <input type="search" id="q" name="q" placeholder="Search games, products, videos, news, tools…" autocomplete="off">
      <button class="btn" type="submit">Search</button>
    </form>
    <p class="note" id="searchStatus" aria-live="polite" style="color:#fff"></p>
    <p><a class="btn" href="games.html">Explore games</a> <a class="btn btn-ghost" href="shopping.html">Browse products</a></p>
  </div>
</section>
""" + "\n".join([
        page_section("headlines", "Latest Headlines", "Real news from the verified feed — latest 5 of 854 items.",
                     f"<div class=\"grid cols-3\">{news_cards}</div><p><a class=\"btn btn-ghost btn-sm\" href=\"news.html\">All news — latest 60 of 854</a></p>"),
        page_section("games", "Featured Games", f"{len(GAMES_LIST)} games — 19 free on itch.io, 2 originals. Categories are browsing aids assigned from titles, not itch.io tags.",
                     f"<div class=\"grid cols-4\">{game_cards}</div><p><a class=\"btn btn-ghost btn-sm\" href=\"games.html\">All 21 games</a></p>"),
        page_section("vyro", "Latest VYRO Videos", f"{len(VIDEOS)} verified Shorts on YouTube.",
                     f"<div class=\"grid cols-3\">{video_cards}</div><p><a class=\"btn btn-ghost btn-sm\" href=\"media.html\">All 37 videos</a></p>"),
        page_section("products", "Featured Products", "3 prices verified 6 Dec 2026, 5 free games verified live on itch.io 6 Dec 2026, 16 prices shown with an UNVERIFIED badge (last checked 3–4 Dec 2026).",
                     f"<div class=\"grid cols-4\">{prod_cards}</div><p><a class=\"btn btn-ghost btn-sm\" href=\"shopping.html\">All 24 products</a></p>"),
        page_section("ai-tools", "AI Tools", f"{len(TOOLS)} tools, official URLs checked 6 Dec 2026.",
                     f"<div class=\"grid cols-3\">{tool_cards}</div><p><a class=\"btn btn-ghost btn-sm\" href=\"directory.html\">All 33 AI tools</a></p>"),
        page_section("utilities", "Free Utilities", "5 free tools — no signup, no cost, no accounts.",
                     f"<div class=\"grid cols-3\">{util_cards}</div><p><a class=\"btn btn-ghost btn-sm\" href=\"utilities.html\">All 5 utilities</a></p>"),
        page_section("events", "Upcoming Events", "Events with their verification status shown.",
                     f"<div class=\"grid cols-3\">{event_cards}</div><p><a class=\"btn btn-ghost btn-sm\" href=\"events.html\">All 65 events</a></p>"),
        page_section("launches", "Newest Games", "Newest published games, by published date.",
                     f"<div class=\"grid cols-3\">{launch_cards}</div>"),
        page_section("offers", "Latest Offers", "PLACEHOLDER — no offers verified yet.",
                     "<div class=\"callout\"><p><span class=\"badge badge-sample\">PLACEHOLDER</span> No offers, discounts or codes have been verified. Nothing is listed here until a real offer is confirmed.</p></div>"),
        page_section("learning", "Learning Resources", "PLACEHOLDER — not yet curated.",
                     "<div class=\"callout\"><p><span class=\"badge badge-sample\">PLACEHOLDER</span> Learning resources have not been curated yet. No courses or guides are listed here.</p></div>"),
        page_section("community", "Community", "LATER — not a live feature.",
                     "<div class=\"callout\"><p>Community features (profiles, comments, discussions) are <strong>later</strong>: they need a backend and moderation first. There is no community to join yet — no accounts, no posts, no testimonials.</p></div>"),
        page_section("social", "Follow Us", "Only the owner's verified official accounts.",
                     """<ul class="social-row">
<li><a href="https://www.youtube.com/@muhammadjaseemsiddiqui" target="_blank" rel="noopener">YouTube — @muhammadjaseemsiddiqui</a></li>
<li><a href="https://www.instagram.com/muhammadjaseemsiddiqui" target="_blank" rel="noopener">Instagram — @muhammadjaseemsiddiqui</a></li>
</ul>
<p class="note">Subscriber and view counts are not stated — none are verified. No other social accounts are linked yet.</p>"""),
    ]) + search_js
    return shell("VYRO WORLD — Free Games, Products, Videos, News & AI Tools",
                 "VYRO WORLD is a free-first platform: play browser games, discover digital products, watch videos, read the news and use free AI tools — no account needed to browse.",
                 "index.html", body)

# ---------------------------------------------------------------- assets
def subpage_shell(html, depth, current):
    """Inject the standard VYRO shell (header with logo, 9-link global nav,
    footer with the honesty line) into a copied sub-page (utilities /
    original games). depth is "../../" from site/utilities/<slug>/ and
    site/games-original/<slug>/. The <link> goes before the page's own
    inline <style> so the page's own rules win ties; data-theme="light"
    is set so only the light logo shows."""
    nav = "".join(
        f"<li><a href=\"{depth}{href}\"{' aria-current=\"page\"' if href == current else ''}>{label}</a></li>"
        for href, label in NAV)
    header = (
        f"<header class=\"site-header\"><div class=\"wrap header-inner\">"
        f"<a class=\"brand\" href=\"{depth}index.html\" aria-label=\"VYRO WORLD — home\">"
        f"<img class=\"logo-light\" src=\"{depth}img/logo.svg\" alt=\"\" width=\"40\" height=\"40\">"
        f"<img class=\"logo-dark\" src=\"{depth}img/logo-dark.svg\" alt=\"\" width=\"40\" height=\"40\">"
        f"<span>VYRO<small>WORLD</small></span></a>"
        f"<div class=\"header-actions\"><span class=\"visitor-note\">Browsing as <strong>Visitor</strong> — no account needed</span></div>"
        f"</div></header>"
        f"<nav class=\"global-nav\" aria-label=\"Global\"><div class=\"wrap\"><ul>{nav}</ul></div></nav>")
    footer = (
        f"<footer class=\"site-footer\"><div class=\"wrap\">"
        f"<p>© 2026 VYRO WORLD — {esc(FOOTER_LINE)}</p>"
        f"</div></footer>")
    html = html.replace('<html lang="en">', '<html lang="en" data-theme="light">', 1)
    html = html.replace("<style>", f"<link rel=\"icon\" href=\"{depth}favicon.ico\" sizes=\"any\">\n<link rel=\"icon\" type=\"image/svg+xml\" href=\"{depth}favicon.svg\">\n<link rel=\"stylesheet\" href=\"{depth}css/main.css\">\n<style>", 1)
    # QA F3 fix (6 Dec 2026): every sub-page gets the skip link + <main id="main">.
    # Pages with their own <main> (the 2 original games) keep it and gain the id;
    # pages without one (the 5 utilities) get the wrapper around their content.
    # No theme toggle here by design: sub-pages use fixed dark tool styling, so
    # a toggle that changes nothing visible would be a dummy control.
    has_main = "<main" in html
    html = html.replace("<body>", "<body>\n<a class=\"skip-link\" href=\"#main\">Skip to main content</a>\n" + header + ("" if has_main else "\n<main id=\"main\">"), 1)
    if has_main:
        html = html.replace("<main>", '<main id="main">', 1)
    html = html.replace("</body>", ("" if has_main else "</main>") + footer + "\n</body>", 1)
    return html

def copy_assets():
    (SITE / "img" / "covers").mkdir(parents=True, exist_ok=True)
    for name in ("logo.svg", "logo-dark.svg"):
        shutil.copyfile(ROOT / "design" / name, SITE / "img" / name)
    # Favicon (mark only, no wordmark) — SVG + ICO at the site root.
    shutil.copyfile(ROOT / "design" / "favicon.svg", SITE / "favicon.svg")
    shutil.copyfile(ROOT / "design" / "favicon.ico", SITE / "favicon.ico")
    for g in GAMES_LIST:
        cover = g.get("cover")
        if cover:
            src = ROOT / "games" / cover
            if src.exists():
                shutil.copyfile(src, SITE / "img" / "covers" / src.name)
    # Original playable games (self-contained, no external requests)
    for slug in ("memory-match", "snake-arcade"):
        dst = SITE / "games-original" / slug
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(ROOT / "games" / "original" / slug, dst)
        idx = dst / "index.html"
        if idx.exists():
            # WS-C back-link pointed at games/listing.html; in this site it is games.html.
            text = idx.read_text(encoding="utf-8")
            text = text.replace("../../listing.html", "../../games.html")
            text = subpage_shell(text, "../../", "games.html")
            idx.write_text(text, encoding="utf-8")
    # Utilities (self-contained pages; back-link "../" repointed to utilities.html)
    for slug, *_ in UTILITIES:
        dst = SITE / "utilities" / slug
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(ROOT / "media" / "utilities" / slug, dst)
        idx = dst / "index.html"
        if idx.exists():
            text = idx.read_text(encoding="utf-8")
            # Back-link: from site/utilities/<slug>/ the list page is site/utilities.html.
            text = text.replace('href="../"', 'href="../../utilities.html"')
            text = subpage_shell(text, "../../", "utilities.html")
            idx.write_text(text, encoding="utf-8")
    # SEO templates are NOT copied into the built site: there is no real domain
    # yet (decision D-04 pending), so no sitemap.xml / robots.txt ships.
    # The templates stay in platform/seo/ for launch time.

# ---------------------------------------------------------------- css
CSS_ADDITIONS = """
/* --- Stage 2 additions (integration build, 6 Dec 2026) --- */
[data-theme="dark"] .brand img.logo-light { display: none; }
[data-theme="light"] .brand img.logo-dark { display: none; }
.brand img { height: 40px; width: auto; }
.price { font-size: var(--fs-lg); font-weight: 800; color: var(--vyro-ink); margin: 0 0 var(--sp-2); }
.was-price { font-size: var(--fs-sm); font-weight: 400; color: var(--vyro-ink-3); text-decoration: line-through; }
.badge-verified { background: var(--vyro-success); color: #fff; }
.badge-unverified { background: var(--vyro-surface-2); color: var(--vyro-ink-2); border: 1px dashed var(--vyro-danger); }
.badge-fixed { background: var(--vyro-violet); color: #fff; }
.badge-warn { background: var(--vyro-amber); color: #14162b; }
.product-thumb { flex-direction: column; gap: var(--sp-1); }
.product-thumb span:first-child { font-size: var(--fs-2xl); }
.store-badge { font-size: var(--fs-xs); font-weight: 700; letter-spacing: .08em; text-transform: uppercase; background: rgb(255 255 255 / 0.25); padding: 0.1rem 0.5rem; border-radius: 999px; }
.cover-img { display: block; width: 100%; height: auto; border-radius: var(--radius-md); margin-bottom: var(--sp-3); }
.video-card iframe { width: 100%; aspect-ratio: 9/16; border: 0; border-radius: var(--radius-md); display: block; margin-bottom: var(--sp-3); }
.filter-row { display: flex; gap: var(--sp-2); flex-wrap: wrap; margin-bottom: var(--sp-3); }
.filter-btn { padding: var(--sp-1) var(--sp-3); border-radius: 999px; border: 1px solid var(--vyro-border); background: var(--vyro-surface); color: var(--vyro-ink-2); cursor: pointer; font-size: var(--fs-sm); font-weight: 600; }
.filter-btn[aria-pressed="true"] { background: var(--vyro-violet); color: #fff; border-color: var(--vyro-violet); }
.trust-body h2 { font-size: var(--fs-xl); margin-top: var(--sp-6); }
.trust-body h3 { font-size: var(--fs-lg); margin-top: var(--sp-5); }
.trust-body blockquote { background: var(--vyro-surface-2); border-left: 4px solid var(--vyro-amber); margin: var(--sp-4) 0; padding: var(--sp-3) var(--sp-4); border-radius: var(--radius-sm); }
.trust-body blockquote p { margin: 0; }
.news-card h3 a, .card h3 a { color: var(--vyro-ink); text-decoration: none; }
.news-card h3 a:hover, .card h3 a:hover { color: var(--vyro-accent-text); text-decoration: underline; }
.visually-hidden { position: absolute; left: -9999px; }
"""

CSS_TABLE_ADDITIONS = """
/* --- Stage 2 table styles (integration build, 6 Dec 2026) --- */
.trust-body table { width: 100%; border-collapse: collapse; margin: var(--sp-4) 0; font-size: var(--fs-sm); }
.trust-body th, .trust-body td { border: 1px solid var(--vyro-border); padding: var(--sp-2) var(--sp-3); text-align: left; vertical-align: top; }
.trust-body thead th { background: var(--vyro-surface-2); color: var(--vyro-ink); font-weight: 700; }
.trust-body tbody tr:nth-child(even) td { background: var(--vyro-surface-2); }
"""

def extend_css():
    css_path = SITE / "css" / "main.css"
    text = css_path.read_text(encoding="utf-8")
    if "Stage 2 additions" not in text:
        text = text.rstrip() + "\n" + CSS_ADDITIONS
    if "Stage 2 table styles" not in text:
        text = text.rstrip() + "\n" + CSS_TABLE_ADDITIONS
    css_path.write_text(text, encoding="utf-8")

# ---------------------------------------------------------------- main
def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

def main():
    copy_assets()
    extend_css()
    write(SITE / "index.html", build_homepage())
    write(SITE / "shopping.html", build_shopping())
    games_html, missing = build_games()
    write(SITE / "games.html", games_html)
    write(SITE / "news.html", build_news())
    write(SITE / "media.html", build_media())
    write(SITE / "directory.html", build_directory())
    write(SITE / "utilities.html", build_utilities())
    write(SITE / "events.html", build_events())
    write(SITE / "trust.html", build_trust())
    for slug, html in build_trust_pages().items():
        write(SITE / "trust" / f"{slug}.html", html)
    print(f"products={len(PRODUCTS)} games={len(GAMES_LIST)} news_total={len(NEWS_ITEMS)} "
          f"news_shown=60 tools={len(TOOLS)} videos={len(VIDEOS)} utilities={len(UTILITIES)} "
          f"events={len(EVENTS_LIST)} trust_pages={len(TRUST_PAGES)}")
    if missing:
        print("GAMES MISSING COVERS:", missing)
    else:
        print("all itch.io game covers present")

if __name__ == "__main__":
    sys.exit(main())
