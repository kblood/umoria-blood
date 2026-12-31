#!/usr/bin/env python3
"""Build docs/*.md into static HTML in docs/html/ (standard library only).

Supports the Markdown subset used here: headings, paragraphs, lists (nested),
tables, fenced code, blockquotes, links, images, bold, italic and inline code.
SVG images are inlined. Every image in docs/screenshots/ lands in the gallery.
Raw HTML in Markdown is escaped on purpose.
"""
import html
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent
OUT = DOCS / "html"
ORDER = ["index", "architecture", "devlog", "challenges-and-solutions"]
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

CAPTIONS = {
    "01_atlas_entities": "Sprite-atlas: helten, monstre og butiksfolk",
    "01_atlas_items": "Sprite-atlas: eliksirer, våben, rustning og skatte",
    "01_atlas_terrain": "Flise-atlas: mure, gulve, døre og trapper",
    "02_ascii_dungeon": "Klassisk ASCII: det første blik på dungeon i 80×24-layoutet",
    "03_2d_amoria_town": "2D AMoria: byen med butikker, indbyggere og minimap",
    "04_2d_amoria_dungeon": "2D AMoria: trappen på første niveau, oplyst af faklen",
    "05_3d_dungeon_classic": "3D: klassisk Moria-gang med lavaårer, fakkel og våben",
    "06_3d_dungeon_cavern": "3D: stengang på niveau 2 med CavernBsp-generatoren",
}

KEYWORDS = {
    "blood": "pub priv fn struct enum impl trait match if else for in loop let mut move return needs fails provide service layer namespace defer fail try catch test assert continue break true false Workspace Package",
    "cpp": "auto bool break case char class const constexpr continue else enum extern false for if int return static struct switch true typedef void while include define",
    "sh": "export cd if then else fi for do done",
}


def highlight(code, lang):
    words = set(KEYWORDS.get(lang, "").split())
    if not words:
        return html.escape(code)
    comment = r"(?:(?<![^\s])#[^\n]*)" if lang == "sh" else r"//[^\n]*"
    token = re.compile(
        rf"(?P<c>{comment})|(?P<s>\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')"
        r"|(?P<n>\b\d[\d_.]*\b)|(?P<w>\b[A-Za-z_]\w*\b)"
    )
    out, pos = [], 0
    for m in token.finditer(code):
        out.append(html.escape(code[pos:m.start()]))
        kind, text = m.lastgroup, m.group()
        if kind == "w":
            kind = "k" if text in words else "t" if text[0].isupper() else None
        esc = html.escape(text)
        out.append(f'<span class="{kind}">{esc}</span>' if kind else esc)
        pos = m.end()
    out.append(html.escape(code[pos:]))
    return "".join(out)


def slug(text):
    return re.sub(r"[^\w]+", "-", text.lower()).strip("-")


def link_target(url):
    return re.sub(r"^([\w-]+)\.md(#.*)?$", lambda m: f"{m[1]}.html{m[2] or ''}", url)


def image(alt, url):
    src = DOCS / url
    if url.endswith(".svg") and src.is_file():
        return f'<figure class="diagram">{src.read_text(encoding="utf-8")}<figcaption>{html.escape(alt)}</figcaption></figure>'
    if src.is_file():
        url = "../" + url
    return f'<figure><a href="{html.escape(url)}"><img src="{html.escape(url)}" alt="{html.escape(alt)}"></a><figcaption>{html.escape(alt)}</figcaption></figure>'


def inline(text):
    stash = []

    def keep(fragment):
        stash.append(fragment)
        return f"\0{len(stash) - 1}\0"

    text = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{html.escape(m[1])}</code>"), text)
    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", lambda m: keep(image(m[1], m[2])), text)
    text = re.sub(
        r"\[([^\]]+)\]\(([^)\s]+)\)",
        lambda m: keep(f'<a href="{html.escape(link_target(m[2]))}">') + m[1] + keep("</a>"),
        text,
    )
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", text)
    while "\0" in text:
        text = re.sub(r"\0(\d+)\0", lambda m: stash[int(m[1])], text)
    return text


