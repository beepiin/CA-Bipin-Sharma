#!/usr/bin/env python3
"""
Regenerate static social-share / SEO entry pages for bipin-sharma.com.np.

WHY: The site is a single-page app. Facebook/WhatsApp/X crawlers do not run
its JavaScript, so a shared /post/<slug> or /blogs link used to fall back to
404.html / generic meta with an SVG og:image (which those crawlers ignore),
so no title/description/photo preview appeared.

WHAT THIS DOES (run after ANY blog/tool/page publish or edit):
  1. Parses blog cards, VIEW_META and TOOL_META out of index.html.
  2. Writes a static copy of the app per route with correct static
     <title>, meta description, canonical, Open Graph and Twitter tags:
       blogs/ tools/ contact/ privacy/ about/ disclaimer/
       post/<slug>/  tool/<slug>/
     Users still get the full SPA (route is read from the pathname);
     crawlers read the static meta. Clean URLs, GA4 and the
     ads-only-on-blogs/tools rule are unchanged.
  3. og:image is a real JPEG: per-post thumbnail from share-images.json
     (1200x630), otherwise the default photo below. SVG og:images do NOT
     preview on Facebook/WhatsApp, never use one here.
  4. Regenerates sitemap.xml with every route.
  5. Refreshes the SHARE_IMAGES map inside index.html so in-app sharing
     uses the same raster images.

NEW POST WORKFLOW:
  - Add the post card + article to index.html as usual.
  - If the post also exists on Blogger, run with --fetch-blogger to pull
    its thumbnail into share-images.json automatically (matched by slug).
  - Otherwise add "post-slug": "https://.../photo.jpg" (1200x630 JPEG/PNG)
    to share-images.json yourself. Without an entry the default photo is
    used and the script prints a warning.
  - Run:  python3 generate-share-pages.py [--fetch-blogger]
  - Push index.html, sitemap.xml, share-images.json and every generated
    */index.html to GitHub (beepiin/CA-Bipin-Sharma, main).
"""
import html
import json
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = "https://bipin-sharma.com.np/"
# Default share photo = the photo/banner already on the site
# (assets/og-image.svg, built from the hero photo) -- NOT the GitHub
# profile photo (Bipin, 2026-12-19). Binary JPGs cannot be pushed through
# the GitHub connector (UTF-8 only) and crawlers ignore SVG og:images, so
# the site asset is served as a 1200x630 JPEG via the weserv image proxy.
# Blog posts use their own attached thumbnail from share-images.json.
DEFAULT_IMAGE = ("https://images.weserv.nl/?url=bipin-sharma.com.np/"
                 "assets/og-image.svg&w=1200&h=630&output=jpg")
DEFAULT_IMAGE_W, DEFAULT_IMAGE_H = "1200", "630"
BLOGGER_FEED = "https://blogs.bipin-sharma.com.np/feeds/posts/default?alt=json&max-results=50"


def clean(text, limit=200):
    t = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > limit:
        t = t[: limit - 1].rsplit(" ", 1)[0] + "…"
    return t


def blogger_og(url):
    """Blogger thumbnail -> 1200x630 forced-JPEG version."""
    url = re.sub(r"/s72[^/]*/", "/w1200-h630-c-rj/", url)
    url = re.sub(r"=s72[^/]*$", "=w1200-h630-c-rj", url)
    return url


def fetch_blogger_images(images):
    req = urllib.request.Request(BLOGGER_FEED, headers={"User-Agent": "Mozilla/5.0"})
    feed = json.load(urllib.request.urlopen(req, timeout=30))
    added = 0
    for entry in feed["feed"].get("entry", []):
        thumb = entry.get("media$thumbnail", {}).get("url")
        alt = next((l["href"] for l in entry["link"] if l["rel"] == "alternate"), "")
        slug = alt.rstrip("/").rsplit("/", 1)[-1].removesuffix(".html")
        if thumb and slug and slug not in images:
            images[slug] = blogger_og(thumb)
            added += 1
    print(f"Blogger feed: {added} new share image(s) added")
    return images


def parse_posts(src):
    posts = []
    for card in re.findall(r'<article class="blog-card".*?</article>', src, re.S):
        slug = re.search(r'data-post="([^"]+)"', card).group(1)
        title = clean(re.search(r"<h3>.*?</h3>", card, re.S).group(0), 300)
        excerpt = clean(re.search(r"<p>(.*?)</p>", card, re.S).group(1))
        date_txt = clean(re.search(r'class="blog-meta">([^<]+)<', card).group(1))
        try:
            iso = datetime.strptime(date_txt, "%d %B %Y").date().isoformat()
        except ValueError:
            iso = None
        posts.append({"slug": slug, "title": title, "desc": excerpt, "date": iso})
    return posts


