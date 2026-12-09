# -*- coding: utf-8 -*-
"""重複する下書きをゴミ箱に移す（完全削除はしない。WordPressのゴミ箱から戻せる）"""
import os
import base64
import requests

WP_URL = os.environ["WP_URL"].rstrip("/")
token = base64.b64encode(
    f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'.encode()
).decode("utf-8")
HEAD = {"Authorization": f"Basic {token}"}

# SEOで同じ検索語を取り合うため、1本に絞る（#3003を残す）
TRASH_IDS = [3028]

for pid in TRASH_IDS:
    r = requests.get(f"{WP_URL}/wp-json/wp/v2/posts/{pid}", headers=HEAD,
                     params={"context": "edit", "_fields": "id,status,title"}, timeout=60)
    r.raise_for_status()
    info = r.json()
    if info["status"] != "draft" or pid < 3000:
        print(f"スキップ（下書きではない/対象外）: #{pid} {info['status']}")
        continue
    d = requests.delete(f"{WP_URL}/wp-json/wp/v2/posts/{pid}", headers=HEAD, timeout=60)  # force未指定=ゴミ箱へ
    d.raise_for_status()
    print(f"🗑️ ゴミ箱に移しました: #{pid} 「{info['title']['raw']}」")