ITEM = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)")


def render_list(lines, i):
    indent, marker, _ = ITEM.match(lines[i]).groups()
    tag = "ol" if marker[0].isdigit() else "ul"
    out = [f"<{tag}>"]
    while i < len(lines):
        m = ITEM.match(lines[i])
        if not m or len(m[1]) < len(indent):
            break
        if len(m[1]) > len(indent):
            sub, i = render_list(lines, i)
            out[-1] = out[-1][: -len("</li>")] + sub + "</li>"
            continue
        out.append(f"<li>{inline(m[3])}</li>")
        i += 1
    out.append(f"</{tag}>")
    return "".join(out), i


def convert(md):
    """Return (title, html, [(anchor, heading)])."""
    lines = md.split("\n")
    out, toc, title, i, seen = [], [], None, 0, {}
    special = re.compile(r"^(#{1,6} |```|>|\||\s*([-*]|\d+\.)\s)")
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            lang, body = line[3:].strip(), []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            code = highlight("\n".join(body), lang)
            out.append(f'<pre data-lang="{html.escape(lang)}"><code>{code}</code></pre>')
        elif m := re.match(r"^(#{1,6}) (.*)", line):
            level, text = len(m[1]), m[2]
            anchor = slug(text)
            seen[anchor] = seen.get(anchor, 0) + 1
            if seen[anchor] > 1:
                anchor += f"-{seen[anchor]}"
            if level == 1 and title is None:
                title = text.replace("`", "")
            if level == 2:
                toc.append((anchor, text.replace("`", "")))
            out.append(f'<h{level} id="{anchor}">{inline(text)}</h{level}>')
            i += 1
        elif line.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].startswith(">"):
                quote.append(lines[i][1:].strip())
                i += 1
            out.append(f"<blockquote><p>{inline(' '.join(quote))}</p></blockquote>")
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))])
                i += 1
            head, body = rows[0], rows[2:]
            table = "<tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr>"
            table += "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body)
            out.append(f'<div class="table"><table>{table}</table></div>')
        elif ITEM.match(line):
            block, i = render_list(lines, i)
            out.append(block)
        else:
            para = [line]
            i += 1
            while i < len(lines) and lines[i].strip() and not special.match(lines[i]):
                para.append(lines[i])
                i += 1
            text = inline(" ".join(para))
            out.append(text if text.startswith("<figure") and text.endswith("</figure>") else f"<p>{text}</p>")
    return title, "\n".join(out), toc


def gallery():
    shots = sorted(p for p in (DOCS / "screenshots").glob("*") if p.suffix.lower() in IMAGE_EXT)
    body = '<h1>Galleri</h1><p>Screenshots fra <code>docs/screenshots/</code>.</p>'
    if not shots:
        return body + '<p class="empty">Ingen screenshots endnu. De kommer, når de første renderers kører.</p>'
    figures = "".join(image(CAPTIONS.get(p.stem, p.stem.replace("_", " ")), f"screenshots/{p.name}") for p in shots)
    return body + f'<div class="gallery">{figures}</div>'


def page(name, title, body, toc, nav):
    links = []
    for key, label in nav:
        current = ' class="active" aria-current="page"' if key == name else ""
        links.append(f'<a href="{key}.html"{current}>{html.escape(label)}</a>')
        if key == name and toc:
            links.append('<div class="toc">' + "".join(f'<a href="#{a}">{html.escape(t)}</a>' for a, t in toc) + "</div>")
    index = [k for k, _ in nav].index(name)
    pager = ""
    if index > 0:
        pager += f'<a href="{nav[index-1][0]}.html">← {html.escape(nav[index-1][1])}</a>'
    if index < len(nav) - 1:
        pager += f'<a class="next" href="{nav[index+1][0]}.html">{html.escape(nav[index+1][1])} →</a>'
    return f"""<!doctype html>
<html lang="da">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · umoria-blood</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<aside><div class="brand"><span>@</span> umoria-blood<small>Devlog og dokumentation</small></div><nav>{''.join(links)}</nav></aside>
<main>
{body}
<footer class="pager">{pager}</footer>
</main>
</body>
</html>
"""


