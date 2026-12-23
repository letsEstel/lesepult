#!/usr/bin/env python3
"""End-to-end smoke test in a real browser (Playwright + Chromium).

  python3 tests/e2e.py docs/index.html        # the website build (served over http so data/*.json can load)
  python3 tests/e2e.py dist/index.html        # a one-file build

Checks navigation, the word slip, quizzes, the shared course, and that every Latin-script word visible
on every page is a dictionary link (except navigation controls).
"""
import json, sys, pathlib, threading, http.server, functools
from playwright.sync_api import sync_playwright

page = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "docs/index.html").resolve()
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass
handler = functools.partial(Quiet, directory=str(page.parent))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}/{page.name}"

AUDIT = r"""() => {
  const HARD='.de,.w,.lw,script,style,svg,input,textarea,select,option,title,#toast,.sl-word,[data-nolink]';
  const CTRL='button,a,[data-open],[data-route],[data-jump],[role="button"],.qopt,.tab';
  const bad={}; const tw=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while(tw.nextNode()){ const n=tw.currentNode, p=n.parentElement; if(!p||p.closest(HARD)) continue;
    if(p.closest(CTRL)&&!p.closest('[data-linkok]')) continue;
    for(const w of n.data.match(/[A-Za-zÀ-ÖØ-öø-ÿẞ]{2,}/g)||[]) bad[w]=(bad[w]||0)+1; }
  return Object.keys(bad); }"""

# every colour in use on the visible page that is neither pure black, pure white nor transparent (and any half-transparency)
TWO_COLOURS = r"""() => {
  const pure=/^(rgba\(0, 0, 0, 0\)|transparent|rgb\(0, 0, 0\)|rgb\(255, 255, 255\))$/, bad=new Set();
  const look=(e,ps)=>{ const s=getComputedStyle(e,ps); if(ps ? s.content==='none'||s.content==='normal' : !e.getClientRects().length) return;
    const who=e.tagName.toLowerCase()+'.'+(e.className.baseVal??e.className)+(ps||''), see=(k,c)=>{ if(!pure.test(c)) bad.add(who+' '+k+' '+c); };
    see('color',s.color); see('background',s.backgroundColor);
    for(const d of ['Top','Right','Bottom','Left']) if(s['border'+d+'Width']!=='0px') see('border',s['border'+d+'Color']);
    if(s.outlineStyle!=='none') see('outline',s.outlineColor);
    if(s.textDecorationLine!=='none') see('underline',s.textDecorationColor);
    for(const c of (s.boxShadow+s.backgroundImage).match(/rgba?\([^)]*\)/g)||[]) see('shadow/image',c);
    if(+s.opacity>0 && +s.opacity<1) bad.add(who+' opacity '+s.opacity); };
  document.querySelectorAll('body,body *:not(script):not(style)').forEach(e=>{ look(e,null); look(e,'::before'); look(e,'::after'); });
  return [...bad]; }"""

fails, log = 0, []
def ok(cond, msg):
    global fails
    fails += not cond
    print(("✓ " if cond else "✗ ") + msg)

def probe_epub():
    """a two-chapter EPUB written for the test (deflate-compressed, like real ones)"""
    import zipfile, tempfile
    path = pathlib.Path(tempfile.gettempdir()) / "lesepult-probe.epub"
    page = lambda h, ps: ('<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head><body><h1>'
                          + h + "</h1>" + "".join("<p>" + p + "</p>" for p in ps) + "</body></html>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>', zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/c.opf", '<package xmlns="http://www.idpf.org/2007/opf"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Eine kleine Probe</dc:title></metadata>'
                   '<manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/><item id="b" href="b.xhtml" media-type="application/xhtml+xml"/></manifest>'
                   '<spine><itemref idref="a"/><itemref idref="b"/></spine></package>', zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/a.xhtml", page("Erstes Kapitel", ["Der Hund sah den Mann an. Er lief über die Straße.", "Wir saßen im Café, z. B. am Fenster, und tranken Tee."]), zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/b.xhtml", page("Zweites Kapitel", ["Am nächsten Morgen kam das Schiff. Viele Menschen warteten am Hafen."]), zipfile.ZIP_DEFLATED)
    return str(path)


