import os
u = os.getenv("DATABASE_URL", "")
if u.startswith("postgresql://"):
    u = u.replace("postgresql://", "postgresql+asyncpg://", 1)
elif u.startswith("postgres://"):
    u = u.replace("postgres://", "postgresql+asyncpg://", 1)
with open("/tmp/db.env", "w") as f:
    f.write(f"DATABASE_URL={u}\n")
print("DATABASE_URL prepared")
