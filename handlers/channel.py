import logging
from aiogram import Router
from aiogram.types import ChatMemberUpdated
from aiogram.filters import ChatMemberUpdatedFilter, JOIN_TRANSITION, LEAVE_TRANSITION
from sqlalchemy import select
from config.settings import settings
from database.session import async_session
from services.users import get_or_create_user, get_user_by_tg
from services.subscriptions import activate_on_join, latest_subscription
from models.models import InviteLink

log = logging.getLogger(__name__)
router = Router()

@router.chat_member(ChatMemberUpdatedFilter(JOIN_TRANSITION))
async def on_join(event: ChatMemberUpdated):
    if event.chat.id != settings.channel_id:
        return
    user = event.new_chat_member.user
    async with async_session() as s:
        u = await get_or_create_user(s, user.id, user.username, user.full_name)
        sub = await activate_on_join(s, u)
        r = await s.execute(select(InviteLink).where(InviteLink.user_id == u.id, InviteLink.used == False).order_by(InviteLink.created_at.desc()))
        link = r.scalars().first()
        if link:
            link.used = True
            await s.commit()
    log.info("User %s joined VIP channel", user.id)
    if sub and sub.status == "active":
        try:
            await event.bot.send_message(user.id, "👑 PRIME BET VIP kanalına xoş gəldiniz! Abunəliyiniz aktivdir.")
        except Exception:
            pass

@router.chat_member(ChatMemberUpdatedFilter(LEAVE_TRANSITION))
async def on_leave(event: ChatMemberUpdated):
    if event.chat.id != settings.channel_id:
        return
    user = event.old_chat_member.user
    async with async_session() as s:
        u = await get_user_by_tg(s, user.id)
        if u:
            sub = await latest_subscription(s, u.id)
            if sub:
                sub.is_in_channel = False
                await s.commit()
    log.info("User %s left VIP channel", user.id)
