"""boards.json의 인하대 게시판과 뉴스 RSS를 읽어 docs/feed.json을 만든다. 표준 라이브러리만 사용."""
import difflib, hashlib, html, json, re, time, urllib.request, xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

UA = {"User-Agent": "Mozilla/5.0 (compatible; inha-feed/1.0; +https://github.com/gbj1025/widget)"}
KST = timezone(timedelta(hours=9))
NEWS_FEEDS = [  # (category, source, url)
    ("AI", "AI타임스", "https://www.aitimes.com/rss/allArticle.xml"),
    ("에듀테크", "벤처스퀘어", "https://www.venturesquare.net/tag/%ec%97%90%eb%93%80%ed%85%8c%ed%81%ac/feed"),
    ("교육", "에듀프레스", "https://www.edupress.kr/rss/allArticle.xml"),
    ("교육", "한국대학신문", "https://news.unn.net/rss/allArticle.xml"),
]
KEYWORDS = re.compile(r"공모전|대회|경진|콘테스트|해커톤|챌린지")
STRONG = re.compile(r"공모전|경진|콘테스트|해커톤|챌린지")
NOT_EVENT = re.compile(r"체육대회|학술대회|학술발표대회|대회의실")  # '대회'만 있을 때만 제외
NOT_CALL = re.compile(r"결과|수상|시상|심사|참가\s*(비|비용)")
NEWS_EXCLUDE = re.compile(r"\[(인사|부고|광고|AD|PR)\]|인사발령|부고|별세|모친상|부친상|빙모상|빙부상|주가|특징주|상한가|하한가|목표가")
_last_hit = {}


def fetch(url):
    host = urlparse(url).netloc
    wait = _last_hit.get(host, 0) + 1.1 - time.time()  # 같은 사이트 요청 간격 1초 이상
    if wait > 0:
        time.sleep(wait)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    finally:
        _last_hit[host] = time.time()


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def body_lines(s):
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|h\d)>", "\n", s or "")
    return [l for l in (text(x) for x in html.unescape(re.sub(r"<[^>]+>", " ", s)).split("\n")) if l]


# ---------- 공지 ----------
def is_contest(title):
    if not KEYWORDS.search(title) or NOT_CALL.search(title):
        return False
    return bool(STRONG.search(title)) or not NOT_EVENT.search(title)


def parse_board(page, board):
    base = "https://" + urlparse(board["url"]).netloc
    posts = []
    if board["type"] == "home":  # robots.txt가 첫 페이지만 허용(교수학습개발센터): 첫 페이지의 최신 공지만, 본문은 안 읽음
        for path, title, d in re.findall(r'<a href="(/ko/ctl_news/news/view/\d+)">\s*<em>(.*?)</em>\s*<span><time datetime="(\d{4}-\d\d-\d\d)', page, re.S):
            posts.append({"title": text(title), "url": base + path, "date": d, "college": board["college"], "body": False})
        return posts
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        a = re.search(r'href="(/bbs/[^"]+/artclView\.do)"[^>]*>(.*?)</a>', row, re.S)
        d = re.search(r'_artclTdRdate">\s*(\d{4})\.(\d{2})\.(\d{2})', row)
        if a and d:
            title = re.sub(r"\s*새글$", "", text(re.sub(r"<!--.*?-->", "", a.group(2), flags=re.S)))  # '새글' 배지 제거
            posts.append({"title": title, "url": base + a.group(1), "date": "-".join(d.groups()), "college": board["college"]})
    return posts


PREFIX = re.compile(r"^\s*(\[[^\]]*\]|\([^)]*\)|【[^】]*】|<[^>]*>|★|☆|※)\s*")
NOISE = re.compile(r"\((재공지|재안내|재홍보|연장|기간\s*연장|수정|추가|필독)\)|기간연장|[월화수목금토일](?=\))")


def norm_title(title, colleges=()):
    t = title
    while PREFIX.match(t):
        t = PREFIX.sub("", t, count=1)
    t = NOISE.sub("", t)
    for c in colleges:
        t = t.replace(c, "")
    return re.sub(r"[^0-9A-Za-z가-힣]", "", t).lower()


def merge(posts, colleges):
    """정규화 제목이 같고 게시일이 60일 이내인 글만 합친다(애매하면 따로)."""
    groups = []
    for p in sorted(posts, key=lambda p: (p["date"], p["url"])):
        key = norm_title(p["title"], colleges)
        g = next((g for g in groups if g["key"] == key and
                  (date.fromisoformat(p["date"]) - date.fromisoformat(g["posts"][0]["date"])).days <= 60), None)
        if g:
            g["posts"].append(p)
        else:
            groups.append({"key": key, "posts": [p]})
    return groups


def scope_of(cols):
    return "공통" if "본부" in cols or len(cols) >= 2 else cols[0]


DATE = r"(?:(20\d\d)\s*[.\-/년]\s*)?(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?\.?(?:\s*\([월화수목금토일]\))?"


def extract_deadline(body, posted):  # body: 본문 줄 목록
    """'마감/접수/신청/모집/제출/응모' 문장에서 '~ 날짜' 또는 '날짜 까지'를 찾는다. 후보가 하나일 때만 반환."""
    found = set()
    for line in body:
        if not re.search(r"마감|접수|신청|모집|제출|응모", line):
            continue
        for pat in (r"[~∼～]\s*" + DATE, DATE + r"\s*(?:\d{1,2}:\d\d\s*)?까지"):
            for y, mo, d in re.findall(pat, line):
                mo, d = int(mo), int(d)
                yr = int(y) if y else posted.year + (1 if mo < posted.month - 1 else 0)  # 연도 없으면 게시일 기준
                try:
                    found.add(date(yr, mo, d))
                except ValueError:
                    pass
    found = {d for d in found if posted <= d <= posted + timedelta(days=366)}
    return found.pop().isoformat() if len(found) == 1 else None


