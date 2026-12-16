# -*- coding: utf-8 -*-
"""
HOPE ブログ全自動生成スクリプト
================================
キーワード選択 → Claude記事生成 → DALL-E画像生成（失敗時スキップ） → WordPress自動投稿

必要な環境変数（GitHub Secrets に設定すること）:
  ANTHROPIC_API_KEY   : AnthropicのAPIキー
  PEXELS_API_KEY      : PexelsのAPIキー（アイキャッチ画像用。未設定時は画像なしで投稿）
  WP_URL              : WordPressサイトURL（例: https://hope-kids.com）
  WP_USERNAME         : WordPressのユーザー名（例: admin）
  WP_APP_PASSWORD     : WordPressのアプリケーションパスワード
"""

import os
import json
import random
import base64
import tempfile
import sys
from datetime import datetime
from pathlib import Path

import anthropic
import openpyxl
import requests

# ============================================================
# 設定
# ============================================================
KEYWORDS_FILE   = "hope-kids_keywords.xlsx"
USED_FILE       = "used_keywords.json"
WP_POST_STATUS  = os.environ.get("WP_POST_STATUS", "draft")  # 通常は下書き。daily_publish.py から実行するときは publish
PRIORITY_ORDER  = ["高", "中", "低"]

# ============================================================
# HOPEサービス情報（プロンプトに埋め込む）
# ============================================================
HOPE_SERVICE_INFO = """
【サービス概要】
名称: ことばの相談室・訪問訓練 HOPE
運営者: 言語聴覚士
所在地: 千葉県柏市若柴2-8 三貴ハウス207号室
対応エリア: 柏市・流山市を中心に千葉・茨城・埼玉・東京（訪問対応あり）
サービス: 言語聴覚士による訪問・通所の言語訓練（自費・保険外・診断書不要）
対象: ことばの遅れ・発音・吃音・学習支援・発達障害など言語に困りのあるお子さん
強み①: 言語聴覚士による完全個別訓練
強み②: 訪問対応で自宅で受けられる（下の子がいても・通えなくても大丈夫）
強み③: 診断書・受給者証不要。グレーゾーン・診断待ちでも利用可
URL: https://hope-kids.com/
問い合わせ: https://hope-kids.com/contact-us
"""

