import logging
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import select, desc, func
from config.settings import settings
from database.session import async_session
from models.models import User, Payment, Subscription
from admin_panel.security import verify_password, login_allowed, login_failed, csrf_token, check_csrf
from services.helpers import fmt
from services.subscriptions import apply_approved_payment, manual_extend, active_subscription
from services.payments import get_payment
from services.channel import create_invite_link, kick_user
from services.users import log_admin, set_setting, get_price_days, get_user_by_tg

log = logging.getLogger(__name__)
templates = Jinja2Templates(directory="admin_panel/templates")

def create_app(bot):
    app = FastAPI(title="PRIME BET VIP Admin")
    app.add_middleware(SessionMiddleware, secret_key=settings.app_secret_key, https_only=False, same_site="lax")

    def auth(request: Request):
        return request.session.get("admin") == settings.web_admin_username

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/", response_class=HTMLResponse)
    async def root(request: Request):
        return RedirectResponse("/admin" if auth(request) else "/login")

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request):
        return templates.TemplateResponse(request, "login.html", {"error": "", "csrf": csrf_token(request.session)})

    @app.post("/login")
    async def login(request: Request, username: str = Form(...), password: str = Form(...), csrf: str = Form("")):
        ip = request.client.host if request.client else "?"
        if not check_csrf(request.session, csrf):
            return PlainTextResponse("CSRF xətası", status_code=403)
        if not login_allowed(ip):
            return templates.TemplateResponse(request, "login.html", {"error": "Çox cəhd. 10 dəqiqə gözləyin.", "csrf": csrf_token(request.session)}, status_code=429)
        if username == settings.web_admin_username and settings.web_admin_password_hash and verify_password(password, settings.web_admin_password_hash):
            request.session["admin"] = username
            return RedirectResponse("/admin", status_code=303)
        login_failed(ip)
        return templates.TemplateResponse(request, "login.html", {"error": "Login və ya parol səhvdir.", "csrf": csrf_token(request.session)}, status_code=401)

    @app.get("/logout")
    async def logout(request: Request):
        request.session.clear()
        return RedirectResponse("/login")

    @app.get("/admin", response_class=HTMLResponse)
    async def dashboard(request: Request):
        if not auth(request):
            return RedirectResponse("/login")
        now = datetime.now(timezone.utc)
        async with async_session() as s:
            total = (await s.execute(select(func.count(User.id)))).scalar() or 0
            active = (await s.execute(select(func.count(Subscription.id)).where(Subscription.status.in_(["active", "expiring"])))).scalar() or 0
            pending = (await s.execute(select(func.count(Payment.id)).where(Payment.status == "pending"))).scalar() or 0
            expired = (await s.execute(select(func.count(Subscription.id)).where(Subscription.status == "expired"))).scalar() or 0
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            month_pay = (await s.execute(select(func.count(Payment.id)).where(Payment.status == "approved", Payment.created_at >= month_start))).scalar() or 0
            revenue = (await s.execute(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "approved"))).scalar() or 0
            recent = (await s.execute(select(Payment).order_by(desc(Payment.created_at)).limit(10))).scalars().all()
            users_map = {u.id: u for u in (await s.execute(select(User))).scalars().all()}
            expiring = (await s.execute(select(Subscription).where(Subscription.status.in_(["active", "expiring"]), Subscription.ends_at >= now, Subscription.ends_at <= now + timedelta(days=7)).order_by(Subscription.ends_at))).scalars().all()
        ctx = {"csrf": csrf_token(request.session), "total": total, "active": active, "pending": pending,
               "expired": expired, "month_pay": month_pay, "revenue": revenue, "recent": recent, "users_map": users_map,
               "expiring": expiring, "fmt": fmt}
        return templates.TemplateResponse(request, "dashboard.html", ctx)

    @app.get("/admin/users", response_class=HTMLResponse)
    async def users_page(request: Request, q: str = "", status: str = ""):
        if not auth(request):
            return RedirectResponse("/login")
        async with async_session() as s:
            query = select(User).order_by(desc(User.first_registered_at))
            if q.isdigit():
                query = query.where(User.telegram_id == int(q))
            elif q:
                query = query.where(User.username.ilike(f"%{q}%") | User.full_name.ilike(f"%{q}%"))
            users = (await s.execute(query.limit(200))).scalars().all()
            subs = {}
            for u in users:
                r = await s.execute(select(Subscription).where(Subscription.user_id == u.id).order_by(desc(Subscription.created_at)))
                sub = r.scalars().first()
                if status and ((sub.status if sub else "none") != status):
                    continue
                subs[u.id] = sub
            if status:
                users = [u for u in users if u.id in subs]
        return templates.TemplateResponse(request, "users.html", {"csrf": csrf_token(request.session), "users": users, "subs": subs, "q": q, "status": status, "fmt": fmt})

    @app.get("/admin/payments", response_class=HTMLResponse)
    async def payments_page(request: Request, status: str = ""):
        if not auth(request):
            return RedirectResponse("/login")
        async with async_session() as s:
            query = select(Payment).order_by(desc(Payment.created_at))
            if status:
                query = query.where(Payment.status == status)
            payments = (await s.execute(query.limit(200))).scalars().all()
            users_map = {u.id: u for u in (await s.execute(select(User))).scalars().all()}
        return templates.TemplateResponse(request, "payments.html", {"csrf": csrf_token(request.session), "payments": payments, "users_map": users_map, "fmt": fmt, "status": status})

    @app.post("/admin/payments/{pid}/approve")
    async def web_approve(request: Request, pid: int, csrf: str = Form("")):
        if not auth(request):
            return RedirectResponse("/login")
        if not check_csrf(request.session, csrf):
            return PlainTextResponse("CSRF xətası", status_code=403)
        async with async_session() as s:
            p = await get_payment(s, pid)
            if not p or p.status != "pending":
                return RedirectResponse("/admin/payments", status_code=303)
            p.status = "approved"; p.reviewed_at = datetime.now(timezone.utc); await s.commit()
            sub = await apply_approved_payment(s, p)
            user = (await s.execute(select(User).where(User.id == p.user_id))).scalar_one()
            await log_admin(s, 0, "web_approve", user.telegram_id, p.transaction_id)
            if sub.status == "pending":
                try:
                    link, expire = await create_invite_link(bot, s, user, sub.id)
                    await bot.send_message(user.telegram_id, f"✅ Ödənişiniz təsdiqləndi!\n\n👑 VIP kanala qoşulun (1 nəfərlik, {fmt(expire)}-dək):\n{link}")
                except Exception as e:
                    log.warning("web invite failed: %s", e)
            else:
                try: await bot.send_message(user.telegram_id, f"✅ Ödənişiniz təsdiqləndi! Bitmə: {fmt(sub.ends_at)}")
                except Exception: pass
        return RedirectResponse("/admin/payments", status_code=303)

    @app.post("/admin/payments/{pid}/reject")
    async def web_reject(request: Request, pid: int, reason: str = Form("Qəbz təsdiqlənmədi"), csrf: str = Form("")):
        if not auth(request):
            return RedirectResponse("/login")
        if not check_csrf(request.session, csrf):
            return PlainTextResponse("CSRF xətası", status_code=403)
        async with async_session() as s:
            p = await get_payment(s, pid)
            if p and p.status == "pending":
                p.status = "rejected"; p.admin_comment = reason; p.reviewed_at = datetime.now(timezone.utc)
                user = (await s.execute(select(User).where(User.id == p.user_id))).scalar_one()
                await s.commit()
                await log_admin(s, 0, "web_reject", user.telegram_id, reason)
                try: await bot.send_message(user.telegram_id, f"❌ Ödənişiniz rədd edildi.\nSəbəb: {reason}")
                except Exception: pass
        return RedirectResponse("/admin/payments", status_code=303)

    @app.post("/admin/users/{telegram_id}/extend")
    async def web_extend(request: Request, telegram_id: int, days: int = Form(30), csrf: str = Form("")):
        if not auth(request):
            return RedirectResponse("/login")
        if not check_csrf(request.session, csrf):
            return PlainTextResponse("CSRF xətası", status_code=403)
        async with async_session() as s:
            u = await get_user_by_tg(s, telegram_id)
            if u:
                await manual_extend(s, u.id, days, 0)
                await log_admin(s, 0, "web_extend", telegram_id, f"{days} gün")
        return RedirectResponse("/admin/users", status_code=303)

    @app.post("/admin/users/add")
    async def web_add_user(request: Request, telegram_id: int = Form(...), full_name: str = Form(""), days: int = Form(30), csrf: str = Form("")):
        if not auth(request):
            return RedirectResponse("/login")
        if not check_csrf(request.session, csrf):
            return PlainTextResponse("CSRF xətası", status_code=403)
        async with async_session() as s:
            from services.users import get_or_create_user
            u = await get_or_create_user(s, telegram_id, None, full_name)
            await manual_extend(s, u.id, days, 0)
            await log_admin(s, 0, "web_add_user", telegram_id, f"{days} gün")
        return RedirectResponse("/admin/users", status_code=303)

    @app.post("/admin/users/{telegram_id}/kick")
    async def web_kick(request: Request, telegram_id: int, csrf: str = Form("")):
        if not auth(request):
            return RedirectResponse("/login")
        if not check_csrf(request.session, csrf):
            return PlainTextResponse("CSRF xətası", status_code=403)
        ok, err = await kick_user(bot, settings.channel_id, telegram_id)
        async with async_session() as s:
            u = await get_user_by_tg(s, telegram_id)
            if u:
                r = await s.execute(select(Subscription).where(Subscription.user_id == u.id).order_by(desc(Subscription.created_at)))
                sub = r.scalars().first()
                if sub:
                    sub.is_in_channel = False; await s.commit()
            await log_admin(s, 0, "web_kick", telegram_id, err)
        return RedirectResponse("/admin/users", status_code=303)

    @app.get("/admin/receipt/{pid}")
    async def receipt(request: Request, pid: int):
        if not auth(request):
            return RedirectResponse("/login")
        async with async_session() as s:
            p = await get_payment(s, pid)
        if not p or not p.receipt_file_id:
            return PlainTextResponse("Qəbz yoxdur", status_code=404)
        # Telegram file_id cannot be shown as direct URL without token leak; show instruction + file_id, and bot forwards it
        try:
            await bot.send_photo(settings.admin_ids[0], p.receipt_file_id, caption=f"Qəbz: {p.transaction_id}")
        except Exception:
            pass
        return HTMLResponse(f"<p>Qəbz Telegram admin çatına göndərildi. Əməliyyat: {p.transaction_id}</p><p><a href='/admin/payments'>Geri</a></p>")

    @app.get("/admin/settings", response_class=HTMLResponse)
    async def settings_page(request: Request):
        if not auth(request):
            return RedirectResponse("/login")
        async with async_session() as s:
            price, days = await get_price_days(s)
        return templates.TemplateResponse(request, "settings.html", {"csrf": csrf_token(request.session), "price": price, "days": days, "card": settings.payment_card, "holder": settings.payment_cardholder})

    @app.post("/admin/settings")
    async def settings_save(request: Request, price_azn: float = Form(...), subscription_days: int = Form(...), payment_card: str = Form(""), payment_cardholder: str = Form(""), csrf: str = Form("")):
        if not auth(request):
            return RedirectResponse("/login")
        if not check_csrf(request.session, csrf):
            return PlainTextResponse("CSRF xətası", status_code=403)
        async with async_session() as s:
            await set_setting(s, "price_azn", str(price_azn))
            await set_setting(s, "subscription_days", str(subscription_days))
            await set_setting(s, "payment_card", payment_card)
            await set_setting(s, "payment_cardholder", payment_cardholder)
            await log_admin(s, 0, "web_settings", None, f"{price_azn} {subscription_days}")
        return RedirectResponse("/admin/settings", status_code=303)

    return app
