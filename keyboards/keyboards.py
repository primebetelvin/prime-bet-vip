from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def main_menu(is_admin=False):
    kb = [
        [KeyboardButton(text="👑 VIP Üzvlük"), KeyboardButton(text="💳 Ödəniş et")],
        [KeyboardButton(text="📅 Abunəliyim"), KeyboardButton(text="🧾 Ödəniş tarixçəm")],
        [KeyboardButton(text="🆘 Dəstək"), KeyboardButton(text="📜 Qaydalar")],
    ]
    if is_admin:
        kb.append([KeyboardButton(text="🛠 Admin panel")])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def vip_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💳 Ödəniş et", callback_data="pay_start")]])

def admin_payment_kb(payment_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Təsdiqlə", callback_data=f"admin_approve:{payment_id}"),
         InlineKeyboardButton(text="❌ Rədd et", callback_data=f"admin_reject:{payment_id}")]
    ])

def admin_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika", callback_data="adm:stats"), InlineKeyboardButton(text="👥 İstifadəçilər", callback_data="adm:users")],
        [InlineKeyboardButton(text="✅ Aktiv abunəliklər", callback_data="adm:active"), InlineKeyboardButton(text="⌛ Bitmişlər", callback_data="adm:expired")],
        [InlineKeyboardButton(text="⏳ Gözləyən ödənişlər", callback_data="adm:pending"), InlineKeyboardButton(text="🧾 Ödəniş tarixçəsi", callback_data="adm:payhistory")],
        [InlineKeyboardButton(text="🔎 İstifadəçi axtar", callback_data="adm:search"), InlineKeyboardButton(text="➕ Abunəlik əlavə et", callback_data="adm:addsub")],
        [InlineKeyboardButton(text="🔁 Abunəliyi uzat", callback_data="adm:extend"), InlineKeyboardButton(text="🚫 İstifadəçini çıxar", callback_data="adm:kick")],
        [InlineKeyboardButton(text="📣 Bildiriş göndər", callback_data="adm:broadcast"), InlineKeyboardButton(text="⚙️ Sistem ayarları", callback_data="adm:settings")],
    ])

def cancel_kb():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="❌ Ləğv et")]], resize_keyboard=True, one_time_keyboard=True)
