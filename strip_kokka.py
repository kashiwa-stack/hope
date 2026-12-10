# -*- coding: utf-8 -*-
"""下書き・公開済みの自動生成記事から「国家資格」の表記を取り除く（言語聴覚士とだけ書く）"""
import os
import re
import base64
import requests

WP_URL = os.environ["WP_URL"].rstrip("/")
token = base64.b64encode(
    f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'.encode()
).decode("utf-8")
HEAD = {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

RULES = [
    (r"言語聴覚士[（(]\s*国家資格[^）)]*[）)]", "言語聴覚士"),
    (r"[（(]\s*国家資格[^）)]*[）)]", ""),
    (r"国家資格[（(]言語聴覚士[）)]を?持つ", "言語聴覚士の"),
    (r"国家資格を持つ言語聴覚士", "言語聴覚士"),
    (r"国家資格である言語聴覚士", "言語聴覚士"),
    (r"国家資格をもつ言語聴覚士", "言語聴覚士"),
    (r"国家資格を持つ専門家", "言語聴覚士"),
    (r"国家資格を持った言語聴覚士", "言語聴覚士"),
    (r"国家資格の言語聴覚士", "言語聴覚士"),
]


def clean(t):
    for pat, rep in RULES:
        t = re.sub(pat, rep, t)
    return t


fixed = 0
left = []
for status in ["draft", "publish"]:
    page = 1
    while True:
        r = requests.get(f"{WP_URL}/wp-json/wp/v2/posts", headers=HEAD,
                         params={"status": status, "per_page": 100, "page": page, "orderby": "id", "order": "asc",
                                 "context": "edit", "_fields": "id,title,content"}, timeout=90)
        if r.status_code == 400 or not r.json():
            break
        r.raise_for_status()
        for p in r.json():
            if p["id"] < 3000:
                continue
            raw, title = p["content"]["raw"], p["title"]["raw"]
            new_raw, new_title = clean(raw), clean(title)
            data = {}
            if new_raw != raw:
                data["content"] = new_raw
            if new_title != title:
                data["title"] = new_title
            if data:
                requests.post(f"{WP_URL}/wp-json/wp/v2/posts/{p['id']}", headers=HEAD, json=data,
                              timeout=90).raise_for_status()
                fixed += 1
            for m in re.finditer(r".{0,25}国家資格.{0,25}", re.sub(r"<[^>]+>", "", new_raw)):
                left.append(f"#{p['id']}: {m.group(0)}")
        page += 1

print(f"==== 修正した記事: {fixed} 本 ====")
print(f"==== まだ「国家資格」が残っている箇所: {len(left)} ====")
for x in left[:40]:
    print(x)
