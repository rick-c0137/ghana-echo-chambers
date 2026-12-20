"""
twitterapi_topup_2024.py
========================
OPTIONAL top-up collector for the 2024 Ghana election corpus using advanced search.

Run this ONLY if you decide to expand the 2024 dataset beyond the current 12,800
unique tweets to narrow the size asymmetry with the 2020 corpus (99,356 tweets).
Search charges apply before deduplication, including posts already in the corpus.

WHAT IT DOES
------------
  - Queries the same 11 election hashtags used in the original collection.
  - Pulls tweets in the Oct 1 - Dec 31, 2024 window.
  - MERGES with your existing JSON and DEDUPLICATES by tweet id, so re-running
    never double-counts and only NEW tweets are added.
  - Writes a timestamped merged JSON and prints how many unique tweets you now have.

SAFETY / COST CONTROL
---------------------
  - Limit additions via --max-new (default 15,000). This is not a spending cap.
  - Prints a running cost estimate.
  - Stops as soon as the cap is hit or all hashtags are exhausted.

SETUP
-----
  1) Set your API key as an environment variable (do NOT hard-code it):
       PowerShell:  $env:BLIPBIRD_API_KEY = "your_key_here"
  2) pip install requests
  3) From the folder holding the corpus:
     python twitterapi_topup_2024.py --max-new 15000
"""

import os
import sys
import json
import time
import glob
import argparse
from datetime import datetime

import requests


BASE_DIR = os.getcwd()

HASHTAGS = [
    "#GhanaDecides2024", "#GhanaElections2024", "#NPP2024", "#NDC2024",
    "#Bawumia2024", "#Mahama2024", "#IncompetentMahama", "#FailedMahama",
    "#BreakThe8", "#4MoreForNana", "#GhanaDecides",
]

START_DATE = "2024-10-01"
END_DATE = "2024-12-31"

def reader():
    """Select an endpoint, credential and rate together, never retry on another host."""
    key = os.environ.get("BLIPBIRD_API_KEY", "").strip()
    if key:
        return "https://api.blipbird.com/twitter/tweet/advanced_search", key, 0.30
    return ("https://api.twitterapi.io/twitter/tweet/advanced_search",
            os.environ.get("TWITTERAPI_IO_KEY", "").strip(), 0.15)


def load_existing_corpus():
    """Load the most recent existing 2024 JSON and return (tweets, seen_ids, path)."""
    candidates = sorted(glob.glob(os.path.join(BASE_DIR, "ghana_2024_tweets_*.json")))
    if not candidates:
        print("[info] No existing 2024 JSON found; starting a fresh corpus.")
        return [], set(), None
    latest = candidates[-1]
    with open(latest, "r", encoding="utf-8") as f:
        data = json.load(f)
    tweets = data if isinstance(data, list) else data.get("tweets", [])
    seen = set()
    for t in tweets:
        tid = str(t.get("id") or t.get("tweet_id") or t.get("id_str") or "")
        if tid:
            seen.add(tid)
    print(f"[load] Existing corpus: {latest}")
    print(f"[load] {len(tweets):,} tweets, {len(seen):,} unique ids.")
    return tweets, seen, latest


def fetch_page(query, cursor, url, api_key):
    """Fetch one page of results. Returns (json_or_None, error_or_None)."""
    headers = {"X-API-Key": api_key}
    params = {
        "query": query,
        "queryType": "Latest",
    }
    if cursor:
        params["cursor"] = cursor
    try:
        r = requests.get(url, headers=headers, params=params, timeout=30, allow_redirects=False)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}"
        data = r.json()
        if not isinstance(data, dict) or data.get("status") == "error":
            return None, "Search failed"
        posts = data.get("tweets", data.get("data"))
        if not isinstance(posts, list) or not all(isinstance(t, dict) for t in posts):
            return None, "Unexpected search results"
        cursor = data.get("next_cursor") or data.get("cursor") or ""
        if not isinstance(cursor, str) or (data.get("has_next_page") and not cursor):
            return None, "Invalid search cursor"
        return data, None
    except requests.RequestException as e:
        return None, str(e)


