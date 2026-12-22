#!/usr/bin/env python3
"""Sync submitted Miracle Dojo video reviews from Supabase to local UNWIND folders.

- Pulls all reviews from public.video_reviews (latest review per video_id)
- Copies clean Approved videos (Approved + Message Clear + Visuals Clear) into:
    /Volumes/UNWIND /01 SacredHub/Miracle Dojo/READY_TO_PUBLISH/
- Writes a Markdown report of Approved and Needs Work notes to:
    /Volumes/UNWIND /01 SacredHub/Miracle Dojo/REVIEW_SUMMARY.md
"""

import json
import os
import shutil
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

SUPABASE_URL = "https://nosbspqiusdacelxivgt.supabase.co"
SUPABASE_KEY = "sb_publishable_MIlrhIwQjIsTtC9lpDoQwg_VVFQwlFJ"

UNWIND_ROOT = Path("/Volumes/UNWIND ")
MIRACLE_DOJO_DIR = UNWIND_ROOT / "01 SacredHub/Miracle Dojo"
LUCK_DOJO_DIR = UNWIND_ROOT / "01 SacredHub/Luck Dojo"
READY_DIRS = {
    "miracle-dojo": MIRACLE_DOJO_DIR / "READY_TO_PUBLISH",
    "luck-dojo": LUCK_DOJO_DIR / "READY_TO_PUBLISH",
}
SUMMARY_PATH = MIRACLE_DOJO_DIR / "REVIEW_SUMMARY.md"


def fetch_reviews():
    url = f"{SUPABASE_URL}/rest/v1/video_reviews?select=*&order=created_at.desc"
    req = urllib.request.Request(
        url,
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    if not UNWIND_ROOT.exists():
        print("ERROR: /Volumes/UNWIND  is not mounted. Mount the drive first.", file=sys.stderr)
        sys.exit(1)

    rows = fetch_reviews()
    if not rows:
        print("No reviews submitted yet in Supabase (0 rows).")
        return

    # Keep latest review per video_id (rows are ordered created_at desc)
    latest = {}
    for row in rows:
        vid = row.get("video_id")
        if vid and vid not in latest:
            latest[vid] = row

    for rd in READY_DIRS.values():
        rd.mkdir(parents=True, exist_ok=True)

    ready_list = []
    flagged_approved = []
    needs_work = []
    copied_count = 0
    already_count = 0
    missing_sources = []

    for vid in sorted(latest.keys()):
        r = latest[vid]
        status = r.get("status")
        msg_ok = bool(r.get("message_understandable"))
        vis_ok = bool(r.get("visuals_understandable"))

        if status == "approved" and msg_ok and vis_ok:
            ready_list.append(r)
            src = Path(r.get("source_path") or "")
            target_dir = READY_DIRS.get(r.get("brand"), READY_DIRS["miracle-dojo"])
            if src.exists():
                dst = target_dir / src.name
                if dst.exists() and dst.stat().st_size == src.stat().st_size:
                    already_count += 1
                else:
                    shutil.copy2(src, dst)
                    copied_count += 1
            else:
                missing_sources.append((vid, str(src)))
        elif status == "approved":
            flagged_approved.append(r)
        else:
            needs_work.append(r)

    lines = [
        "# Miracle Dojo — Video Review Summary",
        f"_Synced: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Total reviewed: {len(latest)}_",
        "",
        f"- **Ready to Publish (copied to `READY_TO_PUBLISH/`):** {len(ready_list)}",
        f"- **Approved with clarity flag (check before publishing):** {len(flagged_approved)}",
        f"- **Needs Work (revision queue):** {len(needs_work)}",
        "",
    ]

    if ready_list:
        lines.append("## Ready to Publish")
        for r in ready_list:
            note = f" — Note: {r['other_feedback']}" if r.get("other_feedback") else ""
            lines.append(
                f"- **{r['video_id']} — {r['video_title']}** "
                f"(by {r.get('reviewer_name', 'Reviewer')}){note}"
            )
        lines.append("")

    if flagged_approved:
        lines.append("## Approved — Check Clarity Flags")
        for r in flagged_approved:
            lines.append(f"### {r['video_id']} — {r['video_title']} (by {r.get('reviewer_name', 'Reviewer')})")
            lines.append(
                f"- Message clear: {'Yes' if r.get('message_understandable') else 'No'} | "
                f"Visuals clear: {'Yes' if r.get('visuals_understandable') else 'No'}"
            )
            for label, key in [
                ("Message notes", "message_notes"),
                ("Visuals notes", "visuals_notes"),
                ("Other feedback", "other_feedback"),
            ]:
                if r.get(key):
                    lines.append(f"- **{label}:** {r[key]}")
            lines.append("")

    if needs_work:
        lines.append("## Needs Work (Revision Queue)")
        for r in needs_work:
            lines.append(f"### {r['video_id']} — {r['video_title']} (by {r.get('reviewer_name', 'Reviewer')})")
            lines.append(
                f"- Message clear: {'Yes' if r.get('message_understandable') else 'No'} | "
                f"Visuals clear: {'Yes' if r.get('visuals_understandable') else 'No'}"
            )
            for label, key in [
                ("What to improve", "needs_work_notes"),
                ("Message notes", "message_notes"),
                ("Visuals notes", "visuals_notes"),
                ("Other feedback", "other_feedback"),
            ]:
                if r.get(key):
                    lines.append(f"- **{label}:** {r[key]}")
            lines.append("")

    SUMMARY_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(f"Synced {len(latest)} reviewed video(s) from Supabase:")
    print(f"  Ready to Publish : {len(ready_list)} ({copied_count} newly copied, {already_count} already in READY_TO_PUBLISH)")
    print(f"  Approved w/ flag : {len(flagged_approved)}")
    print(f"  Needs Work       : {len(needs_work)}")
    if missing_sources:
        print(f"  WARNING missing sources: {missing_sources}")
    print(f"  Summary written  : {SUMMARY_PATH}")


if __name__ == "__main__":
    main()
