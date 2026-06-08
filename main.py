#!/usr/bin/env python3
import os
import sys
import time
import signal
import logging
from datetime import datetime

import config
from database import Database
from discover import LeadDiscoverer
from whatsapp_sender import WhatsAppSender


def setup_logging():
    os.makedirs(os.path.dirname(config.LOG_FILE), exist_ok=True)
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    root = logging.getLogger()
    root.setLevel(getattr(logging, config.LOG_LEVEL.upper(), logging.INFO))

    fh = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    root.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    root.addHandler(ch)

    return logging.getLogger("outreach")


logger = logging.getLogger("outreach")
_shutdown = False


def handle_signal(signum, frame):
    global _shutdown
    sig_name = signal.Signals(signum).name
    logger.info(f"Received {sig_name}. Shutting down gracefully...")
    _shutdown = True


def print_banner():
    print(r"""
  ██╗    ██╗ █████╗     ██████╗ ██╗   ██╗████████╗██████╗ ███████╗ █████╗  ██████╗██╗  ██╗
  ██║    ██║██╔══██╗    ██╔══██╗██║   ██║╚══██╔══╝██╔══██╗██╔════╝██╔══██╗██╔════╝██║  ██║
  ██║ █╗ ██║███████║    ██████╔╝██║   ██║   ██║   ██████╔╝█████╗  ███████║██║     ███████║
  ██║███╗██║██╔══██║    ██╔══██╗██║   ██║   ██║   ██╔══██╗██╔══╝  ██╔══██║██║     ██╔══██║
  ╚███╔███╔╝██║  ██║    ██║  ██║╚██████╔╝   ██║   ██║  ██║███████╗██║  ██║╚██████╗██║  ██║
   ╚══╝╚══╝ ╚═╝  ╚═╝    ╚═╝  ╚═╝ ╚═════╝    ╚═╝   ╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
  """)
    print("  WhatsApp Business Outreach — GPU/CPU/SSD/HDD Trading")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Log: {config.LOG_FILE}")
    print(f"  Database: {config.DATABASE_PATH}")
    print()


def check_config():
    issues = []
    if not config.GOOGLE_API_KEY:
        issues.append("GOOGLE_API_KEY")
    if not config.GOOGLE_CSE_ID:
        issues.append("GOOGLE_CSE_ID")
    if not config.WA_PHONE_NUMBER_ID:
        issues.append("WA_PHONE_NUMBER_ID")
    if not config.WA_ACCESS_TOKEN:
        issues.append("WA_ACCESS_TOKEN")
    if issues:
        logger.error(f"Missing configuration: {', '.join(issues)}")
        logger.error("Copy .env.example to .env and fill in your credentials.")
        sys.exit(1)


def main():
    global _shutdown

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    setup_logging()
    print_banner()
    check_config()

    db = Database(config.DATABASE_PATH)
    discoverer = LeadDiscoverer()
    sender = WhatsAppSender()

    logger.info("=" * 60)
    logger.info("System started. Press Ctrl+C to stop.")
    logger.info(f"Search interval: {config.SEARCH_INTERVAL_MINUTES} min")
    logger.info(f"Daily message cap: {config.MAX_MESSAGES_PER_DAY}")
    logger.info(f"Message interval: {config.MESSAGE_INTERVAL_SECONDS}s")
    logger.info(f"Queries per round: {len(config.SEARCH_QUERIES)}")
    logger.info("=" * 60)

    round_num = 0

    while not _shutdown:
        round_num += 1
        logger.info(f"\n{'=' * 40} Round {round_num} {'=' * 40}")

        # --- Discovery Phase ---
        try:
            logger.info("[Discovery] Searching for new leads...")
            leads = discoverer.discover(
                config.SEARCH_QUERIES,
                max_results_per_query=config.MAX_SEARCH_RESULTS_PER_QUERY,
            )
            if leads:
                new_ids = db.insert_leads_batch(leads)
                logger.info(f"[Discovery] {len(new_ids)} new leads added (from {len(leads)} found)")
            else:
                logger.info("[Discovery] No new leads found this round.")
        except Exception as e:
            logger.exception(f"[Discovery] Error: {e}")

        # --- Sending Phase ---
        try:
            logger.info("[Sender] Processing pending leads...")
            sent = sender.send_to_pending_leads(db, limit=10)
        except Exception as e:
            logger.exception(f"[Sender] Error: {e}")

        # --- Stats ---
        stats = db.get_stats()
        logger.info(
            f"[Stats] Total: {stats['total_leads']} | "
            f"Pending: {stats['pending']} | "
            f"Contacted: {stats['contacted']}"
        )

        if _shutdown:
            break

        # --- Sleep ---
        interval = config.SEARCH_INTERVAL_MINUTES * 60
        logger.info(f"[Sleep] Waiting {config.SEARCH_INTERVAL_MINUTES} minutes until next round...")
        # Sleep in short chunks to remain responsive to signals
        chunk = 5
        slept = 0
        while slept < interval and not _shutdown:
            time.sleep(min(chunk, interval - slept))
            slept += chunk

    logger.info("Shutdown complete.")
    db.close()


if __name__ == "__main__":
    main()
