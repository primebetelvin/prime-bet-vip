import sys, hashlib, secrets, base64
pw = sys.argv[1] if len(sys.argv) > 1 else input("Parol: ")
salt = secrets.token_hex(16)
dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 260000)
print(f"pbkdf2_sha256$260000${salt}${base64.b64encode(dk).decode()}")
print("Bu dəyəri Railway-də WEB_ADMIN_PASSWORD_HASH kimi yazın.")
