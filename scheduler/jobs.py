import logging
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from database.session import async_session
from models.models import Subscription, User, NotificationLog
from services.channel import kick_user
from config.settings import settings
from services.helpers import fmt

log = logging.getLogger(__name__)

async def _notify_once(bot, session, sub, user, kind, text):
    # UNIQUE(subscription_id, kind) + flag columns prevent duplicates across restarts/instances
    exists = await session.execute(select(NotificationLog).where(NotificationLog.subscription_id == sub.id, NotificationLog.kind == kind))
    if exists.scalar_one_or_none():
        return False
    try:
        await bot.send_message(user.telegram_id, text)
        session.add(NotificationLog(user_id=user.id, subscription_id=sub.id, kind=kind, success=True))
        await session.commit()
        return True
    except Exception as e:
        log.warning("Notify failed %s %s: %s", user.telegram_id, kind, e)
        session.add(NotificationLog(user_id=user.id, subscription_id=sub.id, kind=kind, success=False, error=str(e)))
        await session.commit()
        return False

async def check_subscriptions(bot):
    now = datetime.now(timezone.utc)
    async with async_session() as s:
        r = await s.execute(select(Subscription).where(Subscription.status.in_(["active", "expiring"])))
        subs = r.scalars().all()
        for sub in subs:
            if not sub.ends_at:
                continue
            ends = sub.ends_at if sub.ends_at.tzinfo else sub.ends_at.replace(tzinfo=timezone.utc)
            user = (await s.execute(select(User).where(User.id == sub.user_id))).scalar_one()
            remaining = ends - now
            if remaining <= timedelta(0):
                # expired: kick, mark, notify
                ok, err = True, ""
                if sub.is_in_channel:
                    ok, err = await kick_user(bot, settings.channel_id, user.telegram_id)
                sub.status = "expired"
                sub.is_in_channel = False
                await s.commit()
                if not sub.expired_notified:
                    await _notify_once(bot, s, sub, user, "expired", "PRIME BET VIP abunəliyinizin müddəti başa çatdı. Kanala girişiniz dayandırılıb. Yenidən qoşulmaq üçün abunəliyinizi yeniləyə bilərsiniz.")
                    sub.expired_notified = True
                    await s.commit()
                log.info("Expired sub %s user %s kick ok=%s %s", sub.id, user.telegram_id, ok, err)
            elif remaining <= timedelta(days=1) and not sub.warned_1d:
                if await _notify_once(bot, s, sub, user, "warn1", "Diqqət! PRIME BET VIP abunəliyiniz sabah başa çatır. Davam etmək üçün üzvlüyünüzü yeniləyə bilərsiniz."):
                    sub.warned_1d = True; sub.status = "expiring"; await s.commit()
            elif remaining <= timedelta(days=3) and not sub.warned_3d:
                if await _notify_once(bot, s, sub, user, "warn3", "Salam! PRIME BET VIP abunəliyinizin bitməsinə 3 gün qalıb. Üzvlüyünüzü yeniləməyi unutmayın."):
                    sub.warned_3d = True; sub.status = "expiring"; await s.commit()

def setup_scheduler(bot):
    sch = AsyncIOScheduler(timezone=settings.timezone)
    # single instance: job id fixed; DB unique constraint guards duplicates even if scaled
    sch.add_job(check_subscriptions, "interval", minutes=30, args=[bot], id="check_subscriptions", replace_existing=True, max_instances=1, coalesce=True)
    sch.start()
    log.info("Scheduler started")
    return sch
