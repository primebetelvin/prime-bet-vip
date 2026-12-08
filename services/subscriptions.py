import logging
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, desc
from models.models import Subscription, Payment
from services.users import get_price_days

log = logging.getLogger(__name__)

async def latest_subscription(session, user_id):
    r = await session.execute(select(Subscription).where(Subscription.user_id == user_id).order_by(desc(Subscription.created_at)))
    return r.scalars().first()

async def active_subscription(session, user_id):
    now = datetime.now(timezone.utc)
    r = await session.execute(select(Subscription).where(Subscription.user_id == user_id, Subscription.status.in_(["active", "expiring"])).order_by(desc(Subscription.created_at)))
    for s in r.scalars():
        if s.ends_at and (s.ends_at if s.ends_at.tzinfo else s.ends_at.replace(tzinfo=timezone.utc)) > now:
            return s
    return None

async def apply_approved_payment(session, payment: Payment):
    """Idempotent: a payment can be applied only once (payment.applied flag + unique payment_id)."""
    if payment.applied:
        log.info("Payment %s already applied, skipping", payment.transaction_id)
        return await latest_subscription(session, payment.user_id)
    price, days = await get_price_days(session)
    now = datetime.now(timezone.utc)
    active = await active_subscription(session, payment.user_id)
    if active:
        # Renewal while active: extend from current end date, no new join needed
        ends = active.ends_at if active.ends_at.tzinfo else active.ends_at.replace(tzinfo=timezone.utc)
        active.ends_at = ends + timedelta(days=days)
        active.status = "active"
        active.warned_3d = False
        active.warned_1d = False
        active.expired_notified = False
        active.amount = payment.amount
        payment.applied = True
        await session.commit()
        return active
    # Otherwise create pending subscription - starts when user actually joins channel
    existing = await session.execute(select(Subscription).where(Subscription.payment_id == payment.id))
    if existing.scalar_one_or_none():
        payment.applied = True
        await session.commit()
        return await latest_subscription(session, payment.user_id)
    sub = Subscription(user_id=payment.user_id, payment_id=payment.id, status="pending", amount=payment.amount)
    session.add(sub)
    payment.applied = True
    await session.commit()
    await session.refresh(sub)
    return sub

async def activate_on_join(session, user, days=None):
    """Start 30 days from actual join moment."""
    if days is None:
        _, days = await get_price_days(session)
    now = datetime.now(timezone.utc)
    r = await session.execute(select(Subscription).where(Subscription.user_id == user.id, Subscription.status == "pending").order_by(desc(Subscription.created_at)))
    sub = r.scalars().first()
    if sub:
        sub.status = "active"
        sub.starts_at = now
        sub.ends_at = now + timedelta(days=days)
        sub.is_in_channel = True
        sub.joined_at = now
        await session.commit()
        return sub
    # Joined without pending (e.g. manual admin add) - mark latest
    sub = await latest_subscription(session, user.id)
    if sub:
        sub.is_in_channel = True
        if not sub.joined_at:
            sub.joined_at = now
        await session.commit()
    return sub

async def manual_extend(session, user_id, days, admin_id):
    now = datetime.now(timezone.utc)
    active = await active_subscription(session, user_id)
    if active:
        ends = active.ends_at if active.ends_at.tzinfo else active.ends_at.replace(tzinfo=timezone.utc)
        active.ends_at = max(ends, now) + timedelta(days=days)
        active.status = "active"
        active.warned_3d = False; active.warned_1d = False; active.expired_notified = False
        await session.commit()
        return active
    sub = Subscription(user_id=user_id, status="active", amount=0, starts_at=now, ends_at=now + timedelta(days=days))
    session.add(sub)
    await session.commit()
    await session.refresh(sub)
    return sub
