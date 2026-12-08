from sqlalchemy import select
from models.models import User

async def get_or_create_user(session, tg_id, username, full_name):
    r = await session.execute(select(User).where(User.telegram_id == tg_id))
    u = r.scalar_one_or_none()
    if not u:
        u = User(telegram_id=tg_id, username=username, full_name=full_name or "")
        session.add(u)
        await session.commit()
        await session.refresh(u)
    else:
        changed = False
        if username != u.username:
            u.username = username; changed = True
        if full_name and full_name != u.full_name:
            u.full_name = full_name; changed = True
        if changed:
            await session.commit()
    return u

async def get_user_by_tg(session, tg_id):
    r = await session.execute(select(User).where(User.telegram_id == tg_id))
    return r.scalar_one_or_none()

async def get_setting(session, key, default=""):
    from models.models import Setting
    r = await session.execute(select(Setting).where(Setting.key == key))
    s = r.scalar_one_or_none()
    return s.value if s else default

async def set_setting(session, key, value):
    from models.models import Setting
    r = await session.execute(select(Setting).where(Setting.key == key))
    s = r.scalar_one_or_none()
    if not s:
        session.add(Setting(key=key, value=str(value)))
    else:
        s.value = str(value)
    await session.commit()

async def get_price_days(session):
    from config.settings import settings
    p = await get_setting(session, "price_azn", "")
    d = await get_setting(session, "subscription_days", "")
    price = float(p) if p else settings.price_azn
    days = int(d) if d else settings.subscription_days
    return price, days

async def log_admin(session, admin_id, action, target=None, details=""):
    from models.models import AdminLog
    session.add(AdminLog(admin_id=admin_id, action=action, target_user_id=target, details=details))
    await session.commit()
