import logging
from datetime import datetime, timezone, timedelta
from config.settings import settings
from models.models import InviteLink

log = logging.getLogger(__name__)

async def create_invite_link(bot, session, user, subscription_id=None):
    expire = datetime.now(timezone.utc) + timedelta(hours=settings.invite_link_expire_hours)
    link_obj = await bot.create_chat_invite_link(
        chat_id=settings.channel_id,
        name=f"PRIMEBET-{user.telegram_id}",
        expire_date=expire,
        member_limit=1,
        creates_join_request=False,
    )
    rec = InviteLink(user_id=user.id, subscription_id=subscription_id, link=link_obj.invite_link, expire_at=expire)
    session.add(rec)
    await session.commit()
    log.info("Invite link created for %s", user.telegram_id)
    return link_obj.invite_link, expire

async def kick_user(bot, channel_id, telegram_id):
    """Ban then unban so user can rejoin later with a new link."""
    last_err = None
    for attempt in range(3):
        try:
            await bot.ban_chat_member(chat_id=channel_id, user_id=telegram_id)
            await bot.unban_chat_member(chat_id=channel_id, user_id=telegram_id, only_if_banned=True)
            return True, ""
        except Exception as e:
            last_err = str(e)
            log.warning("kick attempt %s failed for %s: %s", attempt + 1, telegram_id, e)
    return False, last_err or "unknown"
