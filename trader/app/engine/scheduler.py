"""APScheduler jobs, all in US/Eastern, weekdays only.

  08:00  pre-market scan -> pending picks + email
  09:35  place approved buys (limit orders, after the opening auction settles)
  09:36-16:00 every 5 min: poll buy fills, place protection, manage exits (OCO)
  15:50  time-stop: close positions held >= max_hold_days
  16:10  end-of-day equity snapshot
"""
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .. import db
from ..broker import get_broker
from ..config import ET, config
from ..strategy import risk
from . import executor, notify

log = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def job_morning_scan():
    try:
        picks = executor.morning_scan()
        notify.send_email(
            f"Trading picks for today ({len(picks)})" if picks else "No trading picks today",
            notify.picks_email(picks))
    except Exception as exc:
        db.log_event(f"Morning scan failed: {exc}", "error")
        log.exception("morning scan failed")


def job_open_buys():
    try:
        executor.place_approved_buys()
    except Exception as exc:
        db.log_event(f"Buy placement failed: {exc}", "error")


def job_intraday():
    try:
        executor.poll_buy_fills()
        executor.manage_exits()
    except Exception as exc:
        log.warning("intraday poll failed: %s", exc)


def job_time_stop():
    try:
        executor.time_stop()
    except Exception as exc:
        db.log_event(f"Time-stop job failed: {exc}", "error")


def job_snapshot():
    try:
        account = get_broker().get_account()
        risk.snapshot_equity(account.equity, account.cash)
    except Exception as exc:
        log.warning("equity snapshot failed: %s", exc)


def start() -> BackgroundScheduler | None:
    global _scheduler
    if not config.SCHEDULER_ENABLED or _scheduler is not None:
        return _scheduler
    sched = BackgroundScheduler(timezone=ET)
    weekdays = "mon-fri"
    sched.add_job(job_morning_scan, CronTrigger(day_of_week=weekdays, hour=8, minute=0, timezone=ET),
                  id="morning_scan", coalesce=True, misfire_grace_time=3600)
    sched.add_job(job_open_buys, CronTrigger(day_of_week=weekdays, hour=9, minute=35, timezone=ET),
                  id="open_buys", coalesce=True, misfire_grace_time=1800)
    sched.add_job(job_intraday, CronTrigger(day_of_week=weekdays, hour="9-15", minute="*/5", timezone=ET),
                  id="intraday", coalesce=True, misfire_grace_time=240)
    sched.add_job(job_time_stop, CronTrigger(day_of_week=weekdays, hour=15, minute=50, timezone=ET),
                  id="time_stop", coalesce=True, misfire_grace_time=600)
    sched.add_job(job_snapshot, CronTrigger(day_of_week=weekdays, hour=16, minute=10, timezone=ET),
                  id="snapshot", coalesce=True, misfire_grace_time=3600)
    sched.start()
    _scheduler = sched
    db.log_event("Scheduler started (ET timezone, weekdays).")
    return sched
