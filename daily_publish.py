# -*- coding: utf-8 -*-
"""
毎日1回実行するスクリプト
  1. 下書きが残っていれば、いちばん古い1本を公開する
  2. 下書きがなくなったら、前回の公開から3日以上たっていれば、
     新しい記事を生成して公開する（それ以外の日は何もしない）
"""
import os
import re
import base64
from datetime import datetime, timezone, timedelta

import requests

WP_URL = os.environ["WP_URL"].rstrip("/")
GAP_DAYS = 3  # 下書きがなくなった後の更新間隔（日）


def auth():
    cred = f'{os.environ["WP_USERNAME"]}:{os.environ["WP_APP_PASSWORD"]}'
    token = base64.b64encode(cred.encode()).decode("utf-8")
    return {"Authorization": f"Basic {token}"}


def get_posts(status, order):
    r = requests.get(
        f"{WP_URL}/wp-json/wp/v2/posts",
        headers=auth(),
        params={
            "status": status,
            "orderby": "date",
            "order": order,
            "per_page": 1,
            "context": "edit",
            "_fields": "id,title,date_gmt,content,link",
        },
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


def looks_like_markdown(raw):
    """古い記事に残っている # や ** をHTMLに直す必要があるか"""
    if re.search(r"<h2|<p>", raw):
        return False
    return bool(re.search(r"^#{1,3} |\*\*", raw, re.M))


def md_to_html(raw):
    import markdown
    raw = re.sub(r"^\s*# .*\n", "", raw, count=1)  # 先頭のタイトル行は除く
    return markdown.markdown(raw, extensions=["extra"])


def publish(post):
    data = {"status": "publish"}
    raw = post.get("content", {}).get("raw", "")
    if looks_like_markdown(raw):
        data["content"] = md_to_html(raw)
        print("   ℹ️ Markdown記号をHTMLに変換して公開します")
    r = requests.post(
        f"{WP_URL}/wp-json/wp/v2/posts/{post['id']}",
        headers={**auth(), "Content-Type": "application/json"},
        json=data,
        timeout=60,
    )
    r.raise_for_status()
    title = post.get("title", {}).get("raw", "")
    print(f"✅ 公開しました: #{post['id']} 「{title}」 {r.json().get('link', '')}")


def main():
    drafts = get_posts("draft", "asc")
    if drafts:
        print("📋 下書きが残っているので、古い1本を公開します")
        publish(drafts[0])
        return

    print("📋 下書きはありません。前回の公開日を確認します")
    latest = get_posts("publish", "desc")
    if latest:
        last = datetime.fromisoformat(latest[0]["date_gmt"]).replace(tzinfo=timezone.utc)
        elapsed = datetime.now(timezone.utc) - last
        print(f"   前回の公開: {last:%Y-%m-%d %H:%M} UTC（{elapsed.days}日前）")
        if elapsed < timedelta(days=GAP_DAYS) - timedelta(hours=6):
            print("⏭️ まだ3日たっていないので、今日は何もしません")
            return

    print("📝 新しい記事を生成して公開します")
    os.environ["WP_POST_STATUS"] = "publish"
    import auto_blog
    auto_blog.main()


if __name__ == "__main__":
    main()