with sync_playwright() as p:
    b = p.chromium.launch()
    for vp in ({"width": 390, "height": 844}, {"width": 1280, "height": 900}):
        tag = "手机" if vp["width"] < 600 else "桌面"
        ctx = b.new_context(viewport=vp, has_touch=vp["width"] < 600)
        ctx.route("**/fonts.g*/**", lambda r: r.abort())
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(URL); pg.wait_for_timeout(500)
        books = pg.evaluate("LIB.books.filter(b=>!b.planned).map(b=>b.id)")
        chaptered = pg.evaluate("LIB.books.filter(b=>b.chapters).map(b=>({id:b.id, live:b.chapters.filter(c=>!c.planned).map(c=>({id:c.id, n:c.toc.reduce((a,t)=>a+t[1],0)})), all:b.chapters.length}))")
        plain = [x for x in books if x not in {c["id"] for c in chaptered}]
        courses = pg.evaluate("LIB.courses.map(c=>c.id)")
        ok(pg.is_visible("#v-lib") and pg.locator("#shelf .book").count() >= len(books), f"[{tag}] 书架：{len(books)} 本书、{len(courses)} 门课")
        routes = ["lib"] + [f"{c}~intro" for c in courses] + [f"{x}~{v}" for x in books for v in ("home", "intro", "read", "vocab")]
        routes += [f"{c['id']}~ch-{ch['id']}" for c in chaptered for ch in c["live"]]
        missing = set()
        for r in routes:
            pg.goto(URL + "#" + r); pg.wait_for_timeout(350)
            pg.evaluate("()=>document.querySelectorAll('.lesson-body,.notes,.zh').forEach(e=>e.hidden=false)")
            pg.wait_for_timeout(60)
            missing |= set(pg.evaluate(AUDIT))
        ok(not missing, f"[{tag}] {len(routes)} 个页面上所有德语都可点" + (f"；不可点：{sorted(missing)[:20]}" if missing else ""))
        bk = plain[min(1, len(plain) - 1)]
        pg.goto(URL + "#lib"); pg.wait_for_timeout(300)
        pg.locator(f'.book[data-route="{bk}~home"] .bk-cover').click(); pg.wait_for_timeout(400)
        ok(pg.is_visible("#v-home") and pg.inner_text("#backLbl") == "书架", f"[{tag}] 点书 → 导读页，返回按钮指向书架")
        pg.locator("#hSub .lw, #hEyebrow .lw").first.click(); pg.wait_for_timeout(250)
        slip = "#sheet" if pg.evaluate("document.querySelector('#sheet').classList.contains('open')") else "#slipDesk"
        w0 = pg.locator(f"{slip} .sl-word").first.inner_text()
        ok(bool(w0) and pg.locator(f"{slip} .sl-mean").count() == 1, f"[{tag}] 书名下方的德语可点：{w0}")
        inner = pg.locator(f"{slip} .sl-gram .lw, {slip} .sl-mean .lw, {slip} .sl-note .lw, {slip} .sl-lemma .lw")
        if inner.count():
            inner.first.click(); pg.wait_for_timeout(200)
            w1 = pg.locator(f"{slip} .sl-word").first.inner_text()
            pg.locator(f"{slip} [data-slipback]").click(); pg.wait_for_timeout(200)
            ok(pg.locator(f"{slip} .sl-word").first.inner_text() == w0, f"[{tag}] 词卡里的词也能点（{w0} → {w1} → 返回 {w0}）")
        pg.keyboard.press("Escape")
        pg.click('.tab[data-go="read"]'); pg.wait_for_timeout(300)
        pg.locator("#text .w").nth(3).click(); pg.wait_for_timeout(250)
        ok(pg.locator(".sl-word").first.inner_text() != "", f"[{tag}] 精读：点原文词出词卡")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
        pg.click("#backBtn"); pg.wait_for_timeout(400)
        ok(pg.is_visible("#v-home"), f"[{tag}] 返回 → 导读页")
        pg.goto(URL + f"#{courses[0]}~intro-4"); pg.wait_for_timeout(500)
        q = pg.locator("#lessons .lesson:nth-child(4) .qopt").first
        q.click(); pg.wait_for_timeout(150)
        ok(pg.locator("#lessons .lesson:nth-child(4) .qwhy").count() >= 1, f"[{tag}] 基础课练习可作答")
        # which place the right answer is shown in, over every question of the course: not always the first
        firsts = pg.evaluate("[...document.querySelectorAll('#lessons .quiz')].flatMap(b=>{const Q=LIB.courses[0].lessons[+b.dataset.q].quiz; return [...b.querySelectorAll('.qi')].map(q=>{const o=q.querySelector('.qopt'); return Q.find(x=>x.id===o.dataset.qi).ans===+o.dataset.o})})")
        ok(len(firsts) < 20 or sum(firsts) / len(firsts) < .6, f"[{tag}] 练习选项打乱顺序：{sum(firsts)} / {len(firsts)} 题的答案排在第一个")
        ok(pg.evaluate("[...document.querySelectorAll('#lessons .ex')].every(e=>!!e.querySelector('.exz')===false||!e.classList.contains('in'))"), f"[{tag}] 带译文的例句自成一段")
        sec = pg.locator('#lessons .lesson[data-l="3"] .lsec').nth(1)
        sec.locator("h4").click(position={"x": 4, "y": 6}); pg.wait_for_timeout(100)
        folded = sec.locator(".lsec-b").is_hidden() and sec.locator("h4").get_attribute("aria-expanded") == "false"
        pg.reload(); pg.wait_for_timeout(500)
        sec = pg.locator('#lessons .lesson[data-l="3"] .lsec').nth(1)
        ok(folded and sec.locator("h4").is_visible() and sec.locator(".lsec-b").is_hidden(), f"[{tag}] 课内小节标题可折叠，刷新后仍折叠")
        sec.locator("h4").focus(); pg.keyboard.press("Enter"); pg.wait_for_timeout(100)
        ok(sec.locator(".lsec-b").is_visible() and pg.locator("#lessons .lsec.folded").count() == 0, f"[{tag}] 再按一次（键盘 Enter）展开")
        pg.goto(URL + "#lib"); pg.reload(); pg.wait_for_timeout(300); pg.goto(URL + f"#{courses[0]}~intro"); pg.wait_for_timeout(500)
        ok(pg.locator("#lessons .lesson-body:not([hidden])").count() == 0 and "第 4 节" in pg.inner_text("#lessons .lcont"), f"[{tag}] 课程列表默认全部收起，顶上有「继续上次：第 4 节」")
        pg.goto(URL + f"#{bk}~s-0-0"); pg.wait_for_timeout(600)
        ok(pg.is_visible("#v-read") and pg.evaluate("document.querySelector('#s-0-0').getBoundingClientRect().top") < 300, f"[{tag}] 深链接 #{bk}~s-0-0 直达句子")
        for c in chaptered:
            cb, live = c["id"], c["live"]
            pg.goto(URL + "#lib"); pg.wait_for_timeout(300)
            ok(" 章 · " in pg.inner_text(f'.book[data-route="{cb}~home"] .bk-stat'), f"[{tag}] 分章书《{cb}》：书架上只有一张封面，显示章数")
            pg.goto(URL + f"#{cb}~toc"); pg.wait_for_timeout(500)
            ok(pg.is_visible("#chlist") and pg.locator("#chlist .ch-row").count() == c["all"], f"[{tag}] 目录：{c['all']} 章（{len(live)} 章已上线）")
            pg.locator(f'#chlist .ch-row[data-route="{cb}~ch-{live[0]["id"]}"] .ch-n').click(); pg.wait_for_timeout(500)
            ok(pg.is_visible("#v-read") and pg.is_visible("#chbar") and pg.locator("#text .sent").count() == live[0]["n"], f"[{tag}] 打开第一章：只渲染本章 {live[0]['n']} 句")
            pg.locator("#text .sent").first.locator('[data-a="ok"]').click(); pg.wait_for_timeout(100)
            if len(live) > 1:
                pg.locator('#chbar [aria-label="下一章"]').click(); pg.wait_for_timeout(500)
                ok(pg.locator(f"#s-{live[1]['id']}-0-0").count() == 1 and pg.locator("#text .sent").count() == live[1]["n"], f"[{tag}] 「下一章」→ 第二章")
                pick = pg.evaluate("""([cb,a,b2])=>{ const o=LIB.books.find(x=>x.id===cb).OCCX; for(const k in o){ if(o[k].some(x=>x[0]===a)&&o[k].some(x=>x[0]===b2)) return k; } return null; }""", [cb, live[0]["id"], live[1]["id"]])
                ok(pick is not None, f"[{tag}] 跨章词索引")
                if pick:
                    pg.locator(f'#text .w[data-id="{pick}"]').first.click(); pg.wait_for_timeout(250)
                    slip = "#sheet" if pg.evaluate("document.querySelector('#sheet').classList.contains('open')") else "#slipDesk"
                    jb = pg.locator(f'{slip} button[data-route^="{cb}~s-{live[0]["id"]}-"]')
                    ok(jb.count() == 1, f"[{tag}] 词卡列出其他章节的出处（{pick}）")
                    if jb.count():
                        jb.click(); pg.wait_for_timeout(600)
                        ok(pg.locator(f"#s-{live[0]['id']}-0-0").count() == 1 and "第 " in pg.inner_text("#backLbl"), f"[{tag}] 点出处 → 回到第一章那一句，返回按钮写着章节")
            pg.goto(URL + f"#{cb}~home"); pg.wait_for_timeout(400)
            ok("1 / " in pg.inner_text(f'#chlist .ch-row[data-route="{cb}~ch-{live[0]['id']}"]'), f"[{tag}] 目录显示本章进度")
            ok("继续" in pg.inner_text("#contLbl"), f"[{tag}] 「继续」按钮跨章节找下一句：{pg.inner_text('#contLbl')}")
            sid = f"{live[-1]['id']}-0-0"
            pg.goto(URL + f"#{cb}~s-{sid}"); pg.wait_for_timeout(600)
            ok(pg.evaluate(f"(()=>{{const t=document.querySelector('#s-{sid}').getBoundingClientRect().top, b=document.querySelector('.read-tools').getBoundingClientRect().bottom; return t>=b && t<b+40}})()"), f"[{tag}] 深链接 #{cb}~s-{sid} 直达句子，没有被工具栏挡住")
            pg.goto(URL + "#lib"); pg.wait_for_timeout(200); pg.goto(URL + f"#{cb}~read"); pg.wait_for_timeout(500)
            ok(pg.locator(f"#s-{sid}").count() == 1, f"[{tag}] 「精读」打开上次读的那一章")
            # remembered reading position: scroll to a later sentence, reload, come back
            tgt = pg.evaluate("(()=>{const s=[...document.querySelectorAll('#text .sent')]; return s.length>2?s[2].id.slice(2):null})()")
            if tgt:
                pg.evaluate(f"document.getElementById('s-{tgt}').scrollIntoView()"); pg.wait_for_timeout(700)
                pg.goto(URL + f"#{cb}~home"); pg.reload(); pg.wait_for_timeout(600)
                ok("继续上次" in pg.inner_text("#contLbl"), f"[{tag}] 记住上次读到哪儿：{pg.inner_text('#contLbl')}")
                pg.goto(URL + f"#{cb}~ch-{tgt.split('-')[0]}"); pg.wait_for_timeout(700)
                ok(pg.evaluate(f"(()=>{{const r=document.querySelector('#s-{tgt}').getBoundingClientRect(); return r.top>0 && r.top<400}})()"), f"[{tag}] 刷新后打开这一章，回到上次的位置")
                pg.goto(URL + "#lib"); pg.wait_for_timeout(300)
                ok(pg.locator(f'.book[data-route="{cb}~home"] .bk-last').count() == 1, f"[{tag}] 书架封面显示「上次读到」")
        pg.goto(URL + "#lib"); pg.wait_for_timeout(300)
        pg.click("#themeBtn"); pg.wait_for_timeout(150)
        ok(pg.locator("#themeMenu .th-opt").count() == 9, f"[{tag}] 配色菜单：自动 / 白天 / 夜读 / 纯白 / 纯黑 + 4 套旧主题")
        pg.click('#themeMenu .th-opt[data-theme="dark"]'); pg.wait_for_timeout(150)
        bg = pg.evaluate("getComputedStyle(document.body).backgroundColor")
        ok(pg.evaluate("document.documentElement.dataset.theme") == "dark" and pg.is_hidden("#themeMenu"), f"[{tag}] 选「夜读」生效（背景 {bg}），菜单关闭")
        pg.reload(); pg.wait_for_timeout(400)
        ok(pg.evaluate("document.documentElement.dataset.theme") == "dark", f"[{tag}] 刷新后主题保留")
        pg.click("#themeBtn"); pg.wait_for_timeout(100); pg.click("#themeBtn"); pg.wait_for_timeout(100)
        ok(pg.is_hidden("#themeMenu"), f"[{tag}] 再点一次按钮关闭菜单")
        pg.click("#themeBtn"); pg.click('#themeMenu .th-opt[data-theme="wabi"]'); pg.wait_for_timeout(100)
        ok(pg.evaluate("document.documentElement.dataset.theme") == "wabi", f"[{tag}] 旧主题「侘寂」仍可选")
        # 纯白 / 纯黑: nothing on the page may be painted in anything but pure black and pure white
        for th, name, paper in (("bw", "纯白", "rgb(255, 255, 255)"), ("bw-dark", "纯黑", "rgb(0, 0, 0)")):
            pg.click("#themeBtn"); pg.click(f'#themeMenu .th-opt[data-theme="{th}"]'); pg.wait_for_timeout(100)
            seen = pg.evaluate("getComputedStyle(document.body).backgroundColor")
            stray = pg.evaluate(TWO_COLOURS)
            for route in (f"{bk}~home", f"{bk}~read", f"{bk}~vocab", f"{courses[0]}~intro-4"):
                pg.goto(URL + "#" + route); pg.wait_for_timeout(700)
                if route.endswith("~read") and pg.locator("#text .w[data-c]").count():
                    pg.locator("#text .w[data-c]").first.click(); pg.wait_for_timeout(200)
                stray += pg.evaluate(TWO_COLOURS)
                pg.evaluate("document.querySelector('#sheet.open .sheet-x')?.click()"); pg.wait_for_timeout(100)
            ok(seen == paper and not stray, f"[{tag}] 「{name}」只有黑白两色 {sorted(set(stray))[:6] or ''}")
            pg.goto(URL + "#lib"); pg.wait_for_timeout(300)
        pg.click("#themeBtn"); pg.click('#themeMenu .th-opt[data-theme=""]'); pg.wait_for_timeout(100)
        ok(pg.evaluate("document.documentElement.hasAttribute('data-theme')") is False, f"[{tag}] 选「自动」恢复跟随系统")
        if (page.parent / "wb" / "meta.json").exists():
            pg.goto(URL + "#lib"); pg.wait_for_timeout(300)
            pg.click("#wbBtn"); pg.wait_for_timeout(400)
            ok(pg.evaluate("location.hash") == "#wb" and pg.is_visible("#wbQ"), f"[{tag}] 顶栏放大镜打开德英词典")
            pg.fill("#wbQ", "Hund"); pg.wait_for_timeout(900)
            ok(pg.locator(".wb-row").count() > 0, f"[{tag}] 词典：输入时出现候选词")
            pg.fill("#wbQ", "sah"); pg.keyboard.press("Enter")
            try: pg.wait_for_function("location.hash==='#wb/sehen' && document.querySelector('.wb-conj td')", timeout=10000)
            except Exception: pass
            ok(pg.evaluate("location.hash") == "#wb/sehen" and pg.locator(".wb-head h2").first.inner_text() == "sehen", f"[{tag}] 词典：变形 sah 跳到原形 sehen")
            ok(pg.locator(".wb-conj td").count() >= 12, f"[{tag}] 词典：sehen 有变位表")
            if pg.locator(".wbw").count(): pg.locator(".wbw").first.click(); pg.wait_for_timeout(1000)
            ok(pg.evaluate("location.hash").startswith("#wb/") and pg.evaluate("location.hash") != "#wb/sehen", f"[{tag}] 词典：例句里的词可以点")
            if json.loads((page.parent / "wb" / "meta.json").read_text()).get("en"):
                pg.goto(URL + "#wb"); pg.wait_for_timeout(300)
                pg.fill("#wbQ", "dog"); pg.wait_for_timeout(1000)
                ok("Hund" in " ".join(pg.locator(".wb-row b").all_inner_texts()), f"[{tag}] 词典：输入英语 dog 出现 Hund")
                pg.goto(URL + "#wb/dog"); pg.wait_for_timeout(1200)
                ok(pg.locator(".wb-row").count() > 0 and "Hund" in pg.inner_text("#wbEntry"), f"[{tag}] 词典：英语词页 dog → Hund")
            pg.goto(URL + "#wb/sehen"); pg.wait_for_timeout(1000)
            pg.click('[data-wblang="en"]'); pg.wait_for_timeout(1000)
            ok(pg.inner_text("#wbTitle").startswith("German") and "Forms" in pg.inner_text("#wbEntry"), f"[{tag}] 词典：切换到英文界面")
            pg.click('[data-wblang="zh"]'); pg.wait_for_timeout(1000)
            ok(pg.inner_text("#wbTitle") == "德英词典" and "变形" in pg.inner_text("#wbEntry"), f"[{tag}] 词典：切回中文界面")
            pg.goto(URL + "#wb/Theil")
            try: pg.wait_for_function("location.hash==='#wb/Teil'", timeout=10000)
            except Exception: pass
            ok(pg.evaluate("location.hash") == "#wb/Teil", f"[{tag}] 词典：旧拼写 Theil 指向 Teil")
            pg.goto(URL + "#kant-aufklaerung~read"); pg.wait_for_timeout(600)
            pg.locator("#text .w").nth(3).click(); pg.wait_for_timeout(300)
            ok(pg.locator(".sl-wb").count() > 0, f"[{tag}] 词卡上有「在德英词典里查」")
            # back from the dictionary to a course: the open lesson and the scroll position come back
            course = pg.evaluate("LIB.courses.length?LIB.courses[0].id:''")
            if course:
                pg.goto(URL + "#" + course + "~intro"); pg.wait_for_timeout(800)
                pg.locator("#lessons .lesson>button").nth(4).click(); pg.wait_for_timeout(300)
                w = pg.locator("#lessons .lesson").nth(4).locator(".lesson-body .lw").nth(20)
                w.scroll_into_view_if_needed(); pg.wait_for_timeout(200); y0 = pg.evaluate("scrollY")
                w.click(); pg.wait_for_timeout(500)
                if pg.locator(".sl-wb:visible").count():
                    pg.locator(".sl-wb:visible").first.click(); pg.wait_for_timeout(1000)
                    pg.click("#backBtn"); pg.wait_for_timeout(1500)
                    ok(pg.evaluate("!document.querySelectorAll('#lessons .lesson')[4].querySelector('.lesson-body').hidden") and abs(pg.evaluate("scrollY") - y0) < 5,
                       f"[{tag}] 从课程跳到词典再返回：那一课仍展开，回到原来的位置")
            # the dictionary as a pop-up over the text: links stay inside it, back closes it, the page stays put
            pg.goto(URL + "#kant-aufklaerung~read"); pg.wait_for_timeout(1000)
            pg.evaluate("window.scrollTo(0, 300)"); pg.wait_for_timeout(200)
            w = pg.locator("#text .w").nth(3)
            w.click(); pg.wait_for_timeout(400); y0 = pg.evaluate("scrollY")
            ok(pg.locator(".sl-wb:visible").count() > 0, f"[{tag}] 词卡上能打开词典小窗")
            if pg.locator(".sl-wb:visible").count():
                pg.locator(".sl-wb:visible").first.click()
                try: pg.wait_for_selector("#wbpBody .wb-head h2", timeout=10000)
                except Exception: pass
                ok(pg.is_visible("#wbPop") and pg.evaluate("location.hash") == "#kant-aufklaerung~read", f"[{tag}] 词卡打开词典小窗，不离开精读页")
                if pg.locator("#wbpBody .wbw").count():
                    pg.locator("#wbpBody .wbw").first.click(); pg.wait_for_timeout(1500)
                    ok(pg.is_visible("#wbpBack"), f"[{tag}] 小窗里点例句中的词，留在小窗里，可以返回上一个词")
                pg.go_back(); pg.wait_for_timeout(800)
                ok(not pg.is_visible("#wbPop") and pg.evaluate("location.hash") == "#kant-aufklaerung~read" and abs(pg.evaluate("scrollY") - y0) < 5,
                   f"[{tag}] 返回键关掉小窗，还在原来的位置")
            # 我的文本: import an EPUB, look a word up, read aloud (with a stand-in voice), save, delete
            epub = probe_epub()
            pg.on("dialog", lambda dl: dl.accept())
            pg.evaluate("""()=>{ const fake={speaking:false, getVoices:()=>[], cancel(){ clearTimeout(this._t); }, pause(){}, resume(){},
                speak(u){ this._t=setTimeout(()=>{ u.onend&&u.onend(); }, 250); } };
                Object.defineProperty(window,'speechSynthesis',{value:fake,configurable:true}); }""")
            pg.goto(URL + "#lib"); pg.wait_for_timeout(300)
            pg.click('.basics-link[data-route="mine"]'); pg.wait_for_timeout(400)
            ok(pg.is_visible("#mineFile") or pg.is_visible(".m-file"), f"[{tag}] 我的文本：书架上的入口打开导入页")
            pg.set_input_files("#mineFile", epub); pg.wait_for_timeout(1500)
            ok(pg.evaluate("location.hash").startswith("#mine/") and pg.inner_text(".m-head h2") == "Eine kleine Probe", f"[{tag}] 我的文本：导入 EPUB")
            ok(pg.locator(".m-head .m-chsel option").count() == 2 and pg.inner_text(".m-chtitle") == "Erstes Kapitel", f"[{tag}] 我的文本：EPUB 按章节拆开")
            ok("Wir saßen im Café, z. B. am Fenster, und tranken Tee." in pg.locator(".m-s").all_inner_texts(), f"[{tag}] 我的文本：分句不在缩写 z. B. 处断开")
            pg.locator('#mineRead .w[data-w="sah"]').click(); pg.wait_for_timeout(1500)
            ok("sehen" in pg.inner_text("#msheet .slip") and pg.is_visible("#msheet"), f"[{tag}] 我的文本：点 sah 查到 sehen")
            pg.click("#msheet [data-msave]"); pg.click("#msheet [data-mclose]"); pg.wait_for_timeout(200)
            pg.locator(".m-head [data-mch='1']").click(); pg.wait_for_timeout(800)
            ok(pg.inner_text(".m-chtitle") == "Zweites Kapitel", f"[{tag}] 我的文本：下一章")
            pg.click("#mPlay"); pg.wait_for_timeout(400)
            ok(pg.is_visible("#player") and pg.locator(".m-s.playing").count() == 1, f"[{tag}] 我的文本：连续朗读，当前句高亮")
            if pg.is_visible("#plX"): pg.click("#plX")
            pg.goto(URL + "#mine"); pg.wait_for_timeout(700)
            ok("读到第 2 章" in pg.inner_text("#mineList") and "sehen" in pg.inner_text("#mineSaved"), f"[{tag}] 我的文本：记住读到哪一章，生词本里有 sah → sehen")
            pg.locator("[data-mdel]").first.click(); pg.wait_for_timeout(600)
            ok(pg.locator(".m-row").count() == 0, f"[{tag}] 我的文本：删除")
        pg.goto(URL + f"#{bk}~read"); pg.wait_for_timeout(500)
        if vp["width"] >= 900:
            pg.click("#tgPar"); pg.wait_for_timeout(200)
            geo = pg.evaluate("""()=>{ const s=document.querySelector('#text .sent'), d=s.querySelector('.de').getBoundingClientRect(), z=s.querySelector('.zh');
                const r=z.getBoundingClientRect(); return {on:document.body.classList.contains('par'), vis:getComputedStyle(z).display!=='none' && r.height>0, right:r.left>=d.right-1, top:Math.abs(r.top-d.top)<40}; }""")
            ok(geo["on"] and geo["vis"] and geo["right"] and geo["top"], f"[{tag}] 左右对照：原文在左、译文在右并排 {geo}")
            pg.locator("#text .w").nth(2).click(); pg.wait_for_timeout(250)
            ok(pg.evaluate("document.querySelector('#sheet').classList.contains('open')"), f"[{tag}] 左右对照（窗口 <1360px）：点词时词卡浮出")
            pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
            pg.reload(); pg.wait_for_timeout(500)
            ok(pg.evaluate("document.body.classList.contains('par')") and pg.get_attribute("#tgPar", "aria-pressed") == "true", f"[{tag}] 左右对照：刷新后仍保持")
            pg.click("#tgPar"); pg.wait_for_timeout(150)
            ok(not pg.evaluate("document.body.classList.contains('par')") and pg.locator("#text .zh:visible").count() == 0, f"[{tag}] 再点一次：回到单栏，译文收起")
        else:
            ok(not pg.is_visible("#tgPar"), f"[{tag}] 窄屏不显示「左右对照」按钮")
        ok(not errs, f"[{tag}] 无脚本错误" + (f"：{errs[:3]}" if errs else ""))
        ctx.close()
    b.close()
srv.shutdown()
print("全部通过" if not fails else f"{fails} 项未通过")
sys.exit(1 if fails else 0)
