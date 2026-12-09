# -*- coding: utf-8 -*-
"""下書き記事の重複（タイトル・本文の近さ）を調べる確認用スクリプト。何も変更しない"""
import os
import re
import base64
import requests

WP_URL = os.environ["WP_URL"].rstrip("/")
token = base64.b64encode(
    f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'.encode()
).decode("utf-8")
HEAD = {"Authorization": f"Basic {token}"}

posts, page = [], 1
while True:
    r = requests.get(
        f"{WP_URL}/wp-json/wp/v2/posts", headers=HEAD,
        params={"status": "draft", "per_page": 100, "page": page, "orderby": "id", "order": "asc",
                "_fields": "id,title,content"}, timeout=90)
    if r.status_code == 400 or not r.json():
        break
    r.raise_for_status()
    posts.extend(r.json())
    page += 1
posts = [p for p in posts if p["id"] >= 3000]


def norm_title(t):
    t = re.sub(r"【[^】]*】", "", t)
    return re.sub(r"[\s、。？！?!・（）()「」『』…]", "", t)


def grams(s, n):
    return {s[i:i + n] for i in range(max(0, len(s) - n + 1))}


def jac(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


for p in posts:
    p["t"] = norm_title(p["title"]["rendered"])
    p["tg"] = grams(p["t"], 2)
    text = re.sub(r"<[^>]+>", "", p["content"]["rendered"])
    p["text"] = re.sub(r"\s+", "", text)
    p["cg"] = grams(p["text"], 6)

pairs = []
for i in range(len(posts)):
    for j in range(i + 1, len(posts)):
        a, b = posts[i], posts[j]
        ts, cs = jac(a["tg"], b["tg"]), jac(a["cg"], b["cg"])
        if ts >= 0.35 or cs >= 0.12:
            pairs.append((ts, cs, a, b))
pairs.sort(key=lambda x: -(x[0] + x[1] * 2))
print(f"記事数 {len(posts)} / 候補ペア {len(pairs)}")
for ts, cs, a, b in pairs[:40]:
    print(f'PAIR {a["id"]} vs {b["id"]} title={ts:.2f} body={cs:.2f} len={len(a["text"])}/{len(b["text"])}')
    print(f'   A: {a["title"]["rendered"]}')
    print(f'   B: {b["title"]["rendered"]}')