CSS = """:root{--bg:#0f0d0c;--panel:#1a1613;--line:#3d332a;--text:#ddd2c3;--muted:#a8998a;--gold:#e0b05a;--blood:#b33a2b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.65 Georgia,'DejaVu Serif',serif;display:flex;min-height:100vh}
aside{width:270px;flex:none;background:var(--panel);border-right:2px solid var(--line);padding:24px 16px;position:sticky;top:0;height:100vh;overflow:auto}
.brand{font:bold 19px monospace;color:var(--gold);margin-bottom:24px}.brand span{color:var(--blood)}
.brand small{display:block;font:13px Georgia,serif;color:var(--muted)}
nav a{display:block;padding:6px 10px;color:var(--text);text-decoration:none;border-left:3px solid transparent}
nav a:hover{color:var(--gold)}nav a.active{border-color:var(--blood);background:#26201b;color:var(--gold)}
.toc{margin:4px 0 8px 14px}.toc a{font-size:13px;color:var(--muted);padding:2px 10px}
main{flex:1;min-width:0;max-width:960px;padding:40px 48px}
h1,h2,h3{font-family:monospace;color:var(--gold);line-height:1.3}
h1{font-size:30px;border-bottom:3px double var(--blood);padding-bottom:10px}
h2{font-size:22px;margin-top:40px;border-bottom:1px solid var(--line)}h3{font-size:18px}
a{color:#f0c674}
code{font-family:'DejaVu Sans Mono',monospace;font-size:.86em;background:#241e19;padding:1px 5px;border-radius:3px;overflow-wrap:anywhere}
pre{background:#090807;border:1px solid var(--line);border-left:4px solid var(--blood);padding:14px 16px;overflow:auto;border-radius:4px}
pre code{background:none;padding:0;overflow-wrap:normal}
.k{color:#e06c5c}.s{color:#a9c181}.c{color:#8f8377;font-style:italic}.n{color:#d8a0df}.t{color:#7fc1ca}
blockquote{margin:16px 0;padding:2px 16px;background:#221a12;border-left:4px solid var(--gold)}
.table{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:15px}
td code,th code{white-space:nowrap;overflow-wrap:normal}
th,td{border:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}th{background:#26201b;color:var(--gold)}
figure{margin:24px 0}figure img,figure svg{max-width:100%;height:auto;border:1px solid var(--line);border-radius:6px}
figcaption{color:var(--muted);font-size:13px;text-align:center}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:18px}.gallery figure{margin:0}
.empty{color:var(--muted);border:1px dashed var(--line);padding:30px;text-align:center}
.pager{display:flex;gap:16px;margin-top:48px;border-top:1px solid var(--line);padding-top:16px}.pager .next{margin-left:auto}
@media(max-width:760px){body{display:block}aside{width:auto;height:auto;position:static}.toc{display:none}main{padding:24px 16px}}
"""


def main():
    OUT.mkdir(exist_ok=True)
    stems = sorted((p.stem for p in DOCS.glob("*.md")), key=lambda s: (ORDER.index(s) if s in ORDER else len(ORDER), s))
    pages = {s: convert((DOCS / f"{s}.md").read_text(encoding="utf-8")) for s in stems}
    pages["gallery"] = ("Galleri", gallery(), [])
    labels = {"index": "Oversigt"}
    nav = [(s, labels.get(s, p[0] or s)) for s, p in pages.items()]
    for stale in OUT.glob("*.html"):
        stale.unlink()
    for name, (title, body, toc) in pages.items():
        (OUT / f"{name}.html").write_text(page(name, title or name, body, toc, nav), encoding="utf-8")
    (OUT / "style.css").write_text(CSS, encoding="utf-8")
    print(f"Built {len(pages)} pages in {OUT}")


if __name__ == "__main__":
    main()
