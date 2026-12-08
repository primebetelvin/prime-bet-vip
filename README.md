# 👑 PRIME BET VIP — Telegram VIP Abunəlik İdarəetmə Sistemi

Tam işlək sistem: Telegram bot (aiogram 3) + PostgreSQL + APScheduler + FastAPI web admin panel. Ödəniş qəbzi → admin təsdiqi → 1 nəfərlik dəvət linki → kanala qoşulma anından 30 gün → 3/1 gün xəbərdarlıq → bitdikdə avtomatik çıxarılma.

## Arxitektura

```
İstifadəçi → Telegram Bot (handlers/user.py)
Qəbz → Baza (payments, status=pending) → Admin (bot + web panel)
Təsdiq → services/subscriptions.apply_approved_payment() [təkrar tətbiq qorunur: applied flagu + unik payment_id]
  ├─ Aktiv abunə varsa → bitmə tarixi +30 gün
  └─ Yoxdursa → pending abunə; kanala qoşulma anında (handlers/channel.py) +30 gün başlayır
Scheduler (hər 30 dəq, max_instances=1) → 3 gün / 1 gün xəbərdarlıq (notification_logs UNIQUE qoruması)
  → bitdikdə banChatMember + unbanChatMember → status=expired → bildiriş
Web Panel (FastAPI) → eyni baza və eyni təsdiq məntiqi; CSRF + hash parol + brute-force limiti
```

Qovluqlar: `bot/` bot qurulumu, `handlers/` istifadəçi/admin/kanal, `services/` biznes məntiq, `models/`+`database/` SQLAlchemy, `scheduler/` avtomatik tapşırıqlar, `admin_panel/` web panel, `migrations/` Alembic, `config/` ayarlar.

Texniki qeyd (dürüstlük): Web paneldə qəbz şəkli Telegram `file_id` ilə saxlanılır; şəkil birbaşa brauzerdə göstərilsə bot tokeni lazım olardı — token sızmaması üçün "Qəbzə bax" qəbzi adminin Telegram çatına göndərir. Bütün digər funksiyalar paneldən tam işləyir.

---

## 1. Layihəni ZIP kimi yükləmək
Sizə verilən `prime_bet_vip.zip` faylını endirin və açın. GitHub istifadə edəcəksinizsə növbəti addıma keçin.

## 2. GitHub-a yerləşdirmək
1. github.com → **New repository** → ad: `prime-bet-vip` → Create.
2. Açılmış qovluqda terminalda:
```bash
git init
git add .
git commit -m "PRIME BET VIP"
git branch -M main
git remote add origin https://github.com/ISTIFADECI_ADINIZ/prime-bet-vip.git
git push -u origin main
```
Diqqət: `.env` faylı `.gitignore`-dadır, GitHub-a getməyəcək — belə də olmalıdır.

## 3. Telegram bot yaratmaq
1. Telegramda **@BotFather** → `/newbot` → ad və username seçin.
2. Verilən tokeni saxlayın (bu `BOT_TOKEN` olacaq).
3. **@BotFather → /mybots → botunuz → Bot Settings → Group Privacy → Turn OFF** (kanal üzvlük hadisələri üçün vacibdir; əslində chat_member update-ləri üçün bot kanalda admin olmalıdır).

## 4. Kanal ID tapmaq və botu admin etmək
1. Özəl VIP kanalınızı yaradın.
2. Botu kanala **admin** əlavə edin: istifadəçi dəvət etmək, dəvət linki yaratmaq, istifadəçi çıxarmaq icazələri verin.
3. Kanaldan istənilən mesajı **@userinfobot** və ya **@getmyid_bot**-a yönləndirin (forward) — `-100...` ilə başlayan ID verəcək. Bu `CHANNEL_ID`-dir.
   Alternativ: kanala mesaj yazıb bot loglarında/update-də `chat.id`-yə baxmaq.

## 5. Admin Telegram ID tapmaq
@userinfobot-a yazın — sizin rəqəmli ID-nizi verəcək. Bir neçə admin olarsa vergüllə yazılır: `ADMIN_IDS=111,222`.

