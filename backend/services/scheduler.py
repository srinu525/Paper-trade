import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from scripts.settle_positions import square_off_intraday_positions, settle_delivery_positions
from services.nse_market import store_all_snapshots, prune_history
from services.scanner import run_scanner_job

scheduler = AsyncIOScheduler()


async def nse_daily_snapshot():
    """Run once after market close: store today's tables and prune old history."""
    try:
        await asyncio.to_thread(store_all_snapshots, True)
        await asyncio.to_thread(prune_history, 10)
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("NSE daily snapshot failed: %s", e)

def start_scheduler():
    """
    Starts the scheduler and adds the daily jobs.
    """
    scheduler.add_job(square_off_intraday_positions, 'cron', hour=15, minute=15, misfire_grace_time=60)
    scheduler.add_job(settle_delivery_positions, 'cron', hour=15, minute=30, misfire_grace_time=60)
    scheduler.add_job(nse_daily_snapshot, 'cron', hour=15, minute=45, misfire_grace_time=3600, id='nse_daily_snapshot')
    scheduler.add_job(run_scanner_job, 'cron', hour=16, minute=0, misfire_grace_time=3600, id='scanner_daily')
    scheduler.start()
