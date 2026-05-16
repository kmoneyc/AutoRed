"""
KingShot Auto Gift Code Redeemer - Railway-ready version

Runs as either:
- an always-on Railway worker that checks every CHECK_INTERVAL_MINUTES, or
- a one-shot Railway cron job when RUN_ONCE=true.

Player IDs should be provided through Railway env var PLAYER_IDS.
Example PLAYER_IDS:
123456789 Messi
987654321 Blaza
"""

import time
import json
import os
import requests
import schedule
import logging
from datetime import datetime
from redeemer import redeem_code_for_all_players

# ─── Config from environment ──────────────────────────────────────────────────
API_URL = os.getenv("API_URL", "https://kingshot.net/api/gift-codes")
PLAYER_IDS_FILE = os.getenv("PLAYER_IDS_FILE", "playerIDs.txt")
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL_MINUTES", "15"))
RUN_ONCE = os.getenv("RUN_ONCE", "false").strip().lower() in {"1", "true", "yes", "y"}
MANUAL_GIFT_CODE = os.getenv("GIFT_CODE", "").strip() or os.getenv("MANUAL_GIFT_CODE", "").strip()

# Railway volumes expose RAILWAY_VOLUME_MOUNT_PATH automatically when attached.
DATA_DIR = os.getenv("DATA_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or "."
os.makedirs(DATA_DIR, exist_ok=True)
LOG_DIR = os.path.join(DATA_DIR, "logs")
SCREENSHOT_DIR = os.path.join(DATA_DIR, "screenshots")
SEEN_CODES_FILE = os.path.join(DATA_DIR, "seen_codes.json")
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

# Make screenshot dir available to redeemer.py
os.environ.setdefault("SCREENSHOT_DIR", SCREENSHOT_DIR)

# ─── Logging ──────────────────────────────────────────────────────────────────
log_filename = os.path.join(LOG_DIR, f"run_{datetime.now().strftime('%Y%m%d')}.log")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_filename, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


def load_seen_codes() -> set:
    if not os.path.exists(SEEN_CODES_FILE):
        return set()
    try:
        with open(SEEN_CODES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data.get("redeemed", []))
    except Exception as e:
        log.warning(f"Could not read {SEEN_CODES_FILE}: {e}. Starting with empty seen list.")
        return set()


def save_seen_codes(codes: set):
    with open(SEEN_CODES_FILE, "w", encoding="utf-8") as f:
        json.dump({"redeemed": sorted(list(codes))}, f, indent=2)


def parse_player_lines(raw: str) -> list:
    players = []
    # Supports newlines or semicolon-separated Railway env values.
    raw = raw.replace(";", "\n")
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(maxsplit=1)
        pid = parts[0].strip()
        name = parts[1].strip() if len(parts) > 1 else pid
        players.append((pid, name))
    return players


def load_player_ids() -> list:
    """Load players from PLAYER_IDS env first, otherwise playerIDs.txt."""
    env_players = os.getenv("PLAYER_IDS", "").strip()
    if env_players:
        players = parse_player_lines(env_players)
        if players:
            return players

    players = []
    if not os.path.exists(PLAYER_IDS_FILE):
        log.error(
            f"No player IDs found. Set Railway variable PLAYER_IDS or create {PLAYER_IDS_FILE}."
        )
        return players

    with open(PLAYER_IDS_FILE, "r", encoding="utf-8") as f:
        return parse_player_lines(f.read())


def fetch_active_codes() -> list:
    try:
        response = requests.get(API_URL, timeout=15)
        response.raise_for_status()
        data = response.json()
        codes = data.get("data", {}).get("giftCodes", [])
        return [c["code"] for c in codes if c.get("code")]
    except requests.RequestException as e:
        log.error(f"Failed to fetch gift codes from API: {e}")
        return []
    except Exception as e:
        log.error(f"Unexpected API parsing error: {e}")
        return []


def get_codes_to_process() -> list:
    if MANUAL_GIFT_CODE:
        return [MANUAL_GIFT_CODE]
    return fetch_active_codes()


def check_and_redeem():
    log.info("─── Checking for gift codes ───")

    active_codes = get_codes_to_process()
    if not active_codes:
        log.info("No active/manual codes found.")
        return

    log.info(f"Found {len(active_codes)} code(s): {active_codes}")

    seen_codes = load_seen_codes()
    new_codes = [c for c in active_codes if c not in seen_codes]

    if not new_codes:
        log.info("No new codes found. Nothing to redeem.")
        return

    log.info(f"🎁 NEW code(s) detected: {new_codes}")

    player_ids = load_player_ids()
    if not player_ids:
        log.warning("No player IDs loaded — skipping redemption.")
        return

    log.info(f"Loaded {len(player_ids)} players.")

    for code in new_codes:
        log.info(f"\n{'=' * 50}")
        log.info(f"  Redeeming code: {code}")
        log.info(f"{'=' * 50}")

        summary = redeem_code_for_all_players(code, player_ids, log)

        # Mark seen only after an attempted run. To force retry, remove this code from seen_codes.json.
        seen_codes.add(code)
        save_seen_codes(seen_codes)
        log.info(f"✅ Finished processing code: {code}. Summary: {summary}")

    log.info("─── Check complete ───\n")


def main():
    log.info("╔══════════════════════════════════════╗")
    log.info("║  KingShot Auto Gift Code Redeemer    ║")
    log.info("╚══════════════════════════════════════╝")
    log.info(f"Mode        : {'RUN_ONCE' if RUN_ONCE else 'always-on worker'}")
    log.info(f"Polling     : every {CHECK_INTERVAL} minutes")
    log.info(f"Data dir    : {DATA_DIR}")
    log.info(f"Seen codes  : {SEEN_CODES_FILE}")
    log.info(f"Manual code : {'yes' if MANUAL_GIFT_CODE else 'no, using API'}")

    check_and_redeem()

    if RUN_ONCE:
        log.info("RUN_ONCE=true, exiting after one check.")
        return

    schedule.every(CHECK_INTERVAL).minutes.do(check_and_redeem)

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()
