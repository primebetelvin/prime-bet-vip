import hashlib, hmac, base64, secrets, time

def verify_password(password, stored):
    try:
        algo, iters, salt, h = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iters))
        return hmac.compare_digest(base64.b64encode(dk).decode(), h)
    except Exception:
        return False

def make_hash(password):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000)
    return f"pbkdf2_sha256$260000${salt}${base64.b64encode(dk).decode()}"

# simple in-memory brute force guard
_attempts = {}
def login_allowed(ip):
    now = time.time()
    lst = [t for t in _attempts.get(ip, []) if now - t < 600]
    _attempts[ip] = lst
    return len(lst) < 10

def login_failed(ip):
    _attempts.setdefault(ip, []).append(time.time())

def csrf_token(session):
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]

def check_csrf(session, token):
    return token and hmac.compare_digest(session.get("csrf", ""), token)
