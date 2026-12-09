# -*- coding: utf-8 -*-
"""下書き・予約・承認待ちの投稿を一覧表示する（確認用。何も変更しない）"""
import os
import base64
import requests

WP_URL = os.environ["WP_URL"].rstrip("/")
token = base64.b64encode(
    f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'.encode()
).decode("utf-8")
HEAD = {"Authorization": f"Basic {token}"}

for status in ["draft", "pending", "future", "private"]:
    page = 1
    rows = []
    while True:
        r = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            headers=HEAD,
            params={"status": status, "per_page": 100, "page": page,
                    "orderby": "id", "order": "asc",
                    "_fields": "id,title,date,slug,featured_media,link"},
            timeout=60,
        )
        if r.status_code == 400 or not r.json():
            break
        r.raise_for_status()
        rows.extend(r.json())
        page += 1
    print(f"==== {status}: {len(rows)} 件 ====")
    for p in rows:
        mark = "記事" if p["id"] >= 3000 else "★記事ではない可能性"
        print(f'{p["id"]}\t{mark}\timg={p["featured_media"]}\t{p["date"][:10]}\t{p["title"]["rendered"]}')
