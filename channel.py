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
    actor_is_admin = event.from_user and event.from_user.id in settings.admin_ids
    invite_str = event.invite_link.invite_link if getattr(event, "invite_link", None) else None
    from models.models import User as UserModel
    from services.channel import kick_user, create_invite_link

    async with async_session() as s:
        u = await get_or_create_user(s, user.id, user.username, user.full_name)
        link_rec = None
        owner = None
        if invite_str:
            r = await s.execute(select(InviteLink).where(InviteLink.link == invite_str))
            link_rec = r.scalars().first()
            if link_rec:
                owner = (await s.execute(select(UserModel).where(UserModel.id == link_rec.user_id))).scalar_one_or_none()

        # CASE 1: someone else used the payer's personal link -> kick intruder, issue owner a fresh link
        if link_rec and owner and owner.telegram_id != user.id:
            log.warning("Invite link of %s used by stranger %s", owner.telegram_id, user.id)
            ok, err = await kick_user(event.bot, settings.channel_id, user.id)
            try:
                await event.bot.send_message(user.id, "🚫 Bu dəvət linki başqa istifadəçi üçün yaradılıb. Kanala girişiniz bağlandı.")
            except Exception:
                pass
            # fresh link for the real payer (their pending subscription is untouched)
            try:
                sub_pending = await latest_subscription(s, owner.id)
                new_link, expire = await create_invite_link(event.bot, s, owner, sub_pending.id if sub_pending else None)
                from services.helpers import fmt as fmt_dt
                await event.bot.send_message(owner.telegram_id, f"⚠️ Dəvət linkiniz başqa şəxs tərəfindən istifadə olunmağa cəhd edildi və həmin şəxs kanaldan çıxarıldı.\n\nSizin üçün yeni şəxsi link yaradıldı (1 nəfərlik, {fmt_dt(expire)}-dək keçərlidir):\n{new_link}\n\nBu linki heç kimlə paylaşmayın.")
            except Exception as e:
                log.warning("Replacement link failed: %s", e)
            for aid in settings.admin_ids:
                try:
                    await event.bot.send_message(aid, f"⚠️ Təhlükəsizlik: <code>{owner.telegram_id}</code> istifadəçisinin linkini <code>{user.id}</code> istifadə etməyə cəhd etdi, çıxarıldı və sahibinə yeni link göndərildi.")
                except Exception:
                    pass
            return

        # CASE 2: joined via an unknown/other link (not issued by this bot) without a subscription -> kick
        if invite_str and not link_rec and not actor_is_admin:
            sub0 = await latest_subscription(s, u.id)
            if not sub0 or sub0.status not in ("pending", "active", "expiring"):
                await kick_user(event.bot, settings.channel_id, user.id)
                log.warning("Unknown-link join kicked: %s", user.id)
                return

        # CASE 3: added manually by admin -> allow, just mark in-channel if sub exists
        sub = await activate_on_join(s, u)
        if link_rec and owner and owner.telegram_id == user.id:
            link_rec.used = True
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
