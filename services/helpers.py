from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from config.settings import settings
import secrets

BAKU = ZoneInfo(settings.timezone or "Asia/Baku")

def fmt(dt):
    if not dt:
        return "-"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BAKU).strftime("%d.%m.%Y %H:%M (Bakı)")

def new_transaction_id():
    return "PB" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + secrets.token_hex(3).upper()

def subscription_status_label(sub, now=None):
    if not sub:
        return "Yoxdur"
    if sub.status == "pending":
        return "Gözləmədə (kanala qoşulma gözlənilir)"
    if sub.status == "cancelled":
        return "Ləğv edilib"
    if sub.ends_at:
        now = now or datetime.now(timezone.utc)
        ends = sub.ends_at if sub.ends_at.tzinfo else sub.ends_at.replace(tzinfo=timezone.utc)
        if ends <= now:
            return "Bitib"
        if ends - now <= timedelta(days=3):
            return "Müddəti bitmək üzrədir"
    return "Aktiv"