# ============================================================
# 記事生成ルール（プロンプトに埋め込む）
# ============================================================
BLOG_RULES = """
【記事生成ルール】
■ 最優先ルール：安心と寄り添い（他のどのルールより優先する）
- 読者は「うちの子は大丈夫？」と不安なお父さん・お母さん。焦らせたり、危機感をあおって相談や申し込みに急がせる書き方は絶対にしない
- 「異常」「遅れている」「手遅れ」「放置すると」「今すぐ」「危険」「深刻」など、不安をあおる言葉は使わない。必要なら「ゆっくりな子もいます」「個人差があります」「気になる点があれば相談できます」のように言い換える
- 書き出しは、まず気持ちを受け止める一文から始める（例：「心配になりますよね」「そう感じるのは自然なことです」）
- 「お母さんの関わり方のせい」と受け取れる表現は避け、責めない。「今できていること」を認める言葉を入れる
- 「様子を見ていい目安」と「相談したほうがいい目安」を、穏やかな言い方でセットで示す。相談は「早く行かないといけない」ではなく「迷ったら、気軽に聞いてもらえます」という位置づけにする
- 記事の最後は、不安をあおらず、「ひとりで抱え込まなくて大丈夫です」という安心で締める
- タイトルや本文に「監修」という言葉は使わない（実際に確認した記事かどうか保証できないため）。「言語聴覚士が解説」などにとどめる

■ 基本
- 文字数: 2000〜3500文字
- 文体: 「です・ます調」。専門用語には平易な説明を添える
- 見出し: H2（3〜5個）、H3（各2〜3個）
- 対象読者: 30〜40代の、お子さんのことばで悩むお父さん・お母さん（「お母さん」だけに限定せず、「保護者の方」「ご家庭」なども使う）

■ 必須要素
1. リード文（最初の200字以内）
   - 悩みへの共感 + この記事でわかること
2. 最初の答えの段落
   - リード文の直後に、「〇〇とは？」「〇〇の原因は？」といった疑問に、2〜3文で短く答える段落を置く。見出しは「ひとことで言うと」「先に結論から」など、読者にとって自然な言葉にする
   - この記事の作り方や目的に触れる言葉（LLMO、SEO、生成AI、AI、音声アシスタント、ChatGPT、検索、引用、要約向け など）は、見出しにも本文にも絶対に書かない
3. E-E-A-T強化
   - 「言語聴覚士が解説」「専門家の視点から」を自然に2〜3回
4. 地域キーワード
   - 柏市・流山市を本文・見出しに自然に盛り込む
5. 記事末尾CTA（必ず以下をそのまま入れる）
   ---
   ことばの遅れや発音・吃音でお困りの場合は、柏市・流山市を中心に訪問対応している
   言語聴覚士のHOPEに、まずは無料でご相談ください。
   → [無料相談はこちら](https://hope-kids.com/contact-us)
   ---

■ 執筆姿勢
- 不安をあおらず、安心と受診目安をセットで示す
- 「様子見」で終わらせず、何を見ればよいかを具体化
- 数値は幅をもって提示（例: 「74〜80%前後」）
- 治療法は適応と家庭相性を書く
- 神経多様性の視点を入れつつ、支援の必要性もぼかさない

■ 文章のクセ（AIっぽさを消す）※とても重要
- 「〜が大切です」「〜と言えるでしょう」「〜ではないでしょうか」「いかがでしたか」「〜について解説します」「まとめると」を使わない。使うなら記事全体で1回まで
- 「ここがポイントです」「必見」「徹底解説」のような決まり文句を使わない
- 全部の段落を同じ長さ・同じ型（結論→理由→まとめ）にしない。短い一文だけの段落や、少しくだけた言い回しを混ぜる
- 「〜という方も多いのではないでしょうか」と読者を代弁しすぎない。実際の保護者の声として「うちの子、〇〇なんです」という言葉を1〜2か所入れる
- 現場の言語聴覚士として話す口調にする。「私がお子さんを見ていて感じるのは」「ご家庭でよく聞くのは」など、一人称を自然に使う（1記事に2〜3回）
- 名前や年齢を作った具体的な症例は書かない。「よくあるのは、こんな場面です」のように一般化した例にとどめる
- 箇条書きや「3つのポイント」を多用しない。記事全体で1〜2か所まで
- 見出しは堅い名詞止めだけにせず、「〇〇って治るの？」「様子を見ていい？」のように、お母さんの言葉に近いものを混ぜる
- 「〜することが可能です」「〜を行います」など硬い表現は、「〜できます」「〜します」にする

- 「国家資格」という言葉は書かない。肩書きは「言語聴覚士」とだけ書く（「言語聴覚士（国家資格）」のようにしない）
- 執筆者の個人名（関口など）は一切書かない。「言語聴覚士の〇〇が解説します」のような名乗りや自己紹介もしない。必要なときは「私」「当相談室の言語聴覚士」とだけ書く

■ 言葉づかい・日本語の自然さ（とても重要）
- 硬い表現はなるべく使わず、ふだん人に話すようなやわらかい言葉で書く。例：「獲得する」→「できるようになる」、「〜に対して」→「〜に」、「〜において」→「〜で」、「〜することができます」→「〜できます」、「〜に関して」→「〜について」→できれば言い換える、「概ね」→「だいたい」、「〜であり」→「〜で」、「〜と考えられます」→「〜かもしれません」、「先にお伝えすると」「結論からお伝えします」のような型どおりの前置きは使わない
- 読者はことばの専門知識がない保護者。専門用語（語彙爆発、共同注意、理解言語、構音、音韻など）や横文字は原則使わず、日常の言葉で書く。どうしても必要な用語だけ、すぐ後に「（大人と同じものを一緒に見ること）」のような短い言い換えを添える
- 次の言い方は使わない：「できるだけ具体的に」「できるだけわかりやすく」「〜をお伝えします」「〜に答えられるように書きました」「この記事では〜を解説します」のような記事の自己紹介、「リソース」「エネルギー」「処理」「出力」「アウトプット」「ケース」「タイプ」「必要感」「背景」「傾向」「一般的に」「〜と言います（用語の言い直し）」の多用。専門用語は必要最小限にし、日常の言葉（「ことばを出す力」「理解している」「話せる」など）で書く
- 導入は、記事の説明をせず、親の気持ちや場面の描写（「〜って、気になりますよね」「ある日ふと、〜に気づいて」）から自然に本題に入る。「先に結論から」「ひとことで言うと」などの決まった見出しは、毎回は使わない
- 実際に目の前の保護者に話しかけるように書く。解説書のような客観的な書き方（「〜とされています」「〜が知られています」）は最小限にする
- 目標は「経験のある言語聴覚士が、自分の言葉で書いた」と読者が感じる文章。AIが書いたと感じさせる文は、ひとつも残さない
- 「〜という点が重要です」「〜することが求められます」「〜といえます」「〜において」「〜に関して」「〜のような」の多用、体言止めの連続、「まず」「次に」「最後に」の機械的な並べ方、同じ文末（〜です。〜です。）の連続を避ける
- 文の長さにばらつきを出す。短い文、少し話し言葉に近い文（「〜なんですよね」「〜ということも多いです」程度）を混ぜる
- 「〜の方もいらっしゃいます」「〜する傾向があります」のような、一般論でぼかした文を続けない。現場で見ている具体的な場面（絵本を読むとき、保育園のお迎えのとき、食事中など）で語る
- 「〜のでしょうか？」と問いかけて自分で答える形を、1記事に1回までにする
- 読者を上から教える言い方をしない。「できるだけわかりやすく」「わかりやすく解説します」「簡単に説明します」「覚えておきましょう」「〜しなければなりません」は使わない。同じ立場で話しかけるように書く
- 主語と述語がかみ合う、ふつうの日本語で書く。「自然に」を何度も使わない。「〜と感じることがある」「〜はあります」のような、あいまいで不自然な言い回しを避け、「〜することもあります」「〜な子が多いです」のように言い切る（断定してはいけない内容は「個人差があります」で受ける）
- 書いたあとで声に出して読み、不自然な箇所は直してから出力する
- 「〇〇区」のような地名は、必要なときだけ自然な文脈で1〜2回出す。区名を並べたり、無理に挿入しない

■ 禁止事項
- 競合他社の実名
- 「〇〇は発達障害です」などの断言
- 「必ず治ります」など根拠のない断定
"""