## 6. Web admin parolunun hash-i
Kompüterdə (Python quraşdırılıbsa) layihə qovluğunda:
```bash
python scripts/hash_password.py SizinGucluParolunuz
```
Çıxan `pbkdf2_sha256$...` sətrini `WEB_ADMIN_PASSWORD_HASH` kimi yazın. Lokal Python yoxdursa Railway deploy-dan sonra panel işləməyəcəksə, mənə deyin — hash-i mən hazırlayım (parolu heç kimə göndərməyin, özünüz dəyişə biləcəyiniz nümunə parol seçin).

## 7. Railway-də yerləşdirmək
1. railway.app → GitHub ilə giriş.
2. **New Project → Deploy from GitHub repo** → `prime-bet-vip` reposunu seçin (Dockerfile avtomatik tapılacaq).
3. Layihədə **+ New → Database → PostgreSQL** əlavə edin.
4. Bot servisinə klik → **Variables** → aşağıdakıların hamısını əlavə edin:

| Dəyişən | Nümunə / izah |
|---|---|
| `BOT_TOKEN` | BotFather tokeni |
| `ADMIN_IDS` | `111111111,222222222` |
| `CHANNEL_ID` | `-1001234567890` |
| `DATABASE_URL` | PostgreSQL servisində **Variables** bölməsindəki `DATABASE_URL`-i kopyalayın. `${{Postgres.DATABASE_URL}}` referansı da olar. Sistem `postgresql://` formasını avtomatik düzəldir. |
| `SUPPORT_USERNAME` | @ işarəsiz, məs: `primebet_support` |
| `PAYMENT_CARD` | Kart nömrəsi |
| `PAYMENT_CARDHOLDER` | Kart sahibi |
| `TIMEZONE` | `Asia/Baku` |
| `WEB_ADMIN_USERNAME` | Panel login, məs: `admin` |
| `WEB_ADMIN_PASSWORD_HASH` | 6-cı addımdakı hash |
| `APP_SECRET_KEY` | Ən az 32 simvolluq təsadüfi mətn |

5. Servisdə **Settings → Networking → Generate Domain** basın — panel ünvanınız hazırdır: `https://...up.railway.app/login`
6. Deploy loglarında `Bot started` və `Scheduler started` görməlisiniz. Restart zamanı məlumatlar PostgreSQL-də qalır (baza ayrıca servisdir).

## 8. Yoxlama siyahısı
- [ ] Bota `/start` yazın → menyu gəlir, sizdə əlavə **🛠 Admin panel** düyməsi var.
- [ ] "VIP Üzvlük" → qiymət görünür.
- [ ] "Ödəniş et" → kart görünür → test qəbz şəkli göndərin.
- [ ] Admin çatına qəbz + **Təsdiqlə/Rədd et** gəldi.
- [ ] Təsdiqləyin → istifadəçiyə 1 nəfərlik link getdi.
- [ ] Linklə kanala qoşulun → "Abunəliyim"də bitmə tarixi qoşulma + 30 gün.
- [ ] Eyni ödənişi ikinci dəfə təsdiqləməyə cəhd → sistem bloklayır.
- [ ] Web panelə domain ilə girin → statistika, istifadəçi, ödəniş görünür.
- [ ] Test üçün admin paneldən istifadəçinin müddətini qısa edib scheduler-i gözləmək olar (və ya bitmə tarixini bazadan keçmişə çəkmək) → çıxarılma yoxlanır.

## 9. Lokal işə salmaq (istəyə bağlı)
```bash
cp .env.example .env   # dəyərləri doldurun (lokal üçün SQLite da olar: DATABASE_URL=sqlite+aiosqlite:///./primebet.db)
pip install -r requirements.txt
alembic upgrade head
python main.py
pytest -v
```

## Təhlükəsizlik
Token/parol yalnız environment variables-da; admin yoxlaması hər əməliyyatda; SQL injection (ORM parametrləşdirmə) və XSS (Jinja autoescape) qoruması; təkrar ödəniş/qəbz/link istifadəsi bloklanır; bütün admin əməliyyatları `admin_logs`-da saxlanılır; tarixlər UTC saxlanılır, Bakı vaxtı ilə göstərilir.