def parse_tweets(payload):
    """Extract (tweets_list, next_cursor, has_next) from an API payload."""
    tweets = payload.get("tweets", payload.get("data"))
    next_cursor = payload.get("next_cursor") or payload.get("cursor") or ""
    has_next = payload.get("has_next_page", bool(next_cursor))
    return tweets, next_cursor, has_next


def tweet_id_of(t):
    return str(t.get("id") or t.get("tweet_id") or t.get("id_str") or "")


def main():
    ap = argparse.ArgumentParser(description="Optional top-up collector for 2024 Ghana tweets.")
    ap.add_argument("--max-new", type=int, default=15000,
                    help="Limit on unique additions, not on billable results.")
    ap.add_argument("--per-hashtag-pages", type=int, default=50,
                    help="Max pages to pull per hashtag before moving on.")
    ap.add_argument("--sleep", type=float, default=0.5,
                    help="Seconds to sleep between API calls (politeness / rate limits).")
    args = ap.parse_args()

    if args.max_new <= 0 or args.per_hashtag_pages <= 0:
        ap.error("Both result and page limits must be positive")
    url, api_key, rate = reader()
    if not api_key:
        raise SystemExit("[error] Set BLIPBIRD_API_KEY to enable paid top-up searches.")

    tweets, seen_ids, _ = load_existing_corpus()
    start_count = len(seen_ids)
    new_added = returned = billable = 0

    print(f"[plan] Up to {args.max_new:,} new ids. Estimated rate: ${rate:.2f}/1,000 returned posts.")
    print(f"[plan] Window: {START_DATE} .. {END_DATE} across {len(HASHTAGS)} hashtags.\n")

    partial = stop = False
    for tag in HASHTAGS:
        if stop:
            break
        query = f"{tag} since:{START_DATE} until:{END_DATE}"
        cursor = ""
        cursors = set()
        print(f"[hash] {tag}")
        for page in range(args.per_hashtag_pages):
            payload, err = fetch_page(query, cursor, url, api_key)
            if err:
                if not new_added:
                    raise SystemExit(f"[error] {err}")
                print(f"       [warn] {err}. Saving partial results.")
                partial = stop = True
                break
            page_tweets, cursor, has_next = parse_tweets(payload)
            # Each successful Blipbird search costs at least one result.
            billable += max(1, len(page_tweets)) if url.startswith("https://api.blipbird.com/") else len(page_tweets)
            if not page_tweets:
                break

            returned += len(page_tweets)
            page_new = 0
            for t in page_tweets:
                tid = tweet_id_of(t)
                if not tid or tid in seen_ids:
                    continue
                seen_ids.add(tid)
                tweets.append(t)
                new_added += 1
                page_new += 1
                if new_added >= args.max_new:
                    stop = True
                    break

            print(f"       page {page+1}: +{page_new} new "
                  f"(total new: {new_added:,}, est. cost ${billable/1000*rate:.4f})")

            if stop or not has_next or not cursor:
                break
            if cursor in cursors:
                partial = True
                print("       [warn] Repeated cursor, stopping this hashtag")
                break
            cursors.add(cursor)
            time.sleep(args.sleep)

    # Save merged corpus
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    out_path = os.path.join(BASE_DIR, f"ghana_2024_tweets_{stamp}_merged.json")
    with open(out_path, "x", encoding="utf-8") as f:
        json.dump(tweets, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 64)
    print("TOP-UP PARTIAL" if partial else "TOP-UP COMPLETE")
    print("=" * 64)
    print(f"  Started with : {start_count:,} unique tweets")
    print(f"  Newly added  : {new_added:,}")
    print(f"  Now total    : {len(seen_ids):,} unique tweets")
    print(f"  Returned     : {returned:,} before deduplication")
    print(f"  Est. cost    : ${billable/1000*rate:.4f}")
    print(f"  Saved        : {out_path}")
    print("=" * 64)
    print("\nNext: re-run your 2024 network build on the merged file, then re-run")
    print("subsampling_robustness.py so the comparison reflects the larger corpus.")


if __name__ == "__main__":
    main()