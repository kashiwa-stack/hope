# -*- coding: utf-8 -*-
"""
#3044 と #3049（どちらも小学校入学前のチェックリスト）を1本にまとめる。
  - #3044 を統合後の記事に書き換える（下書きのまま）
  - #3049 はゴミ箱へ移す（完全削除はしない）
"""
import os
import re
import base64
import requests
import anthropic

import auto_blog  # 記事ルール・サービス情報を再利用する

KEEP_ID, DROP_ID = 3044, 3049
WP_URL = os.environ["WP_URL"].rstrip("/")
token = base64.b64encode(
    f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'.encode()
).decode("utf-8")
HEAD = {"Authorization": f"Basic {token}"}
FENCE = chr(96) * 3


def get(pid):
    r = requests.get(f"{WP_URL}/wp-json/wp/v2/posts/{pid}", headers=HEAD,
                     params={"context": "edit", "_fields": "id,status,title,content"}, timeout=60)
    r.raise_for_status()
    return r.json()


a, b = get(KEEP_ID), get(DROP_ID)
assert a["status"] == "draft" and b["status"] == "draft", "下書きではないので中止"

prompt = f"""あなたは言語聴覚士（国家資格）として、次の2本の記事を、SEOを意識して1本の記事にまとめてください。
2本はどちらも「小学校入学前の子どものことば」のチェックリスト記事で、内容が重なっています。

{auto_blog.HOPE_SERVICE_INFO}

{auto_blog.BLOG_RULES}

【まとめ方】
- 両方にある有益な内容は残し、重複は1回にまとめる。チェック項目は漏らさない
- 発音（構音）のチェックと、言語発達（語彙・文の組み立て・聞く力）のチェックの両方を入れる
- 新しいタイトルは「小学校入学前の発音・言語発達チェックリスト」を軸に、32字以内で自然につける
- 文字数は2500〜3500字
- 出力形式は、1行目に「TITLE: 新しいタイトル」、2行目以降は記事本文のHTMLのみ（見出しは h2 と h3、段落は p、箇条書きは ul と li）
- #、*、---、コードブロック記号は使わない。名前の名乗りもしない

【記事A】タイトル: {a['title']['raw']}
{a['content']['raw']}

【記事B】タイトル: {b['title']['raw']}
{b['content']['raw']}
"""

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
msg = client.messages.create(model="claude-sonnet-4-6", max_tokens=8000,
                             messages=[{"role": "user", "content": prompt}])
text = msg.content[0].text.strip()
text = re.sub(r"^" + FENCE + r"[a-zA-Z]*\s*", "", text)
text = re.sub(r"\s*" + FENCE + r"\s*$", "", text)

m = re.match(r"TITLE:\s*(.+)\n", text)
assert m, "タイトル行が見つかりません"
title = m.group(1).strip()
body = text[m.end():].strip()
assert "<h2" in body and len(body) > 1500, "本文が短すぎるので中止"

print("新タイトル:", title)
print("本文の文字数:", len(re.sub(r"<[^>]+>", "", body)))
print("----- 本文（冒頭1200字） -----")
print(re.sub(r"<[^>]+>", "", body)[:1200])

r = requests.post(f"{WP_URL}/wp-json/wp/v2/posts/{KEEP_ID}",
                  headers={**HEAD, "Content-Type": "application/json"},
                  json={"title": title, "content": body}, timeout=90)
r.raise_for_status()
print(f"✅ #{KEEP_ID} を統合記事に更新しました（下書きのまま）")

d = requests.delete(f"{WP_URL}/wp-json/wp/v2/posts/{DROP_ID}", headers=HEAD, timeout=60)
d.raise_for_status()
print(f"🗑️ #{DROP_ID} をゴミ箱に移しました")
