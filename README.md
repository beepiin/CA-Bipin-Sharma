# Bipin Sharma Website

Static HTML/CSS/JavaScript clone of https://bipin-sharma.com.np/

## Social share / SEO static pages — IMPORTANT for every edit

Crawlers (Facebook/WhatsApp/X) do not run the SPA JavaScript, so each route
has a generated static copy with correct title/description/og:image:
`blogs/`, `tools/`, `contact/`, `privacy/`, `about/`, `disclaimer/`,
`post/<slug>/`, `tool/<slug>/`.

After ANY blog/tool/page publish or edit to `index.html`, run:

    python3 generate-share-pages.py            # add --fetch-blogger if the post is on Blogger

then push `index.html`, `sitemap.xml`, `share-images.json`,
`generate-share-pages.py` and all generated `*/index.html` together.
New posts need a 1200x630 JPEG/PNG entry in `share-images.json`
(SVG og:images do not preview on Facebook/WhatsApp).