def parse_meta_block(src, name):
    """Parse VIEW_META / TOOL_META JS object: key -> {title, desc}."""
    block = re.search(rf"var {name} = \{{(.*?)\n  \}};", src, re.S).group(1)
    out = {}
    parts = re.split(r'\n    (?:"([^"]+)"|(\w+)):\s*\{', block)
    # parts: [prefix, quoted, bare, body, quoted, bare, body, ...]
    for i in range(1, len(parts) - 2, 3):
        k = parts[i] or parts[i + 1]
        body = parts[i + 2]
        title = re.search(r'title:\s*"([^"]+)"', body)
        desc = re.search(r'desc:\s*"([^"]+)"', body)
        if title:
            out[k] = {"title": title.group(1), "desc": desc.group(1) if desc else ""}
    return out


def set_tag(src, pattern, replacement):
    new, n = re.subn(pattern, lambda m: replacement, src, count=1)
    if n == 0:
        raise SystemExit(f"meta tag not found: {pattern}")
    return new


def apply_meta(src, *, title, desc, url, image, image_w, image_h, og_type="website", published=None):
    e = lambda s: html.escape(s, quote=True)
    src = set_tag(src, r"<title>.*?</title>", f"<title>{e(title)}</title>")
    src = set_tag(src, r'<meta name="description" content="[^"]*" ?/>',
                  f'<meta name="description" content="{e(desc)}" />')
    src = set_tag(src, r'<link rel="canonical" href="[^"]*" ?/>',
                  f'<link rel="canonical" href="{e(url)}" />')
    tags = {
        "og:type": og_type, "og:title": title, "og:description": desc,
        "og:url": url, "og:image": image, "og:image:secure_url": image,
        "og:image:type": "image/jpeg", "og:image:width": image_w,
        "og:image:height": image_h, "og:image:alt": title,
    }
    for prop, val in tags.items():
        src = set_tag(src, rf'<meta property="{re.escape(prop)}" content="[^"]*" ?/>',
                      f'<meta property="{prop}" content="{e(val)}" />')
    for name, val in {"twitter:title": title, "twitter:description": desc,
                      "twitter:image": image, "twitter:image:alt": title}.items():
        src = set_tag(src, rf'<meta name="{name}" content="[^"]*" ?/>',
                      f'<meta name="{name}" content="{e(val)}" />')
    src = set_tag(src, r'<link rel="image_src" href="[^"]*" ?/>',
                  f'<link rel="image_src" href="{e(image)}" />')
    # article published time: replace previous or inject after og:type
    src = re.sub(r'<meta property="article:published_time" content="[^"]*" ?/>\n', "", src)
    if published:
        src = src.replace('<meta property="og:locale"',
                          f'<meta property="article:published_time" content="{published}" />\n'
                          '<meta property="og:locale"', 1)
    return src