def collect_notices(boards, state, errors):
    raw = {}
    for b in boards:
        try:
            posts = parse_board(fetch(b["url"] if b["type"] == "home" else b["url"] + "?page=1&row=100"), b)
            if not posts:
                raise ValueError("글 목록을 찾지 못함")
            raw[b["url"]] = [p for p in posts if is_contest(p["title"])]
        except Exception as e:
            print("FAIL", b["college"], e)
            errors.append(b["college"])
            raw[b["url"]] = state.get("boards", {}).get(b["url"], [])  # 이전 데이터 유지
    posts = list({p["url"]: p for ps in raw.values() for p in ps}.values())  # 같은 게시판 중복 제거
    groups = merge(posts, [b["college"] for b in boards if b["college"] != "본부"])
    ids, deadlines = state.get("ids", {}), state.get("deadlines", {})
    notices = []
    for g in groups:
        ps = g["posts"]  # 날짜순
        cols = list(dict.fromkeys(p["college"] for p in ps))
        nid = next((ids[p["url"]] for p in ps if p["url"] in ids), None) or hashlib.sha1(ps[0]["url"].encode()).hexdigest()[:12]
        for p in ps:
            ids[p["url"]] = nid
        main = next((p for p in ps if p["college"] == "본부"), ps[0])
        notices.append({"id": nid, "title": main["title"], "url": main["url"], "date": ps[0]["date"],
                        "scope": scope_of(cols), "colleges": cols, "_posts": ps})
    notices.sort(key=lambda n: (n["date"], n["id"]), reverse=True)
    notices = notices[:30]
    for n in notices:  # 마감일: 본문에서, 글마다 한 번만 읽고 state에 저장
        for p in [x for x in n["_posts"] if x["url"] == n["url"]] + [x for x in n["_posts"] if x["url"] != n["url"]]:
            if p.get("body") is False:
                continue
            if p["url"] not in deadlines:
                try:
                    page = fetch(p["url"])
                    i = page.find('class="artclView"')
                    deadlines[p["url"]] = extract_deadline(body_lines(page[i:i + 30000]) if i >= 0 else [], date.fromisoformat(p["date"]))
                except Exception as e:
                    print("본문 실패", p["url"], e)
                    continue
            if deadlines[p["url"]]:
                break
        n["deadline"] = next((deadlines.get(p["url"]) for p in n["_posts"] if deadlines.get(p["url"])), None)
        del n["_posts"]
    keep = {p["url"] for ps in raw.values() for p in ps}
    state["boards"] = raw
    state["ids"] = {u: i for u, i in ids.items() if u in keep}
    state["deadlines"] = {u: d for u, d in deadlines.items() if u in keep}
    return notices


# ---------- 뉴스 ----------
def parse_rss(xml, category, source):
    items = []
    for it in ET.fromstring(xml.encode() if isinstance(xml, str) else xml).iter("item"):
        title, link = text(it.findtext("title")), (it.findtext("link") or "").strip().replace("http://", "https://", 1)
        if not title or not link.startswith("https://") or NEWS_EXCLUDE.search(title):
            continue
        raw = it.findtext("pubDate") or ""
        try:
            d = datetime.strptime(raw.strip()[:25], "%a, %d %b %Y %H:%M:%S").date().isoformat()
        except ValueError:
            d = (re.search(r"\d{4}-\d\d-\d\d", raw) or [None])[0]
        ex = re.sub(r"\s*The post .* appeared first on .*$", "", text(it.findtext("description")))[:300] or None  # 워드프레스 꼬리말 제거
        items.append({"id": hashlib.sha1(link.encode()).hexdigest()[:12], "category": category, "title": title,
                      "url": link, "source": source, "date": d, "excerpt": ex})
    return items


def same_story(a, b):
    na, nb = norm_title(a), norm_title(b)
    return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.6


def pick_news(items):
    out = []
    for cat in ("AI", "에듀테크", "교육"):
        chosen = []
        for it in sorted((i for i in items if i["category"] == cat), key=lambda i: i["date"] or "", reverse=True):
            if len(chosen) < 4 and not any(same_story(it["title"], o["title"]) for o in out + chosen):
                chosen.append(it)
        out += chosen
    return out


def collect_news(state, errors):
    items = []
    for cat, src, url in NEWS_FEEDS:
        try:
            got = parse_rss(fetch(url), cat, src)
            if not got:
                raise ValueError("기사 없음")
            state.setdefault("news", {})[url] = got
        except Exception as e:
            print("FAIL", src, e)
            errors.append(src)
            got = state.get("news", {}).get(url, [])
        items += got
    return pick_news(items)


def main():
    boards = json.load(open("boards.json", encoding="utf-8"))
    try:
        state = json.load(open("state.json", encoding="utf-8"))
    except FileNotFoundError:
        state = {}
    errors = []
    feed = {"updatedAt": datetime.now(KST).isoformat(timespec="seconds"), "errors": errors,
            "notices": collect_notices(boards, state, errors), "news": collect_news(state, errors)}
    json.dump(feed, open("docs/feed.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(state, open("state.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"notices={len(feed['notices'])} news={len(feed['news'])} errors={errors}")


if __name__ == "__main__":
    main()