# ============================================================
# サイト切り替え（SITE=yokohama のとき横浜向けにする。未指定は柏）
# ============================================================
SITE = os.environ.get("SITE", "kashiwa")
YOKOHAMA_AREA = (
    "横浜市全域（鶴見区・神奈川区・西区・中区・南区・保土ケ谷区・磯子区・金沢区・港北区・戸塚区・"
    "港南区・旭区・緑区・瀬谷区・栄区・都筑区・青葉区・泉区。近隣地域も訪問可能）"
)
if SITE == "yokohama":
    USED_FILE = "used_keywords_yokohama.json"


def adapt_for_site(text):
    """横浜サイト用に、地域名・URLを置き換える（柏のときは何もしない）"""
    if SITE != "yokohama" or not isinstance(text, str):
        return text
    text = text.replace("所在地: 千葉県柏市若柴2-8 三貴ハウス207号室\n", "")
    text = text.replace("対応エリア: 柏市・流山市を中心に千葉・茨城・埼玉・東京（訪問対応あり）",
                        "対応エリア: " + YOKOHAMA_AREA)
    text = text.replace("https://hope-kids.com", "https://yokohama.hope-kids.com")
    text = text.replace("柏市・流山市", "横浜市").replace("柏市, 流山市", "横浜市")
    text = text.replace("柏市", "横浜市").replace("流山市", "横浜市")
    text = text.replace("千葉・茨城・埼玉・東京", "神奈川・東京")
    text = text.replace("訪問・通所の言語訓練", "訪問の言語訓練")
    return text