def main():
    images_path = ROOT / "share-images.json"
    images = json.loads(images_path.read_text()) if images_path.exists() else {}
    if "--fetch-blogger" in sys.argv:
        images = fetch_blogger_images(images)
    # Tool alias: GetPanInfo tool shares the GetPanInfo post thumbnail.
    if "getpaninfo" not in images and "getpaninfo-addin-updated" in images:
        images["getpaninfo"] = images["getpaninfo-addin-updated"]
    images_path.write_text(json.dumps(images, indent=2, ensure_ascii=False) + "\n")

    index_path = ROOT / "index.html"
    src = index_path.read_text()

    # --- keep in-app dynamic sharing on raster images too ---
    src = re.sub(r'var DEFAULT_IMAGE = [^;]+;',
                 f'var DEFAULT_IMAGE = "{DEFAULT_IMAGE}";', src, count=1)
    share_js = "var SHARE_IMAGES = " + json.dumps(images, ensure_ascii=False) + ";"
    if "/* SHARE_IMAGES:START" in src:
        src = re.sub(r"/\* SHARE_IMAGES:START.*?\*/.*?/\* SHARE_IMAGES:END \*/",
                     "/* SHARE_IMAGES:START (generated by generate-share-pages.py) */\n  "
                     + share_js + "\n  /* SHARE_IMAGES:END */", src, flags=re.S)
    else:
        src = src.replace(f'var DEFAULT_IMAGE = "{DEFAULT_IMAGE}";',
                          f'var DEFAULT_IMAGE = "{DEFAULT_IMAGE}";\n'
                          "  /* SHARE_IMAGES:START (generated by generate-share-pages.py) */\n  "
                          + share_js + "\n  /* SHARE_IMAGES:END */", 1)
    # openPost/openTool: prefer raster share image over SVG hero
    src = src.replace("image: hero ? absoluteImage(hero.getAttribute(\"src\")) : DEFAULT_IMAGE,",
                      "image: SHARE_IMAGES[slug] || DEFAULT_IMAGE,")
    src = src.replace("image: meta.image || (hero ? absoluteImage(hero.getAttribute(\"src\")) : DEFAULT_IMAGE),",
                      "image: SHARE_IMAGES[slug] || DEFAULT_IMAGE,")
    src = src.replace('"image": "https://bipin-sharma.com.np/assets/og-image.svg"',
                      f'"image": "{DEFAULT_IMAGE}"')
    # Never use the GitHub profile photo anywhere (JSON-LD included).
    src = re.sub(r'"image": "https://avatars\.githubusercontent\.com/[^"]*"',
                 f'"image": "{DEFAULT_IMAGE}"', src)
    # Root (home) static meta: real JPEG instead of SVG
    home_title = re.search(r"<title>(.*?)</title>", src).group(1)
    home_desc = re.search(r'<meta name="description" content="([^"]*)"', src).group(1)
    src = apply_meta(src, title=html.unescape(home_title), desc=html.unescape(home_desc),
                     url=SITE, image=DEFAULT_IMAGE,
                     image_w=DEFAULT_IMAGE_W, image_h=DEFAULT_IMAGE_H)
    index_path.write_text(src)

    posts = parse_posts(src)
    views = parse_meta_block(src, "VIEW_META")
    tools = parse_meta_block(src, "TOOL_META")
    routes = []  # (path, title, desc, image, w, h, og_type, published, priority, lastmod)
    for name in ["blogs", "tools", "contact", "privacy", "about", "disclaimer"]:
        m = views[name]
        routes.append((name, m["title"], m["desc"], DEFAULT_IMAGE,
                       DEFAULT_IMAGE_W, DEFAULT_IMAGE_H, "website", None,
                       "0.9" if name in ("blogs", "tools") else "0.6", None))
    missing = []
    for p in posts:
        img = images.get(p["slug"])
        if not img:
            missing.append(p["slug"])
            img, w, h = DEFAULT_IMAGE, DEFAULT_IMAGE_W, DEFAULT_IMAGE_H
        else:
            w, h = "1200", "630"
        routes.append((f"post/{p['slug']}", p["title"] + " | CA. Bipin Sharma",
                       p["desc"], img, w, h, "article", p["date"], "0.7", p["date"]))
    for slug, m in tools.items():
        img = images.get(slug, DEFAULT_IMAGE)
        w, h = ("1200", "630") if slug in images else (DEFAULT_IMAGE_W, DEFAULT_IMAGE_H)
        routes.append((f"tool/{slug}", m["title"], m["desc"], img, w, h,
                       "website", None, "0.8", None))

    for path, title, desc, img, w, h, og_type, published, _pri, _lm in routes:
        page = apply_meta(src, title=title, desc=desc, url=SITE + path, image=img,
                          image_w=w, image_h=h, og_type=og_type, published=published)
        out = ROOT / path / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page)

    today = datetime.now().date().isoformat()
    urls = [(SITE, today, "1.0")] + [
        (SITE + r[0], r[9] or today, r[8]) for r in routes]
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod, pri in urls:
        sitemap += ["  <url>", f"    <loc>{loc}</loc>",
                    f"    <lastmod>{lastmod}</lastmod>",
                    f"    <priority>{pri}</priority>", "  </url>"]
    sitemap.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(sitemap) + "\n")

    print(f"Generated {len(routes)} static share pages + sitemap ({len(urls)} URLs)")
    print(f"Posts: {len(posts)}, tools: {len(tools)}")
    if missing:
        print("WARNING no raster share image (default photo used):", ", ".join(missing))
        print("Add entries to share-images.json or run with --fetch-blogger.")


if __name__ == "__main__":
    main()
