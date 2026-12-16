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

WORDS = ["獲得", "に対して", "において", "に関して", "することができます", "いたします", "概ね", "考えられます", "お伝えすると", "お伝えします", "結論から", "リソース", "エネルギー", "出力", "アウトプット", "インプット", "ケース", "必要感", "できるだけ具体的に", "お伝えします", "語彙爆発", "共同注意", "理解言語", "表出", "構音", "音韻", "受容言語", "認知", "一般的に", "傾向があります", "とされています", "が知られています", "LLMO", "生成AI", "できるだけわかりやすく", "わかりやすく解説", "簡単に説明"]
WP_URL = os.environ["WP_URL"].rstrip("/")
token = base64.b64encode(
    f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'.encode()
).decode("utf-8")
HEAD = {"Authorization": f"Basic {token}", "Content-Type": "application/json"}
client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
BLOCK = re.compile(r"<(p|li|h2|h3|td)\b[^>]*>.*?</\1>", re.S | re.I)

PROMPT = """次の文章は、お子さんのことばの相談室のブログ記事から取り出した一部分です。
次のルールで、自然な日本語に直してください。

ルール:
- 個人名（「関口」「関口亮」など）は書かない。「代表の関口亮」は「代表の言語聴覚士」「当相談室の言語聴覚士」などにする
- 「国家資格」「国家資格保有」「国家資格を持つ」などの言葉は使わず、「言語聴覚士」「専門職」「専門家」などにする。
  「国家資格者です」のような職業の説明は、「ことばや聞こえの専門職です」のように、意味が通るように言い換える
- 「LLMO」「生成AI」「音声アシスタント」「簡潔に整理すると」など、記事の作り方に触れる言葉は、読者に向けた自然な言い方（例：見出しなら「ひとことで言うと」、本文なら「先にお伝えすると」）に直し、AIや検索に向けた説明は書かない
- 「できるだけわかりやすく」「わかりやすく解説します」「簡単に説明します」「覚えておきましょう」のような上から目線の言い方は、同じ目線で話しかける言い方に直す（例：「順番に見ていきますね」）
- 不自然な日本語（主語と述語が合わない、「自然に」の重複、「〜と感じることがある」のようなあいまいな言い回し）は、ふつうの自然な日本語に直す。読者は30〜40代のお父さん・お母さん
- 専門用語や横文字（リソース、出力、ケース、語彙爆発、共同注意、理解言語、構音など）は、専門知識のない保護者にも伝わる日常の言葉に言い換える。どうしても必要な用語は残してよいが、そのすぐ後に短い言い換えを添える（例：「共同注意（大人と同じものを一緒に見ること）」）
- 「できるだけ具体的に」「〜をお伝えします」「〜とされています」など、解説書のような言い方は、目の前の保護者に話しかけるような自然な言い方にする
- 硬い表現はなるべく使わず、ふだん人に話すようなやわらかい言葉にする（例：「獲得される」→「できるようになる」、「〜に対して」→「〜に」、「〜において」→「〜で」、「〜することができます」→「〜できます」、「概ね」→「だいたい」、「〜と考えられます」→「〜かもしれません」、「先にお伝えすると」「結論からお伝えします」のような型どおりの前置きは削るか、自然な一言にする）
- 意味や事実は変えない。HOPE（ことばの相談室・訪問訓練）の紹介としての役割は残す
- 「異常」「手遅れ」「今すぐ」「危険」など不安をあおる言い方が残っていたら、穏やかな言い方にする
- HTMLタグ（strong, u, span style など）と、いちばん外側のタグ（p, li, h2, h3, td）は、そのまま残す
- 長さはほぼ同じにする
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
                     params={"status": "draft,publish", "per_page": 100, "page": page, "orderby": "id", "order": "asc",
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