def adapt_keywords(keywords):
    """横浜用にキーワードを置き換える。柏・流山にしかない話題は除き、重複も除く"""
    if SITE != "yokohama":
        return keywords
    import re as _re_kw
    out, seen = [], set()
    for k in keywords:
        blob = f"{k['keyword']} {k['title']}"
        if _re_kw.search(r"柏の葉|流山|つくばエクスプレス|柏駅", blob):
            continue
        k = dict(k)
        for f in ("keyword", "title", "persona"):
            if isinstance(k.get(f), str):
                k[f] = adapt_for_site(k[f]).replace("千葉県", "神奈川県").replace("千葉", "神奈川").replace("柏", "横浜")
        if k["keyword"] in seen:
            continue
        seen.add(k["keyword"])
        out.append(k)
    return out


HOPE_SERVICE_INFO = adapt_for_site(HOPE_SERVICE_INFO)
BLOG_RULES = adapt_for_site(BLOG_RULES)
if SITE == "yokohama":
    BLOG_RULES += """
■ 横浜向けの追加ルール（柏のサイトと内容が重ならないようにするため、必ず守る）
- 地域は「横浜市」を基本にする。区名は文脈上必要なときだけ1〜2回、自然に出す（並べたり無理に入れたりしない）。サービスは「訪問」のみで、通所・来所・教室に通う形は行っていないので、そうした記述は一切しない。他の地域（柏・流山・千葉県など）の話は書かない
- 横浜市ならではの情報を、1記事に1〜2か所入れる。次のように、確かな範囲にとどめる:
  ・各区の区役所（こども家庭支援課）に、発達やことばの相談ができる
  ・横浜市には地域療育センターがあり、相談・療育の窓口になっている（利用には申込・相談が必要）
  ・公的な療育・通所サービスを使う場合は、受給者証が必要になる（当相談室は訪問のみで、受給者証がなくても利用できる）
  ・横浜市は広く、区によって移動に時間がかかるため、自宅に来てもらえる訪問型が助けになる
- 施設名、電話番号、料金、受付時間、開所日など、確かでない具体情報は書かない。わからないことは「お住まいの区役所に確認してください」と案内する
- 書き出し、例え話、見出しの切り口は、柏のサイトの記事と同じ型にならないよう、横浜の暮らし（通勤・通学の移動、マンション暮らし、坂道の多い街並みなど）に寄せて変える
"""


# フォーマット別の書き方ガイド
FORMAT_GUIDE = {
    "解説記事":    "原因→症状→対処法の流れで専門知識をやさしい言葉で（約2500字）",
    "実践記事":    "番号リスト＋具体的なやり方。今日からできることを（約2000字）",
    "Q&A記事":     "よくある疑問に直接答える形式（約2000字）",
    "チェックリスト": "表形式で年齢別・症状別に一覧化（約1500字＋表）",
    "地域ガイド":  "「柏市で〇〇するには？」形式で地域名を前面に（約1500字）",
    "比較記事":    "「AとBの違いは？」形式で検索意図に直接回答（約2000字）",
    "専門解説":    "難しい概念をやさしい言葉で（約2500字）",
    "共感記事":    "保護者の気持ちに寄り添う。自責感・孤独感を軽減（約2000字）",
    "相談ガイド":  "「どこに相談すればいいか」を段階的に案内（約1800字）",
    "費用解説":    "費用・料金体系を丁寧に。HOPEの自費サービスも自然に紹介（約1500字）",
    "対応記事":    "学校・園・家庭での具体的な対応方法を実践的に（約2000字）",
}

# ============================================================
# キーワード管理
# ============================================================

