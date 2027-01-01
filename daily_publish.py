# -*- coding: utf-8 -*-
"""
1日2回（朝10時・夕方6時）実行するスクリプト
  1. 下書きが残っていれば、いちばん古い1本を公開する（1日2本）
  2. 下書きがなくなったら、前回の公開から3日以上たっていれば、
     新しい記事を生成して公開する（それ以外の日は何もしない）
"""
import os
import re
import base64
from datetime import datetime, timezone, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# サイトに一時的につながらないときは、間をあけて最大3回やり直す
# （このファイルの送信は既存記事の更新だけなので、やり直しても記事は二重にならない）
http = requests.Session()
http.mount("https://", HTTPAdapter(max_retries=Retry(
    total=3,
    backoff_factor=10,
    status_forcelist=[500, 502, 503, 504],
    allowed_methods=None,
    raise_on_status=False,
)))

WP_URL = os.environ["WP_URL"].rstrip("/")
RAMP_UNTIL_TOTAL = int(os.environ.get("RAMP_UNTIL_TOTAL", "0"))  # 公開済みがこの本数になるまでは、間隔をあけずに公開する（0なら使わない）
GAP_DAYS = 3  # 下書きがなくなった後の更新間隔（日）
MIN_ARTICLE_ID = int(os.environ.get("MIN_ARTICLE_ID", "3000"))  # これより小さいIDは自動生成記事ではないので触らない
NEVER_PUBLISH = [222] if os.environ.get("SITE", "kashiwa") == "kashiwa" else []  # 公開してはいけないページ（柏のテーマのダミーページ）
PUBLISH_DRAFTS = os.environ.get("PUBLISH_DRAFTS", "1") == "1"  # 0なら下書きは公開せず、新記事の生成だけ行う（横浜）


def auth():
    cred = f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'
    token = base64.b64encode(cred.encode()).decode("utf-8")
    return {"Authorization": f"Basic {token}"}


def get_posts(status, order, per_page=1):
    r = http.get(
        f"{WP_URL}/wp-json/wp/v2/posts",
        headers=auth(),
        params={
            "status": status,
            "orderby": "id",
            "order": order,
            "per_page": per_page,
            "context": "edit",
            "_fields": "id,title,date_gmt,content,link",
        },
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


def has_symbols(raw):
    """# や ** など、読者に違和感を与える記号が残っているか"""
    return bool(re.search(r"```|^\s*#{1,6}\s|\*\*|^\s*[*]\s|^\s*-{3,}\s*$", raw, re.M))


def clean_content(raw):
    """Markdown記号をHTMLに直し、残った記号も取り除く"""
    import markdown
    raw = re.sub(r"^\s*```[a-zA-Z]*\s*", "", raw)
    raw = re.sub(r"\s*```\s*$", "", raw)
    raw = re.sub(r"^\s*# .*\n", "", raw, count=1)  # 先頭のタイトル行は除く
    html = markdown.markdown(raw, extensions=["extra"])
    html = html.replace("**", "")
    html = re.sub(r"(?m)^\s*#{1,6}\s+", "", html)
    html = re.sub(r"<p>\s*[*#]+\s*</p>", "", html)
    return html


def publish(post):
    data = {"status": "publish"}
    raw = post.get("content", {}).get("raw", "")
    if has_symbols(raw):
        data["content"] = clean_content(raw)
        print("   ℹ️ # や ** などの記号をHTMLに直して公開します")
    r = http.post(
        f"{WP_URL}/wp-json/wp/v2/posts/{post['id']}",
        headers={**auth(), "Content-Type": "application/json"},
        json=data,
        timeout=60,
    )
    r.raise_for_status()
    title = post.get("title", {}).get("raw", "")
    print(f"✅ 公開しました: #{post['id']} 「{title}」 {r.json().get('link', '')}")


def fix_recent_published():
    """直近に公開した記事に記号などが残っていたら、HTMLに直す"""
    for p in get_posts("publish", "desc", per_page=5):
        raw = p.get("content", {}).get("raw", "")
        if p["id"] in NEVER_PUBLISH or p["id"] < MIN_ARTICLE_ID or not has_symbols(raw):
            continue
        r = http.post(
            f"{WP_URL}/wp-json/wp/v2/posts/{p['id']}",
            headers={**auth(), "Content-Type": "application/json"},
            json={"content": clean_content(raw)},
            timeout=60,
        )
        r.raise_for_status()
        print(f"🧹 記号を直しました: #{p['id']}")


def revert_never_publish():
    for pid in NEVER_PUBLISH:
        r = http.get(
            f"{WP_URL}/wp-json/wp/v2/posts/{pid}",
            headers=auth(),
            params={"context": "edit", "_fields": "id,status"},
            timeout=60,
        )
        if r.ok and r.json().get("status") == "publish":
            http.post(
                f"{WP_URL}/wp-json/wp/v2/posts/{pid}",
                headers={**auth(), "Content-Type": "application/json"},
                json={"status": "draft"},
                timeout=60,
            ).raise_for_status()
            print(f"↩️ 公開されていたので下書きに戻しました: #{pid}")


def published_within_hours(hours=6):
    """直近hours時間以内にブログ記事（IDがMIN_ARTICLE_ID以上）を公開済みか"""
    r = http.get(
        f"{WP_URL}/wp-json/wp/v2/posts",
        headers=auth(),
        params={"status": "publish", "orderby": "date", "order": "desc", "per_page": 20, "_fields": "id,date_gmt"},
        timeout=60,
    )
    r.raise_for_status()
    for p in r.json():
        if p["id"] < MIN_ARTICLE_ID:
            continue
        last = datetime.fromisoformat(p["date_gmt"]).replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - last < timedelta(hours=hours)
    return False


def count_published():
    """公開済みの記事の合計数"""
    r = http.get(
        f"{WP_URL}/wp-json/wp/v2/posts",
        headers=auth(),
        params={"status": "publish", "per_page": 1, "_fields": "id"},
        timeout=60,
    )
    r.raise_for_status()
    return int(r.headers.get("X-WP-Total", "0"))


def main():
    revert_never_publish()
    fix_recent_published()
    if published_within_hours(6):
        print("⏭️ 直近6時間以内に公開済みなので、今回は公開しません（二重公開の防止）")
        return
    drafts = [d for d in get_posts("draft", "asc", per_page=100) if d["id"] >= MIN_ARTICLE_ID] if PUBLISH_DRAFTS else []
    if drafts:
        print("📋 下書きが残っているので、古い1本を公開します")
        publish(drafts[0])
        return

    print("📋 下書きはありません。前回の公開日を確認します")
    ramping = RAMP_UNTIL_TOTAL > 0 and count_published() < RAMP_UNTIL_TOTAL
    if ramping:
        print(f"🚀 公開済みが{RAMP_UNTIL_TOTAL}本になるまでは、1日2回のペースで公開します")
    latest = get_posts("publish", "desc")
    if latest and not ramping:
        last = datetime.fromisoformat(latest[0]["date_gmt"]).replace(tzinfo=timezone.utc)
        elapsed = datetime.now(timezone.utc) - last
        print(f"   前回の公開: {last:%Y-%m-%d %H:%M} UTC（{elapsed.days}日前）")
        if elapsed < timedelta(days=GAP_DAYS) - timedelta(hours=6):
            print("⏭️ まだ3日たっていないので、今日は何もしません")
            return

    print("📝 新しい記事を生成して公開します")
    os.environ["WP_POST_STATUS"] = os.environ.get("NEW_POST_STATUS") or "publish"
    import auto_blog
    auto_blog.main()


if __name__ == "__main__":
    main()
