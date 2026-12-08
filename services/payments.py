from sqlalchemy import select
from models.models import Payment
from services.helpers import new_transaction_id
from services.users import get_price_days

async def create_payment(session, user, receipt_file_id, receipt_unique_id):
    price, _days = await get_price_days(session)
    p = Payment(transaction_id=new_transaction_id(), user_id=user.id, amount=price,
                receipt_file_id=receipt_file_id, receipt_unique_id=receipt_unique_id, status="pending")
    session.add(p)
    await session.commit()
    await session.refresh(p)
    return p

async def get_payment(session, payment_id):
    r = await session.execute(select(Payment).where(Payment.id == payment_id))
    return r.scalar_one_or_none()
