#!/usr/bin/env python3
"""Write a template EPUB shaped like a typical German trade e-book (EPUB 2 made with Sigil/Calibre):
cover page with an image, title page, copyright page, then one XHTML file per chapter with an <h2> and
<p class="calibre1"> paragraphs, dialogue in »…«, a toc.ncx. The text is original filler written for this test,
repeated to novel length (18 chapters of 2,300–6,800 words), so that importing and reading a whole book in
「我的文本」 can be tried on phone and desktop.

  python3 tests/make_template_epub.py [out.epub]
"""
import pathlib, sys, zipfile

PARAS = [
    "Der Zug hielt kurz vor Mitternacht in einem kleinen Bahnhof, dessen Namen niemand kannte. Draußen regnete es, und die Lampen auf dem Bahnsteig warfen ein gelbes, müdes Licht auf die nassen Steine.",
    "»Wohin fahren Sie?«, fragte der Mann neben mir, ohne den Kopf zu heben.",
    "»Nach Süden«, sagte ich. »So weit wie möglich.«",
    "Er lachte leise und schob seinen Hut in den Nacken. »Das sagen alle in diesem Jahr. Und keiner weiß, ob es dort besser ist.«",
    "Ich hatte seit drei Tagen kaum geschlafen. In meiner Tasche lagen ein falscher Pass, ein Brief, den ich nie abgeschickt hatte, und das letzte Geld, das mir geblieben war. Mehr besaß ich nicht, und mehr brauchte ich auch nicht, wenn ich nur über die Grenze kam.",
    "Die Stadt am Meer war voller Menschen, die warteten. Sie warteten auf Visa, auf Schiffe, auf Briefe, auf Nachrichten von Freunden, die vielleicht nicht mehr lebten. Man erkannte sie an ihren Augen, die immer zur Tür sahen, wenn jemand hereinkam.",
    "»Haben Sie heute schon gegessen?«",
    "»Nein.«",
    "»Dann kommen Sie mit. Ich kenne ein Lokal am Hafen, wo man nicht nach Papieren fragt.«",
    "Wir gingen durch enge Gassen, in denen die Wäsche zwischen den Häusern hing wie die Fahnen eines Landes, das es nicht gab. Irgendwo spielte jemand Gitarre, und aus einem offenen Fenster roch es nach Fisch und nach Wein.",
    "Später, als die Nacht schon fast vorbei war, erzählte er mir seine Geschichte. Er sprach langsam und ohne Pausen, als hätte er sie sich lange zurechtgelegt und nur auf jemanden gewartet, der zuhören würde.",
    "Ich habe sie nie vergessen, diese Nacht. Nicht weil sie besonders gewesen wäre, sondern weil sie die letzte war, in der ich noch glaubte, dass man vor der Vergangenheit davonlaufen kann.",
]


def chapter_paras(target_words):
    out, n, i = [], 0, 0
    while n < target_words:
        p = PARAS[i % len(PARAS)]
        out.append(p)
        n += len(p.split())
        i += 1
    return out


XHTML = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{title}</title>
<link href="../Styles/stylesheet.css" rel="stylesheet" type="text/css"/></head>
<body class="calibre">{body}</body></html>"""


def main():
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "template.epub")
    lengths = [5779, 2279, 3047, 6834, 2645, 2977, 3766, 3796, 4631, 4076, 4272, 2864, 3646, 4781, 3912, 5418, 4375, 4304]
    files, spine = [], []
    files.append(("Text/Cover.xhtml", XHTML.format(title="Cover", body='<div class="calibre"><img src="../Images/cover.png" alt="Cover"/></div>')))
    files.append(("Text/Titel.html", XHTML.format(title="Titel", body='<h2 class="calibre">Testautor</h2><h3 class="calibre">Die Nacht am Hafen</h3><p class="calibre1">Roman</p>')))
    files.append(("Text/Rechte.xhtml", XHTML.format(title="Rechte", body="".join(f'<p class="calibre1">{t}</p>' for t in
                  ["Vorlage für den Import", "Alle Rechte vorbehalten.", "Dieser Text wurde für einen Test geschrieben.", "<br/>", "Satz: Test"]))))
    for k, n in enumerate(lengths, 1):
        body = f'<h2 class="calibre">{k}</h2>' + "".join(f'<p class="calibre1">{p}</p>' for p in chapter_paras(n))
        files.append((f"Text/Section{k:04d}.xhtml", XHTML.format(title=str(k), body=body)))
    ids = [f"x{i}" for i in range(len(files))]
    manifest = "".join(f'<item id="{i}" href="{h}" media-type="application/xhtml+xml"/>' for i, (h, _) in zip(ids, files))
    manifest += '<item id="css" href="Styles/stylesheet.css" media-type="text/css"/><item id="cover" href="Images/cover.png" media-type="image/png"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
    opf = ('<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uid" version="2.0">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf"><dc:title>Die Nacht am Hafen</dc:title>'
           '<dc:creator opf:role="aut">Testautor</dc:creator><dc:language>de</dc:language><dc:identifier id="uid">urn:uuid:00000000-0000-0000-0000-000000000000</dc:identifier>'
           '<meta name="cover" content="cover"/></metadata><manifest>' + manifest + '</manifest><spine toc="ncx">'
           + "".join(f'<itemref idref="{i}"/>' for i in ids) + "</spine></package>")
    ncx = ('<?xml version="1.0" encoding="utf-8"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head/><docTitle><text>Die Nacht am Hafen</text></docTitle><navMap>'
           + "".join(f'<navPoint id="n{k}" playOrder="{k}"><navLabel><text>{k}</text></navLabel><content src="Text/Section{k:04d}.xhtml"/></navPoint>' for k in range(1, len(lengths) + 1))
           + "</navMap></ncx>")
    png = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                        "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>', zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/toc.ncx", ncx, zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/Styles/stylesheet.css", ".calibre1{margin:0;text-indent:1.2em}", zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/Images/cover.png", png)
        for h, x in files:
            z.writestr("OEBPS/" + h, x, zipfile.ZIP_DEFLATED)
    print(f"{out}: {len(lengths)} Kapitel, {sum(lengths)} Wörter")


if __name__ == "__main__":
    main()
