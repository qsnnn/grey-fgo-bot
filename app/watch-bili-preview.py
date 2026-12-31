"""Render new dynamic-bot snapshots to local files without a messaging sink."""

import argparse
import json
import re
import runpy
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PREVIEW = ROOT / "data/bili-preview"
DATABASE = PREVIEW / "windows-x64-jre/dynamic-bot/data/dynamic.db"
ACCOUNT = "233108841"
CHINA = timezone(timedelta(hours=8))
renderer = runpy.run_path(str(ROOT / "render-bili-dynamic.py"))
render = renderer["render"]


def render_new(database, output, since, native=False):
    ledger = output.parent / "qq-sent.json"
    sent = set(json.loads(ledger.read_text(encoding="utf-8"))) if ledger.exists() else set()
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        snapshots = db.execute(
            """SELECT source_update_json FROM source_update_snapshot
               WHERE source_plugin = 'bilibili-publisher' AND event_type = 'dynamic.created'
               AND CAST(json_extract(source_update_json, '$.occurredAtEpochSeconds') AS INTEGER) >= ?
               ORDER BY json_extract(source_update_json, '$.occurredAtEpochSeconds')""",
            (since,),
        ).fetchall()

    for (raw,) in snapshots:
        post = json.loads(raw)
        publisher = post["publisher"]
        if str(publisher["key"]["externalId"]) != ACCOUNT:
            continue
        # Each snapshot has one stable Bilibili post ID.
        post_id = post["key"].get("externalId")
        if not re.fullmatch(r"[0-9]+", str(post_id)):
            raise ValueError("Missing Bilibili dynamic ID")
        path = output / f"{post_id}.{'json' if native else 'png'}"
        if f"{post_id}.png" in sent or path.name in sent or path.exists():
            continue
        original_text = "".join(
            node.get("text", "")
            for block in post["payload"].get("blocks", []) if block["type"] == "TEXT"
            for node in block["content"]["nodes"]
        )
        if re.search(r"恭喜[\s\S]*?(?:中奖|中獎)", original_text):
            continue
        text = []
        images = []
        links = []
        for block in post["payload"].get("blocks", []):
            if block["type"] == "TEXT":
                text.append("".join(node["text"] for node in block["content"]["nodes"]))
                links.extend(node["url"] for node in block["content"]["nodes"]
                             if node.get("type") == "LINK" and node.get("url"))
            elif block["type"] == "IMAGE":
                images.extend(item["image"]["uri"] for item in block["images"])
            elif block["type"] == "MEDIA_CARD" and block["card"]["kind"] == "VIDEO":
                card = block["card"]
                text.extend(value for value in [card.get("title"), card.get("description")] if value)
                if card.get("cover"):
                    images.append(card["cover"]["uri"])
                if re.fullmatch(r"BV[a-zA-Z0-9]+", card.get("id", "")):
                    links.append("https://www.bilibili.com/video/" + card["id"])
        links.append(post.get("link") or "https://t.bilibili.com/" + post_id)
        published = datetime.fromtimestamp(post["occurredAtEpochSeconds"], CHINA)
        content = {
            "published_epoch": post["occurredAtEpochSeconds"],
            "author": publisher["name"],
            "avatar": (publisher.get("avatar") or {}).get("uri"),
            "published": published.strftime("B 站官号动态 · %Y-%m-%d %H:%M"),
            "text": "\n\n".join(text),
            "images": images,
            "url": "https://t.bilibili.com/" + post_id,
            "links": list(dict.fromkeys(links)),
        }
        if native:
            # Keep original public content in the queue. The sender renders a
            # single card, including older pending JSON queues, before upload.
            temporary = path.with_suffix('.tmp')
            temporary.write_text(json.dumps(content, ensure_ascii=False), encoding='utf-8')
            temporary.replace(path)
        else:
            render(content, path)
        print(f"Saved local image for {post_id}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--output", type=Path, default=PREVIEW / "new-posts")
    parser.add_argument("--since", type=int, required=True)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    while True:
        if not args.once:
            try:
                from astrbot_plugin_food_fgo.group_policy import GroupPolicy
                from astrbot_plugin_food_fgo.checkin_reminder import deliver_due
                deliver_due(GroupPolicy(ROOT/'data/astrbot/group-policy.sqlite'),ROOT)
            except Exception as error:
                print('Check-in reminder tick failed: '+type(error).__name__,file=sys.stderr,flush=True)
        try:
            destination = PREVIEW / "qq-send.json"
            sending = not args.once and args.output.resolve() == PREVIEW / "new-posts" and destination.is_file()
            since = max(args.since, json.loads(destination.read_text())["since"]) if sending else args.since
            output = PREVIEW / "qq-queue" if sending else args.output
            output.mkdir(parents=True, exist_ok=True)
            render_new(args.database.resolve(), output, since, native=sending)
            if sending:
                subprocess.run(["node", str(ROOT / "send-bili-preview.mjs")], check=True, timeout=240)
        except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.SubprocessError) as error:
            print(f"Local preview failed: {type(error).__name__}", file=sys.stderr, flush=True)
            if args.once:
                raise
        if args.once:
            break
        time.sleep(3)
