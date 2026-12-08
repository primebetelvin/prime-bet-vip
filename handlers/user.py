import logging
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from sqlalchemy import select, desc
from config.settings import settings
from database.session import async_session
from keyboards.keyboards import main_menu, vip_kb, admin_payment_kb, cancel_kb
from services.users import get_or_create_user, get_price_days, get_setting
from services.helpers import fmt, subscription_status_label
from services.payments import create_payment
from models.models import Payment, Subscription

log = logging.getLogger(__name__)
router = Router()

class PayStates(StatesGroup):
    waiting_receipt = State()

WELCOME = "👑 <b>PRIME BET VIP</b>\n\nXoş gəlmisiniz!\n\nVIP kanalımıza qoşulmaq üçün aylıq abunəlik əldə edə bilərsiniz."

@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as s:
        u = await get_or_create_user(s, message.from_user.id, message.from_user.username, message.from_user.full_name)
    log.info("User registered/started %s", message.from_user.id)
    await message.answer(WELCOME, reply_markup=main_menu(message.from_user.id in settings.admin_ids))

@router.message(F.text == "👑 VIP Üzvlük")
@router.callback_query(F.data == "vip_info")
async def vip_info(event):
    async with async_session() as s:
        price, days = await get_price_days(s)
        card = await get_setting(s, "payment_card", settings.payment_card)
    text = (f"👑 <b>PRIME BET VIP</b>\n\nVIP kanalda premium proqnozlar və eksklüziv təhlillər paylaşılır.\n\n"
            f"💰 Qiymət: <b>{price:g} AZN / {days} gün</b>\n⏳ Abunə müddəti: {days} gün (kanala qoşulduğunuz andan hesablanır)\n\n"
            f"Ödəniş qaydası:\n1) 'Ödəniş et' düyməsini basın\n2) Kart məlumatlarına {price:g} AZN köçürün\n3) Qəbz şəklini bota göndərin\n4) Admin təsdiqindən sonra 1 nəfərlik dəvət linki alacaqsınız")
    if isinstance(event, Message):
        await event.answer(text, reply_markup=vip_kb())
    else:
        await event.message.answer(text, reply_markup=vip_kb())
        await event.answer()

@router.message(F.text == "💳 Ödəniş et")
@router.callback_query(F.data == "pay_start")
async def pay_start(event, state: FSMContext):
    async with async_session() as s:
        await get_or_create_user(s, event.from_user.id, event.from_user.username, event.from_user.full_name)
        price, days = await get_price_days(s)
        card = await get_setting(s, "payment_card", settings.payment_card)
        holder = await get_setting(s, "payment_cardholder", settings.payment_cardholder)
    text = (f"💳 <b>Ödəniş məlumatları</b>\n\nKart: <code>{card}</code>\nKart sahibi: {holder}\nMəbləğ: <b>{price:g} AZN</b>\n\n"
            "Ödənişi etdikdən sonra qəbzin şəklini (skrinşot) bu çatda göndərin. Qəbz admin tərəfindən yoxlanılacaq.")
    if isinstance(event, Message):
        await event.answer(text, reply_markup=cancel_kb())
    else:
        await event.message.answer(text, reply_markup=cancel_kb())
        await event.answer()
    await state.set_state(PayStates.waiting_receipt)

@router.message(F.text == "❌ Ləğv et")
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Əməliyyat ləğv edildi.", reply_markup=main_menu(message.from_user.id in settings.admin_ids))

