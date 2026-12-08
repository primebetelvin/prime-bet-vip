import logging
from datetime import datetime, timezone
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from sqlalchemy import select, desc, func
from config.settings import settings
from database.session import async_session
from keyboards.keyboards import admin_menu_kb, main_menu
from models.models import User, Payment, Subscription
from services.payments import get_payment
from services.subscriptions import apply_approved_payment, manual_extend
from services.channel import create_invite_link, kick_user
from services.users import get_user_by_tg, log_admin, set_setting, get_price_days
from services.helpers import fmt

log = logging.getLogger(__name__)
router = Router()

def is_admin(uid): return uid in settings.admin_ids

class AdminStates(StatesGroup):
    reject_reason = State()
    search = State()
    addsub = State()
    extend = State()
    kick = State()
    broadcast = State()
    settings_value = State()

@router.message(F.text == "🛠 Admin panel")
async def admin_panel(message: Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer("🛠 <b>Admin panel</b>", reply_markup=admin_menu_kb())

async def _stats_text(s):
    total = (await s.execute(select(func.count(User.id)))).scalar()
    active = (await s.execute(select(func.count(Subscription.id)).where(Subscription.status.in_(["active", "expiring"])))).scalar()
    pending = (await s.execute(select(func.count(Payment.id)).where(Payment.status == "pending"))).scalar()
    expired = (await s.execute(select(func.count(Subscription.id)).where(Subscription.status == "expired"))).scalar()
    revenue = (await s.execute(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "approved"))).scalar()
    return f"📊 <b>Statistika</b>\n\nÜmumi istifadəçilər: {total}\nAktiv VIP: {active}\nGözləyən ödənişlər: {pending}\nBitmiş abunəliklər: {expired}\nÜmumi gəlir: {revenue:g} AZN"