def load_keywords():
    """Excelからキーワード一覧を読み込む"""
    wb = openpyxl.load_workbook(KEYWORDS_FILE)
    ws = wb.active
    keywords = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            continue  # ヘッダーをスキップ
        no, category, keyword, title, persona, priority, fmt = row
        if no is None:
            continue
        keywords.append({
            "no": int(no),
            "category": category,
            "keyword": keyword,
            "title": title,
            "persona": persona,
            "priority": priority or "中",
            "format": fmt or "解説記事",
        })
    return keywords


def _read_used(path):
    if Path(path).exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def load_used_keywords():
    """使用済みキーワードのIDリストを読み込む。
    柏と横浜で同じ話題を書かないよう、両方のサイトの使用済みをまとめて返す"""
    used = []
    for p in ("used_keywords.json", "used_keywords_yokohama.json"):
        used.extend(_read_used(p))
    return sorted(set(used))


def save_used_keyword(no):
    """使用したキーワードIDを、このサイト用のファイルに記録する"""
    used = _read_used(USED_FILE)
    if no not in used:
        used.append(no)
    with open(USED_FILE, "w", encoding="utf-8") as f:
        json.dump(used, f, ensure_ascii=False, indent=2)


def pick_keyword(keywords, used_ids):
    """優先度順（高→中→低）でランダムに1件選ぶ。全消化したらリセット"""
    available = [k for k in keywords if k["no"] not in used_ids]
    if not available:
        print("⚠️ 全キーワードを消化しました。リセットして最初から始めます。")
        with open(USED_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)
        available = keywords

    # 優先度順に選ぶ
    for priority in PRIORITY_ORDER:
        group = [k for k in available if k["priority"] == priority]
        if group:
            return random.choice(group)

    return random.choice(available)


# ============================================================
# 記事生成（Claude API）
# ============================================================

def generate_article(kw: dict) -> str:
    """Claude APIで記事を生成する"""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    format_hint = FORMAT_GUIDE.get(kw["format"], "解説記事形式で書く（約2000字）")

    prompt = f"""あなたは言語聴覚士として、以下の条件でWordPressブログ記事を書いてください。

{HOPE_SERVICE_INFO}

{BLOG_RULES}

【今回の記事情報】
- No: {kw['no']}
- カテゴリ: {kw['category']}
- メインキーワード: {kw['keyword']}
- 記事タイトル（参考）: {kw['title']}
- 検索意図ペルソナ: {kw['persona']}
- フォーマット: {kw['format']}
  書き方: {format_hint}

【出力形式】
HTML形式で記事本文のみを出力してください。
- 見出しは <h2>、<h3> タグを使用（# や ## は使わない）
- 箇条書きは <ul><li> タグを使用（* や - は使わない）
- 段落は <p> タグで囲む
- リンクは <a href="..."> タグを使用
- HTMLタグ以外の特殊記号（#・*・**・---など）は使わない

【文字装飾ルール】読者（お母さん）が読みやすいよう、以下を自然に使ってください：
- 重要な専門用語・ポイント → <strong>太字</strong>
- 特に伝えたいキーフレーズ（1文に1〜2箇所まで）→ <u>下線</u>
- 強調したい数字・チェックポイント → <span style="color:#e8632a;font-weight:bold;">オレンジ色太字</span>
- 安心・ポジティブな表現 → <span style="color:#2e8b57;">グリーン色</span>
- 使い過ぎ禁止：装飾は段落あたり最大2〜3箇所。多用すると逆に読みにくくなる
記事末尾にWordPress設定を以下の形式で付けてください：

---【WordPress設定】---
カテゴリ: {kw['category']}
タグ: {kw['keyword']}, 柏市, 流山市, 言語聴覚士
パーマリンク: （英語スラッグ例を提案）
メタディスクリプション（120字以内）: （検索意図に応答する文）
"""

    prompt = adapt_for_site(prompt)
    print(f"📝 Claude APIで記事を生成中: {kw['title']}")
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}]
    )

    import re as _fence_re
    text = message.content[0].text.strip()
    text = _fence_re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = _fence_re.sub(r"\s*```\s*$", "", text)
    return text


