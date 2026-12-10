# -*- coding: utf-8 -*-
"""
下書き記事の中の「不安をあおる言葉」「監修」を、やさしい言い方に直す。
該当する段落だけをClaudeで書き換え、意味・HTMLの形は変えない。公開済みの記事は触らない。
"""
import os
import re
import json
import base64
import requests
import anthropic

WORDS = ["異常", "手遅れ", "放置", "今すぐ", "危険", "深刻", "取り返し", "早急", "一刻", "監修"]
WP_URL = os.environ["WP_URL"].rstrip("/")
token = base64.b64encode(
    f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'.encode()
).decode("utf-8")
HEAD = {"Authorization": f"Basic {token}", "Content-Type": "application/json"}
client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
BLOCK = re.compile(r"<(p|li|h2|h3|td)\b[^>]*>.*?</\1>", re.S | re.I)

PROMPT = """次の文章は、お子さんのことばの相談室のブログ記事から取り出した一部分です。
読むお母さんが安心できる、寄り添う書き方に直してください。

ルール:
- 意味や事実は変えない。医学的に不正確になる変更はしない
- 「異常」「手遅れ」「放置すると」「今すぐ」「危険」「深刻」「早急」など、不安をあおる言い方を、穏やかで正確な言い方に言い換える
  （例：「個人差があります」「気になるときは相談できます」「早めに相談すると安心です」）
- 「聴力に異常がないか」など、医療として中立な使い方は、そのままでよい
- 「監修」という言葉は使わず、「解説」などにする
- HTMLタグ（strong, u, span style など）と、いちばん外側のタグ（p, li, h2, h3, td）は、そのまま残す
- 長さはほぼ同じにする。名前の名乗りはしない
- 入力と同じ数・同じ順の、文字列のJSON配列だけを返す（説明やコードブロックは付けない）

入力:
"""


def rewrite(blocks):
    for _ in range(2):
        msg = client.messages.create(
            model="claude-sonnet-4-6", max_tokens=6000,
            messages=[{"role": "user", "content": PROMPT + json.dumps(blocks, ensure_ascii=False)}],
        )
        t = msg.content[0].text
        try:
            out = json.loads(t[t.index("["): t.rindex("]") + 1])
        except Exception:
            continue
        if len(out) != len(blocks):
            continue
        ok = True
        for a, b in zip(blocks, out):
            ma, mb = re.match(r"<(\w+)", a), re.match(r"<(\w+)", b)
            if ma and (not mb or ma.group(1).lower() != mb.group(1).lower()):
                ok = False
        if ok:
            return out
    return None


posts, page = [], 1
while True:
    r = requests.get(f"{WP_URL}/wp-json/wp/v2/posts", headers=HEAD,
                     params={"status": "draft", "per_page": 100, "page": page, "orderby": "id", "order": "asc",
                             "context": "edit", "_fields": "id,title,content"}, timeout=90)
    if r.status_code == 400 or not r.json():
        break
    r.raise_for_status()
    posts.extend(r.json())
    page += 1
posts = [p for p in posts if p["id"] >= 3000]
print(f"下書き {len(posts)} 本を確認します")

fixed = 0
for p in posts:
    raw = p["content"]["raw"]
    title = p["title"]["raw"]
    new_title = re.sub(r"【言語聴覚士監修】", "【言語聴覚士が解説】", title).replace("監修", "解説")

    spans = [(m.start(), m.end()) for m in BLOCK.finditer(raw) if any(w in m.group(0) for w in WORDS)]
    if not BLOCK.search(raw):  # HTMLではない古い形式 → 行ごと
        spans = [(m.start(), m.end()) for m in re.finditer(r"[^\n]+", raw) if any(w in m.group(0) for w in WORDS)]
    if not spans and new_title == title:
        continue

    new_raw = raw
    if spans:
        blocks = [raw[s:e] for s, e in spans]
        out = rewrite(blocks)
        if out is None:
            print(f"⚠️ #{p['id']} 書き換えに失敗したのでスキップ")
            continue
        for (s, e), new in sorted(zip(spans, out), key=lambda x: -x[0][0]):
            new_raw = new_raw[:s] + new + new_raw[e:]
        print(f"✏️ #{p['id']} {title}  （{len(spans)}か所）")
        for a, b in list(zip(blocks, out))[:2]:
            print("   前: " + re.sub(r"<[^>]+>", "", a)[:110])
            print("   後: " + re.sub(r"<[^>]+>", "", b)[:110])
    data = {}
    if new_raw != raw:
        data["content"] = new_raw
    if new_title != title:
        data["title"] = new_title
        print(f"✏️ #{p['id']} タイトル: {title} → {new_title}")
    if data:
        u = requests.post(f"{WP_URL}/wp-json/wp/v2/posts/{p['id']}", headers=HEAD, json=data, timeout=90)
        u.raise_for_status()
        fixed += 1

print(f"==== 修正した記事: {fixed} 本 / 確認: {len(posts)} 本 ====")