@router.callback_query(F.data.startswith("adm:"))
async def adm_menu(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        await cb.answer("İcazə yoxdur", show_alert=True); return
    action = cb.data.split(":", 1)[1]
    async with async_session() as s:
        if action == "stats":
            await cb.message.answer(await _stats_text(s))
        elif action == "users":
            r = await s.execute(select(User).order_by(desc(User.first_registered_at)).limit(20))
            rows = r.scalars().all()
            await cb.message.answer("👥 <b>Son istifadəçilər</b>\n\n" + ("\n".join(f"<code>{u.telegram_id}</code> {u.full_name} @{u.username or '-'}" for u in rows) or "Boşdur"))
        elif action in ("active", "expired"):
            st = ["active", "expiring"] if action == "active" else ["expired"]
            r = await s.execute(select(Subscription).where(Subscription.status.in_(st)).order_by(desc(Subscription.created_at)).limit(20))
            rows = r.scalars().all()
            lines = []
            for sub in rows:
                u = (await s.execute(select(User).where(User.id == sub.user_id))).scalar_one()
                lines.append(f"<code>{u.telegram_id}</code> {u.full_name} — bitmə: {fmt(sub.ends_at)}")
            await cb.message.answer(("✅ Aktiv abunəliklər\n\n" if action == "active" else "⌛ Bitmişlər\n\n") + ("\n".join(lines) or "Boşdur"))
        elif action == "pending":
            r = await s.execute(select(Payment).where(Payment.status == "pending").order_by(Payment.created_at).limit(10))
            rows = r.scalars().all()
            if not rows:
                await cb.message.answer("Gözləyən ödəniş yoxdur.")
            for p in rows:
                u = (await s.execute(select(User).where(User.id == p.user_id))).scalar_one()
                from keyboards.keyboards import admin_payment_kb
                await cb.bot.send_photo(cb.from_user.id, p.receipt_file_id, caption=f"⏳ <code>{p.transaction_id}</code>\n<code>{u.telegram_id}</code> {u.full_name}\n{p.amount:g} AZN", reply_markup=admin_payment_kb(p.id))
        elif action == "payhistory":
            r = await s.execute(select(Payment).order_by(desc(Payment.created_at)).limit(20))
            rows = r.scalars().all()
            await cb.message.answer("🧾 <b>Ödəniş tarixçəsi</b>\n\n" + ("\n".join(f"<code>{p.transaction_id}</code> {p.amount:g} AZN {p.status} {fmt(p.created_at)}" for p in rows) or "Boşdur"))
        elif action == "search":
            await cb.message.answer("Telegram ID və ya username yazın:"); await state.set_state(AdminStates.search)
        elif action == "addsub":
            await cb.message.answer("Format: telegram_id gün (məs: 123456 30) — aktiv abunəlik yaradılır:"); await state.set_state(AdminStates.addsub)
        elif action == "extend":
            await cb.message.answer("Format: telegram_id gün (məs: 123456 30):"); await state.set_state(AdminStates.extend)
        elif action == "kick":
            await cb.message.answer("Çıxarılacaq istifadəçinin Telegram ID-sini yazın:"); await state.set_state(AdminStates.kick)
        elif action == "broadcast":
            await cb.message.answer("Bütün istifadəçilərə göndəriləcək mətni yazın:"); await state.set_state(AdminStates.broadcast)
        elif action == "settings":
            price, days = await get_price_days(s)
            await cb.message.answer(f"⚙️ <b>Ayarlar</b>\nQiymət: {price:g} AZN, Müddət: {days} gün\nKart: {settings.payment_card}\n\nDəyişmək üçün format: açar=dəyər\nAçarlar: price_azn, subscription_days, payment_card, payment_cardholder, rules_text\nMəsələn: price_azn=60")
            await state.set_state(AdminStates.settings_value)
    await cb.answer()

@router.message(AdminStates.search)
async def adm_search(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    q = message.text.strip()
    async with async_session() as s:
        if q.isdigit():
            u = await get_user_by_tg(s, int(q))
        else:
            r = await s.execute(select(User).where(User.username == q.lstrip("@")))
            u = r.scalar_one_or_none()
    await state.clear()
    await message.answer(f"Tapıldı: <code>{u.telegram_id}</code> {u.full_name} @{u.username or '-'}" if u else "Tapılmadı.")

@router.message(AdminStates.addsub)
@router.message(AdminStates.extend)
async def adm_add_extend(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    try:
        tg, days = message.text.split(); tg = int(tg); days = int(days)
    except Exception:
        await message.answer("Format səhvdir: telegram_id gün"); return
    async with async_session() as s:
        u = await get_user_by_tg(s, tg)
        if not u:
            await message.answer("İstifadəçi tapılmadı (əvvəlcə bota /start yazmalıdır)."); await state.clear(); return
        sub = await manual_extend(s, u.id, days, message.from_user.id)
        await log_admin(s, message.from_user.id, "add_or_extend", tg, f"{days} gün, ends={sub.ends_at}")
    await state.clear()
    await message.answer(f"✅ Abunəlik yeniləndi. Bitmə: {fmt(sub.ends_at)}")

@router.message(AdminStates.kick)
async def adm_kick(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    try: tg = int(message.text.strip())
    except Exception:
        await message.answer("Rəqəm yazın."); return
    ok, err = await kick_user(message.bot, settings.channel_id, tg)
    async with async_session() as s:
        await log_admin(s, message.from_user.id, "kick", tg, err)
    await state.clear()
    await message.answer("✅ İstifadəçi çıxarıldı." if ok else f"❌ Xəta: {err}")

@router.message(AdminStates.broadcast)
async def adm_broadcast(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    async with async_session() as s:
        r = await s.execute(select(User)); users = r.scalars().all()
    sent = 0
    for u in users:
        try:
            await message.bot.send_message(u.telegram_id, message.text); sent += 1
        except Exception: pass
    async with async_session() as s:
        await log_admin(s, message.from_user.id, "broadcast", None, f"sent={sent}")
    await state.clear()
    await message.answer(f"📣 {sent} istifadəçiyə göndərildi.")

@router.message(AdminStates.settings_value)
async def adm_settings(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    if "=" not in message.text:
        await message.answer("Format: açar=dəyər"); return
    k, v = message.text.split("=", 1)
    if k.strip() not in ("price_azn", "subscription_days", "payment_card", "payment_cardholder", "rules_text"):
        await message.answer("Naməlum açar."); return
    async with async_session() as s:
        await set_setting(s, k.strip(), v.strip())
        await log_admin(s, message.from_user.id, "settings", None, f"{k}={v}")
    await state.clear()
    await message.answer("✅ Yadda saxlanıldı.")

# --- Payment approve / reject ---
@router.callback_query(F.data.startswith("admin_approve:"))
async def approve(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        await cb.answer("İcazə yoxdur", show_alert=True); return
    pid = int(cb.data.split(":")[1])
    async with async_session() as s:
        p = await get_payment(s, pid)
        if not p:
            await cb.answer("Tapılmadı", show_alert=True); return
        if p.status == "approved":
            await cb.answer("Bu ödəniş artıq təsdiqlənib (təkrar əməliyyat bloklandı).", show_alert=True); return
        if p.status != "pending":
            await cb.answer(f"Status: {p.status}", show_alert=True); return
        p.status = "approved"; p.reviewed_by = cb.from_user.id; p.reviewed_at = datetime.now(timezone.utc)
        await s.commit()
        sub = await apply_approved_payment(s, p)
        user = (await s.execute(select(User).where(User.id == p.user_id))).scalar_one()
        await log_admin(s, cb.from_user.id, "approve_payment", user.telegram_id, p.transaction_id)
    # invite link
    async with async_session() as s:
        user = (await s.execute(select(User).where(User.id == p.user_id))).scalar_one()
        # if renewal extended active sub and user already in channel, no new link needed
        from services.subscriptions import active_subscription
        active = await active_subscription(s, user.id)
        need_link = not (active and active.is_in_channel and sub.id == active.id and active.payment_id != p.id)
        # Simpler rule: pending sub (new/expired) needs link; extended active in-channel does not
        if sub.status == "pending":
            try:
                link, expire = await create_invite_link(cb.bot, s, user, sub.id)
                await cb.bot.send_message(user.telegram_id, f"✅ Ödənişiniz təsdiqləndi!\n\n👑 VIP kanala qoşulun (1 nəfərlik, {fmt(expire)}-dək keçərlidir):\n{link}\n\nAbunəlik müddətiniz kanala qoşulduğunuz andan başlayacaq.")
            except Exception as e:
                log.exception("Invite create failed")
                await cb.bot.send_message(user.telegram_id, "✅ Ödənişiniz təsdiqləndi! Dəvət linki yaradılarkən xəta oldu, admin sizinlə əlaqə saxlayacaq.")
                await cb.answer(f"Link xətası: {e}", show_alert=True); return
        else:
            await cb.bot.send_message(user.telegram_id, f"✅ Ödənişiniz təsdiqləndi! Abunəliyiniz uzadıldı. Yeni bitmə tarixi: {fmt(sub.ends_at)}")
    try: await cb.message.edit_caption(caption=(cb.message.caption or "") + "\n\n✅ TƏSDİQLƏNDİ")
    except Exception: pass
    await cb.answer("Təsdiqləndi")

@router.callback_query(F.data.startswith("admin_reject:"))
async def reject(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        await cb.answer("İcazə yoxdur", show_alert=True); return
    await state.update_data(reject_payment_id=int(cb.data.split(":")[1]), admin_msg=cb.message.message_id, admin_chat=cb.message.chat.id)
    await state.set_state(AdminStates.reject_reason)
    await cb.message.answer("Rədd səbəbini yazın:")
    await cb.answer()

@router.message(AdminStates.reject_reason)
async def reject_reason(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    data = await state.get_data(); pid = data.get("reject_payment_id")
    async with async_session() as s:
        p = await get_payment(s, pid)
        if not p or p.status != "pending":
            await message.answer("Ödəniş tapılmadı və ya artıq emal olunub."); await state.clear(); return
        p.status = "rejected"; p.admin_comment = message.text; p.reviewed_by = message.from_user.id; p.reviewed_at = datetime.now(timezone.utc)
        user = (await s.execute(select(User).where(User.id == p.user_id))).scalar_one()
        await s.commit()
        await log_admin(s, message.from_user.id, "reject_payment", user.telegram_id, message.text)
    try:
        await message.bot.send_message(user.telegram_id, f"❌ Ödənişiniz rədd edildi.\nSəbəb: {message.text}\n\nZəhmət olmasa yoxlayıb yenidən cəhd edin və ya dəstəyə yazın: @{settings.support_username}")
    except Exception: pass
    await state.clear()
    await message.answer("Rədd edildi və istifadəçiyə bildirildi.")