# ============================================================
# 画像生成（DALL-E 3）
# ============================================================

IMAGE_SEARCH_MAP = {
    "通級":     ["japanese school hallway", "classroom desk empty sunlight", "school backpack desk"],
    "ことば":   ["picture book open", "wooden toys table", "soft light window room"],
    "言語":     ["picture book open", "alphabet blocks wooden", "children books shelf"],
    "吃音":     ["calm lake morning", "green leaves sunlight", "blue sky clouds"],
    "場面緘黙": ["quiet forest path", "soft morning light window", "calm water reflection"],
    "発達":     ["building blocks colorful", "crayons colorful drawing", "spring flowers field"],
    "構音":     ["wooden toys table", "balloon colorful sky", "soap bubbles sunlight"],
    "サ行":     ["picture book open", "pencil notebook desk", "soap bubbles sunlight"],
    "読み書き": ["pencil notebook desk", "open notebook pencil", "books stack desk"],
    "聴覚":     ["headphones desk", "wind chime summer", "water ripple calm"],
    "自閉":     ["colorful puzzle pieces", "sand garden pattern", "soft pastel texture"],
    "訓練":     ["wooden toys table", "building blocks colorful", "pencil notebook desk"],
    "支援":     ["japanese house living room", "tea cup window light", "plant sunlight room"],
    "相談":     ["tea cup window light", "notebook pen desk", "japanese house entrance"],
    "幼児":     ["wooden toys table", "balloon colorful sky", "toy room kids"],
    "小学":     ["school backpack desk", "japanese classroom empty", "pencil case notebook"],
    "保育":     ["kindergarten room toys", "colorful building blocks", "picture book open"],
    "費用":     ["calculator notebook desk", "coins jar piggy bank", "notebook pen coffee"],
    "柏市":     ["japanese residential street", "chiba japan town", "japanese neighborhood trees"],
    "流山市":   ["japanese river park", "japan town sunset", "japanese park cherry blossom"],
}
IMAGE_DEFAULTS = [
    "soft morning light window",
    "green leaves sunlight",
    "wooden toys table",
    "japanese house living room",
    "picture book open",
    "japanese classroom empty",
    "toy room kids",
    "spring flowers field",
]


def generate_image(kw: dict) -> bytes:
    """Pexelsからアジア系の写真を取得して画像データを返す"""
    text = f"{kw['keyword']} {kw['title']}"
    candidates = IMAGE_DEFAULTS
    for jp, cands in IMAGE_SEARCH_MAP.items():
        if jp in text:
            candidates = cands
            break
    term = random.choice(candidates)
    print(f"🖼️ Pexelsで画像検索: {term}")
    r = requests.get(
        "https://api.pexels.com/v1/search",
        headers={"Authorization": os.environ["PEXELS_API_KEY"]},
        params={"query": term, "per_page": 15, "orientation": "landscape", "size": "large"},
        timeout=20,
    )
    r.raise_for_status()
    photos = r.json().get("photos", [])
    if not photos:
        raise ValueError(f"'{term}' で写真が見つかりませんでした")
    photo = random.choice(photos)
    img_response = requests.get(photo["src"]["large2x"], timeout=30)
    img_response.raise_for_status()
    return img_response.content


# ============================================================
# WordPress投稿
# ============================================================

def get_wp_auth():
    """WordPressの認証ヘッダーを返す"""
    username = os.environ["WP_USERNAME"]
    app_password = os.environ["WP_APP_PASSWORD"]
    credentials = f"{username}:{app_password}"
    token = base64.b64encode(credentials.encode()).decode("utf-8")
    return {"Authorization": f"Basic {token}"}


def upload_image_to_wp(image_bytes: bytes, filename: str) -> int:
    """画像をWordPressメディアライブラリにアップロードしてIDを返す"""
    wp_url = os.environ["WP_URL"].rstrip("/")
    headers = get_wp_auth()
    headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    headers["Content-Type"] = "image/jpeg"

    print(f"⬆️ WordPressに画像をアップロード中...")
    response = requests.post(
        f"{wp_url}/wp-json/wp/v2/media",
        headers=headers,
        data=image_bytes,
        timeout=60,
    )
    response.raise_for_status()
    media_id = response.json()["id"]
    print(f"   → メディアID: {media_id}")
    return media_id