@router.message(PayStates.waiting_receipt, F.photo)
async def receipt_photo(message: Message, state: FSMContext):
    photo = message.photo[-1]
    async with async_session() as s:
        user = await get_or_create_user(s, message.from_user.id, message.from_user.username, message.from_user.full_name)
        # duplicate receipt guard
        r = await s.execute(select(Payment).where(Payment.receipt_unique_id == photo.file_unique_id, Payment.status.in_(["pending", "approved"])))
        if r.scalar_one_or_none():
            await message.answer("⚠️ Bu qəbz artıq göndərilib və emal olunub. Təkrar göndərməyin.")
            return
        p = await create_payment(s, user, photo.file_id, photo.file_unique_id)
    await state.clear()
    await message.answer(f"✅ Qəbziniz qəbul edildi!\nƏməliyyat ID: <code>{p.transaction_id}</code>\nAdmin yoxlamasından sonra sizə məlumat veriləcək.", reply_markup=main_menu(message.from_user.id in settings.admin_ids))
    caption = (f"💳 <b>Yeni ödəniş!</b>\nƏməliyyat ID: <code>{p.transaction_id}</code>\nİstifadəçi: {message.from_user.full_name}\n"
               f"Telegram ID: <code>{message.from_user.id}</code>\nUsername: @{message.from_user.username or '-'}\nMəbləğ: {p.amount:g} AZN")
    for admin_id in settings.admin_ids:
        try:
            await message.bot.send_photo(admin_id, photo.file_id, caption=caption, reply_markup=admin_payment_kb(p.id))
        except Exception as e:
            log.warning("Admin notify failed %s: %s", admin_id, e)

@router.message(PayStates.waiting_receipt)
async def receipt_not_photo(message: Message):
    await message.answer("Zəhmət olmasa qəbzin şəklini göndərin və ya '❌ Ləğv et' basın.")

@router.message(F.text == "📅 Abunəliyim")
async def my_sub(message: Message):
    async with async_session() as s:
        user = await get_or_create_user(s, message.from_user.id, message.from_user.username, message.from_user.full_name)
        r = await s.execute(select(Subscription).where(Subscription.user_id == user.id).order_by(desc(Subscription.created_at)))
        sub = r.scalars().first()
    if not sub:
        await message.answer("Sizdə aktiv abunəlik yoxdur. '👑 VIP Üzvlük' bölməsindən qoşula bilərsiniz.")
        return
    await message.answer(f"📅 <b>Abunəliyiniz</b>\n\nStatus: {subscription_status_label(sub)}\nBaşlanğıc: {fmt(sub.starts_at)}\nBitmə: {fmt(sub.ends_at)}\nKanala qoşulma: {'Bəli' if sub.is_in_channel else 'Xeyr'}")

@router.message(F.text == "🧾 Ödəniş tarixçəm")
async def pay_history(message: Message):
    labels = {"pending": "⏳ Gözləmədə", "approved": "✅ Təsdiqlənib", "rejected": "❌ Rədd edilib", "cancelled": "🚫 Ləğv edilib"}
    async with async_session() as s:
        user = await get_or_create_user(s, message.from_user.id, message.from_user.username, message.from_user.full_name)
        r = await s.execute(select(Payment).where(Payment.user_id == user.id).order_by(desc(Payment.created_at)).limit(10))
        rows = r.scalars().all()
    if not rows:
        await message.answer("Ödəniş tarixçəniz boşdur.")
        return
    text = "🧾 <b>Son ödənişləriniz</b>\n\n" + "\n".join(f"<code>{p.transaction_id}</code> — {p.amount:g} AZN — {labels.get(p.status, p.status)} — {fmt(p.created_at)}" for p in rows)
    await message.answer(text)

@router.message(F.text == "🆘 Dəstək")
async def support(message: Message):
    await message.answer(f"🆘 Dəstək üçün yazın: @{settings.support_username}")

@router.message(F.text == "📜 Qaydalar")
async def rules(message: Message):
    async with async_session() as s:
        custom = await get_setting(s, "rules_text", "")
    default = ("📜 <b>Qaydalar</b>\n\n• Abunəlik 1 şəxs üçündür, dəvət linkini başqasına ötürmək olmaz.\n"
               "• Ödəniş yalnız qəbz təsdiqləndikdən sonra aktivləşir.\n• Müddət kanala qoşulduğunuz andan hesablanır.\n"
               "• Qayda pozuntusu zamanı abunəlik xəbərdarlıqsız ləğv edilə bilər.\n• Geri qaytarma admin qərarı ilə həyata keçirilir.")
    await message.answer(custom or default)
