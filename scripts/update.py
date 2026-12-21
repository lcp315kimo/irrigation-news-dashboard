#!/usr/bin/env python3
"""每日整理農田水利署相關新聞：3 類（台中管理處／署本部／其他管理處）× 正向／負面。
來源：Google News RSS（新聞媒體＋政府公告＋社群貼文查詢）。每則附出處、連結、發布時間。
歷史累積於 data.json，依 URL 去重；只收過去 24 小時內發布者（首次執行同樣）。
"""
import json, re, sys, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

TZ = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"

OTHER_OFFICES = ["宜蘭管理處","北基管理處","桃園管理處","石門管理處","新竹管理處","苗栗管理處",
 "南投管理處","彰化管理處","雲林管理處","嘉南管理處","高雄管理處","屏東管理處","臺東管理處",
 "台東管理處","花蓮管理處","七星管理處","瑠公管理處"]
TAICHUNG = ["臺中管理處","台中管理處","臺中農田水利會","台中農田水利會","iatch"]  # 臺＝台，兩種寫法都歸台中管理處類

QUERIES = [
 "農田水利署 臺中管理處", "農田水利署 台中管理處",
 "農田水利署", "農業部農田水利署",
 "農田水利署 管理處",
 "site:ia.gov.tw 農田水利署", "site:gov.tw 農田水利署 管理處",
 "site:facebook.com 農田水利署", "site:facebook.com 管理處 農田水利",
]

NEGATIVE = ["抗議","陳情","爭議","停水","缺水","弊案","調查","災害","損失","質疑","批評","投訴",
 "糾紛","訴訟","違法","違規","罰","崩塌","淹水","乾旱","枯水","限水","輪灌爭議","水污染","污染",
 "死亡","受傷","意外","故障","損壞","停灌","休耕爭議","不滿","怒","控訴","檢舉","貪污","圖利",
 "延宕","跳票","反彈","罷免","彈劾","糾正","疏失","失職","被盜","竊","詐騙","勒索","駭客"]
POSITIVE = ["表揚","獲獎","完工","啟用","便民","利多","成果","補助","改善","提升","創新","合作",
 "簽署","開幕","揭牌","通水","供水穩定","節水","智慧","永續","推廣","活動","宣導","感謝","肯定",
 "第一名","優良","典範","慶祝","豐收","嘉年華","體驗","教育","培訓","交流","參訪"]

def fetch(query):
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(query + " when:1d") + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            root = ET.fromstring(r.read())
    except Exception as e:
        print(f"fetch failed {query}: {e}", file=sys.stderr); return []
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate") or ""
        src_el = it.find("source")
        source = (src_el.text.strip() if src_el is not None and src_el.text else "")
        # Google News title 常為「標題 - 出處」
        if not source and " - " in title:
            source = title.rsplit(" - ", 1)[1].strip()
        if source and title.endswith(" - " + source):
            title = title[: -(len(source) + 3)].strip()
        try:
            published = parsedate_to_datetime(pub).astimezone(TZ)
        except Exception:
            continue
        items.append({"title": title, "url": link, "source": source or "未知出處",
                      "publishedAt": published.strftime("%Y-%m-%d %H:%M"), "_dt": published})
    return items

EXCLUDE = ["招標公告","採購公告","決標公告","免費代辦","商家","徵才","甄選公告","雜湊值驗證"]

def classify(item):
    if any(k in item["title"] for k in EXCLUDE):
        return None
    text = item["title"] + " " + item["source"]
    if any(k in text for k in TAICHUNG):
        category = "台中管理處"
    elif any(k in text for k in OTHER_OFFICES):
        category = "其他管理處"
    elif "農田水利" in text or "管理處" in text:
        category = "農田水利署"
    else:
        return None
    neg = [k for k in NEGATIVE if k in item["title"]]
    pos = [k for k in POSITIVE if k in item["title"]]
    if neg and len(neg) >= len(pos):
        sentiment, reason = "負面", "標題含負面關鍵詞：" + "、".join(neg[:3])
    elif pos:
        sentiment, reason = "正向", "標題含正向關鍵詞：" + "、".join(pos[:3])
    else:
        sentiment, reason = "正向", "中性報導，依規則歸入正向"
    office = next((o for o in OTHER_OFFICES if o in text), "")
    return {**{k: v for k, v in item.items() if not k.startswith("_")},
            "category": category, "sentiment": sentiment, "reason": reason, "office": office}

def main():
    now = datetime.now(TZ)
    cutoff = now - timedelta(hours=24)
    seen, found = set(), []
    total = 0
    for q in QUERIES:
        time.sleep(2)
        for item in fetch(q):
            total += 1
            if item["_dt"] < cutoff or item["url"] in seen:
                continue
            seen.add(item["url"])
            tkey = re.sub(r"\s+", "", item["title"])[:40]
            if tkey in seen:
                continue
            seen.add(tkey)
            c = classify(item)
            if c:
                found.append(c)
    found.sort(key=lambda x: x["publishedAt"], reverse=True)

    if DATA.exists():
        data = json.loads(DATA.read_text(encoding="utf-8"))
    else:
        data = {"updatedAt": "", "schedule": "每天 07:00、12:00、16:00 整理過去 24 小時新聞（公開頁 07:17、12:17、16:17 更新），僅保留 30 日內新聞", "checks": []}
    def norm(t):
        return re.sub(r"[\s\W_]+", "", t, flags=re.UNICODE)[:60]
    # 清理已存在的重複紀錄（同正規化標題保留最早一筆），並排除非新聞頁
    seen_titles = set()
    for chk in data["checks"]:
        kept = []
        for f in chk["findings"]:
            k = norm(f["title"])
            if k in seen_titles or any(x in f["title"] for x in EXCLUDE):
                continue
            seen_titles.add(k); kept.append(f)
        chk["findings"] = kept
    known = {f["url"] for chk in data["checks"] for f in chk["findings"]}
    new = [f for f in found if f["url"] not in known and norm(f["title"]) not in seen_titles]
    counts = {}
    for f in new:
        counts[(f["category"], f["sentiment"])] = counts.get((f["category"], f["sentiment"]), 0) + 1
    data["checks"].append({
        "checkedAt": now.strftime("%Y-%m-%d %H:%M"),
        "resultCount": total, "newCount": len(new),
        "summary": "；".join(f"{c}{s} {n} 則" for (c, s), n in sorted(counts.items())) or "本次無新增新聞",
        "findings": new,
    })
    # 僅保留 30 日內新聞與整理紀錄
    keep_from = (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M")
    for chk in data["checks"]:
        chk["findings"] = [f for f in chk["findings"] if f["publishedAt"] >= keep_from]
    data["checks"] = [c for c in data["checks"] if c["checkedAt"] >= keep_from]
    data["updatedAt"] = now.strftime("%Y-%m-%d %H:%M")
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"checked {total}, new {len(new)}, counts {counts}")

if __name__ == "__main__":
    main()