def parse_wp_settings(article_text: str) -> dict:
    """記事末尾のWordPress設定ブロックを解析する"""
    settings = {
        "slug": "",
        "meta_description": "",
        "tags": [],
        "category": "",
    }

    lines = article_text.split("\n")
    in_settings = False
    for line in lines:
        if "【WordPress設定】" in line:
            in_settings = True
            continue
        if not in_settings:
            continue
        if line.startswith("パーマリンク"):
            slug_part = line.split(":", 1)[-1].strip()
            # スラッグ例から英語部分だけ取り出す
            import re
            match = re.search(r'[a-z][a-z0-9\-]+', slug_part)
            if match:
                settings["slug"] = match.group()
        elif line.startswith("メタディスクリプション"):
            settings["meta_description"] = line.split(":", 1)[-1].strip()
        elif line.startswith("タグ"):
            tags_str = line.split(":", 1)[-1].strip()
            settings["tags"] = [t.strip() for t in tags_str.split(",") if t.strip()]
        elif line.startswith("カテゴリ"):
            settings["category"] = line.split(":", 1)[-1].strip()

    return settings


def get_or_create_tag(wp_url, headers, tag_name) -> int:
    """タグIDを取得（なければ作成）"""
    r = requests.get(
        f"{wp_url}/wp-json/wp/v2/tags",
        headers=headers,
        params={"search": tag_name},
    )
    data = r.json()
    if data:
        return data[0]["id"]
    r2 = requests.post(
        f"{wp_url}/wp-json/wp/v2/tags",
        headers=headers,
        json={"name": tag_name},
    )
    return r2.json()["id"]


def post_to_wordpress(article_text: str, kw: dict, media_id: int = 0) -> str:
    """WordPressに記事を投稿してURLを返す"""
    wp_url = os.environ["WP_URL"].rstrip("/")
    auth_headers = get_wp_auth()
    content_headers = {**auth_headers, "Content-Type": "application/json"}

    # 記事本文（WordPress設定ブロックを除いた部分）
    body = article_text
    if "---【WordPress設定】---" in article_text:
        body = article_text.split("---【WordPress設定】---")[0].strip()
    import re as _re0
    body = _re0.sub(r"^```[a-zA-Z]*\s*", "", body)
    body = _re0.sub(r"\s*```\s*$", "", body).strip()

    # WordPress設定の解析
    wp_settings = parse_wp_settings(article_text)

    # タイトルを抽出（HTML h1タグ優先、なければkw["title"]）
    import re as _re
    title = kw["title"]
    h1_match = _re.search(r'<h1[^>]*>(.*?)</h1>', body, _re.IGNORECASE | _re.DOTALL)
    if h1_match:
        title = _re.sub(r'<[^>]+>', '', h1_match.group(1)).strip()

    # タグIDの取得・作成
    tag_ids = []
    for tag_name in wp_settings.get("tags", [kw["keyword"], "柏市", "流山市", "言語聴覚士"]):
        try:
            tag_id = get_or_create_tag(wp_url, auth_headers, tag_name)
            tag_ids.append(tag_id)
        except Exception:
            pass

    # スラッグ
    slug = wp_settings.get("slug") or f"hope-blog-{kw['no']}"

    post_data = {
        "title": title,
        "content": body,
        "status": WP_POST_STATUS,
        "slug": slug,
        "tags": tag_ids,
        "excerpt": wp_settings.get("meta_description", ""),
        "author": 1,  # デフォルトの投稿者（必要なら変更）
    }

    # アイキャッチ画像がある場合のみ設定
    if media_id:
        post_data["featured_media"] = media_id

    # 認証テスト（/users/me で認証が通るか確認）
    print(f"🌐 投稿先URL: {wp_url}")
    print(f"🔑 WordPress認証テスト中...")
    try:
        auth_test = requests.get(
            f"{wp_url}/wp-json/wp/v2/users/me",
            headers=auth_headers,
            timeout=30,
        )
        if auth_test.status_code == 200:
            me = auth_test.json()
            print(f"   ✅ 認証OK: ユーザー={me.get('name')} / ロール={me.get('roles')}")
        else:
            print(f"   ⚠️ 認証テスト失敗: HTTP {auth_test.status_code}")
            print(f"   詳細: {auth_test.text[:300]}")
    except Exception as auth_err:
        print(f"   ⚠️ 認証テストがタイムアウト/エラー（スキップして投稿続行）: {auth_err}")

    print(f"📤 WordPressに記事を投稿中...")
    response = requests.post(
        f"{wp_url}/wp-json/wp/v2/posts",
        headers=content_headers,
        json=post_data,
        timeout=30,
    )
    if not response.ok:
        print(f"⚠️ WP APIエラー HTTP {response.status_code}: {response.text[:500]}")
    response.raise_for_status()
    post_url = response.json().get("link", "")
    print(f"   → 投稿URL: {post_url}")
    return post_url


