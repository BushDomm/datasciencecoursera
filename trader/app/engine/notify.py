"""Morning-pick email via SMTP (optional — skipped when SMTP is not configured)."""
import logging
import smtplib
from email.mime.text import MIMEText

from ..config import config

log = logging.getLogger(__name__)


def send_email(subject: str, body: str) -> bool:
    if not (config.SMTP_HOST and config.SMTP_USER and config.SMTP_PASSWORD and config.EMAIL_TO):
        return False
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = config.SMTP_USER
    msg["To"] = config.EMAIL_TO
    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=30) as server:
            server.starttls()
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception as exc:
        log.error("email send failed: %s", exc)
        return False


def picks_email(picks: list[dict]) -> str:
    if not picks:
        return "No stocks met the strategy criteria today. Nothing to approve."
    lines = ["Today's picks — review and approve in the dashboard:",
             f"{config.BASE_URL}/", ""]
    for p in picks:
        lines.append(
            f"  {p['symbol']}: {p['shares']} sh @ ~${p['entry_price']:.2f}"
            f"  target ${p['target_price']:.2f} (+{(p['target_price']/p['entry_price']-1)*100:.1f}%)"
            f"  stop ${p['stop_price']:.2f} ({(p['stop_price']/p['entry_price']-1)*100:.1f}%)"
            f"  score {p['score']:.2f}")
    lines += ["", "Buys are only placed after you tap Approve.",
              "Not financial advice — trade at your own risk."]
    return "\n".join(lines)
