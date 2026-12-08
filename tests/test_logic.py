import os, sys, asyncio
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from datetime import datetime, timezone, timedelta
from database.base import Base
from database.session import engine, async_session
from models.models import User, Payment, Subscription
from services.subscriptions import apply_approved_payment, activate_on_join, manual_extend
from services.helpers import subscription_status_label

@pytest.fixture(scope="module", autouse=True)
def setup_db():
    async def init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    asyncio.get_event_loop_policy().new_event_loop().run_until_complete(init())

def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)

async def make_user(tg):
    async with async_session() as s:
        u = User(telegram_id=tg, username="test", full_name="Test User")
        s.add(u); await s.commit(); await s.refresh(u); return u.id

def test_registration_and_pending():
    uid = run(make_user(1001))
    assert uid > 0

def test_payment_approve_creates_pending_and_idempotent():
    async def flow():
        async with async_session() as s:
            u = User(telegram_id=1002, username="a", full_name="A"); s.add(u); await s.commit(); await s.refresh(u)
            p = Payment(transaction_id="TEST1", user_id=u.id, amount=50, status="approved"); s.add(p); await s.commit(); await s.refresh(p)
            sub1 = await apply_approved_payment(s, p)
            ends_before = sub1.ends_at
            sub2 = await apply_approved_payment(s, p)  # second time must not create/extend again
            assert sub1.id == sub2.id and sub2.status == "pending" and ends_before is None
            return u.id, sub1.id
    run(flow())

def test_join_starts_30_days():
    async def flow():
        async with async_session() as s:
            u = User(telegram_id=1003, username="b", full_name="B"); s.add(u); await s.commit(); await s.refresh(u)
            p = Payment(transaction_id="TEST2", user_id=u.id, amount=50, status="approved"); s.add(p); await s.commit(); await s.refresh(p)
            await apply_approved_payment(s, p)
            sub = await activate_on_join(s, u, days=30)
            delta = sub.ends_at - sub.starts_at
            assert timedelta(days=29, hours=23) < delta <= timedelta(days=30)
            assert subscription_status_label(sub) == "Aktiv"
    run(flow())

def test_renewal_extends_active():
    async def flow():
        async with async_session() as s:
            u = User(telegram_id=1004, username="c", full_name="C"); s.add(u); await s.commit(); await s.refresh(u)
            now = datetime.now(timezone.utc)
            sub = Subscription(user_id=u.id, status="active", amount=50, starts_at=now, ends_at=now + timedelta(days=10)); s.add(sub); await s.commit()
            old_end = sub.ends_at
            p = Payment(transaction_id="TEST3", user_id=u.id, amount=50, status="approved"); s.add(p); await s.commit(); await s.refresh(p)
            out = await apply_approved_payment(s, p)
            assert (out.ends_at - old_end).days == 30
    run(flow())

def test_expiring_label_and_manual_extend():
    async def flow():
        async with async_session() as s:
            u = User(telegram_id=1005, username="d", full_name="D"); s.add(u); await s.commit(); await s.refresh(u)
            sub = await manual_extend(s, u.id, 2, admin_id=1)
            assert subscription_status_label(sub) == "Müddəti bitmək üzrədir"
            # warning flags exist for scheduler dedup checks
            assert sub.warned_3d is False and sub.warned_1d is False
    run(flow())

def test_expired_label():
    now = datetime.now(timezone.utc)
    sub = Subscription(status="active", starts_at=now - timedelta(days=31), ends_at=now - timedelta(days=1))
    assert subscription_status_label(sub) == "Bitib"

def test_password_hash():
    from admin_panel.security import verify_password, make_hash
    h = make_hash("Salam123!")
    assert verify_password("Salam123!", h)
    assert not verify_password("wrong", h)