# ============================================================
# メイン処理
# ============================================================

def main():
    print("=" * 50)
    print(f"🚀 HOPE ブログ自動生成スタート: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 50)

    # 1. キーワード選択
    keywords = load_keywords()
    used_ids = load_used_keywords()
    kw = pick_keyword(keywords, used_ids)
    print(f"\n📌 選択キーワード: No.{kw['no']} 「{kw['keyword']}」")
    print(f"   タイトル: {kw['title']}")
    print(f"   カテゴリ: {kw['category']} / 優先度: {kw['priority']} / フォーマット: {kw['format']}")

    # 2. 記事生成
    article_text = generate_article(kw)
    print(f"\n✅ 記事生成完了（{len(article_text)}文字）")

    # 3. 画像生成（失敗しても記事投稿は続行する）
    media_id = 0
    pexels_key = os.environ.get("PEXELS_API_KEY", "")
    if pexels_key:
        try:
            image_bytes = generate_image(kw)
            print(f"✅ 画像生成完了（{len(image_bytes) // 1024}KB）")

            # 4. 画像アップロード
            filename = f"hope-blog-{kw['no']}-{datetime.now().strftime('%Y%m%d')}.jpg"
            media_id = upload_image_to_wp(image_bytes, filename)
            print(f"✅ 画像アップロード完了")
        except Exception as img_err:
            print(f"⚠️ 画像生成/アップロード失敗（スキップして記事投稿を続行）: {img_err}")
    else:
        print("⚠️ PEXELS_API_KEY 未設定のため画像をスキップ")

    # 5. 記事投稿
    post_url = post_to_wordpress(article_text, kw, media_id)
    print(f"✅ 記事投稿完了")

    # 6. 使用済みとして記録
    save_used_keyword(kw["no"])

    # 7. 最終投稿情報をファイルに保存（デバッグ・確認用）
    wp_url_env = os.environ.get("WP_URL", "未設定")
    last_post = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "keyword_no": kw["no"],
        "keyword": kw["keyword"],
        "title": kw["title"],
        "wp_url": wp_url_env,
        "post_link": post_url,
    }
    with open("last_post_info_yokohama.json" if SITE == "yokohama" else "last_post_info.json", "w", encoding="utf-8") as f:
        json.dump(last_post, f, ensure_ascii=False, indent=2)
    print(f"💾 投稿情報を last_post_info.json に保存しました")

    print("\n" + "=" * 50)
    print(f"🎉 完了！")
    print(f"   キーワード: No.{kw['no']} 「{kw['keyword']}」")
    print(f"   投稿URL: {post_url}")
    print(f"   投稿先サイト: {wp_url_env}")
    print(f"   残りキーワード: {len(keywords) - len(load_used_keywords())}件")
    print("=" * 50)


if __name__ == "__main__":
    main()
