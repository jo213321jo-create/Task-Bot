import os
import sqlite3
import telebot
from telebot import types

BOT_NAME = "Task Bot"
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "9267971607"))
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/Jdrjjejeee").strip()

CHANNEL_INVITES = {
    "@creyptoearn22": "https://t.me/creyptoearn22",
    "-1006036356843": "https://t.me/+siK8_9CWdHM1YjE0",
    "-1005638005542": "https://t.me/+3YBN5suhIkRlMTNk",
}
DEFAULT_CHANNELS = list(CHANNEL_INVITES.keys())
DEFAULT_METHODS = ["Binance", "FaucetPay", "C Wallet", "Tonkeeper"]
MIN_WITHDRAW = float(os.getenv("MIN_WITHDRAW", "20.0"))

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing in environment variables.")

bot = telebot.TeleBot(TOKEN)
DB_PATH = os.getenv("DB_PATH", "/data/task_bot.db")

db_dir = os.path.dirname(DB_PATH)
if db_dir:
    os.makedirs(db_dir, exist_ok=True)

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    ref_by INTEGER,
    balance REAL DEFAULT 0,
    locked_balance REAL DEFAULT 0,
    refs_count INTEGER DEFAULT 0,
    verified INTEGER DEFAULT 0,
    is_banned INTEGER DEFAULT 0
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    url TEXT,
    reward REAL
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS completions (
    user_id INTEGER,
    task_id INTEGER,
    PRIMARY KEY (user_id, task_id)
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS withdrawals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount REAL,
    method TEXT,
    destination TEXT,
    status TEXT DEFAULT 'pending',
    admin_note TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS channels (
    channel TEXT PRIMARY KEY
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS payment_methods (
    name TEXT PRIMARY KEY
)
""")
conn.commit()

cols = [r[1] for r in cur.execute("PRAGMA table_info(users)").fetchall()]
if "is_banned" not in cols:
    cur.execute("ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0")
    conn.commit()

if cur.execute("SELECT COUNT(*) FROM channels").fetchone()[0] == 0:
    for ch in DEFAULT_CHANNELS:
        cur.execute("INSERT OR IGNORE INTO channels (channel) VALUES (?)", (ch,))
else:
    for old_ch in ["@YourChannel1"]:
        cur.execute("DELETE FROM channels WHERE channel=?", (old_ch,))
    for ch in DEFAULT_CHANNELS:
        cur.execute("INSERT OR IGNORE INTO channels (channel) VALUES (?)", (ch,))

if cur.execute("SELECT COUNT(*) FROM payment_methods").fetchone()[0] == 0:
    for m in DEFAULT_METHODS:
        cur.execute("INSERT OR IGNORE INTO payment_methods (name) VALUES (?)", (m,))
conn.commit()

withdraw_states = {}
admin_states = {}
support_states = {}


def is_admin(uid):
    return ADMIN_ID != 0 and uid == ADMIN_ID


def is_banned(uid):
    row = cur.execute("SELECT is_banned FROM users WHERE user_id=?", (uid,)).fetchone()
    return bool(row and row[0] == 1)


def get_required_channels():
    return [r[0] for r in cur.execute("SELECT channel FROM channels ORDER BY channel").fetchall()]


def get_payment_methods():
    return [r[0] for r in cur.execute("SELECT name FROM payment_methods ORDER BY name").fetchall()]


def is_subscribed(user_id):
    channels = get_required_channels()
    for ch in channels:
        try:
            member = bot.get_chat_member(ch, user_id)
            if member.status in ("left", "kicked"):
                return False
        except Exception:
            return False
    return True


def main_menu(user_id=None):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("📋 المهام", "💰 رصيدي")
    kb.row("💸 سحب", "☎️ الدعم")
    if is_admin(user_id or 0):
        kb.row("🛠️ لوحة الأدمن", "🛡️ لوحة السحوبات")
    return kb


def admin_menu():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("🚫 حظر مستخدم", "✅ إلغاء حظر مستخدم")
    kb.row("➕ اشتراك إجباري", "➖ إلغاء اشتراك إجباري")
    kb.row("💳 إضافة طريقة دفع", "🗑️ إلغاء طريقة دفع")
    kb.row("✉️ رسالة للمستخدمين", "➕ إضافة مهمة")
    kb.row("🗑️ حذف مهمة", "📈 زيادة سعر المهمات")
    kb.row("📉 تقليل سعر المهمات", "🛡️ لوحة السحوبات")
    kb.row("⬅️ القائمة الرئيسية")
    return kb


def guard_user(uid):
    if is_banned(uid):
        bot.send_message(uid, f"🚫 حسابك محظور في {BOT_NAME}.")
        return False
    return True


@bot.message_handler(commands=["start"])
def start(msg):
    uid = msg.from_user.id
    admin_states.pop(uid, None)
    withdraw_states.pop(uid, None)
    support_states.pop(uid, None)

    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
    conn.commit()

    if not guard_user(uid):
        return

    channels = get_required_channels()
    if channels and not is_subscribed(uid):
        kb = types.InlineKeyboardMarkup()
        for idx, ch in enumerate(channels, start=1):
            invite_url = CHANNEL_INVITES.get(ch)
            label = f"انضمام للقناة {idx}" if str(ch).startswith("-100") else f"انضمام: {ch}"
            if invite_url:
                kb.add(types.InlineKeyboardButton(label, url=invite_url))
        kb.add(types.InlineKeyboardButton("✅ تحققت من الاشتراك", callback_data="check_sub"))
        bot.send_message(
            uid,
            f"🤖 {BOT_NAME}\nاشترك أولًا في القنوات المطلوبة ثم اضغط تحقق:",
            reply_markup=kb,
        )
        return

    bot.send_message(uid, f"أهلًا بك في {BOT_NAME}.", reply_markup=main_menu(uid))


@bot.message_handler(func=lambda m: m.text == "⬅️ القائمة الرئيسية")
def back_to_main(msg):
    uid = msg.from_user.id
    admin_states.pop(uid, None)
    support_states.pop(uid, None)
    bot.send_message(uid, f"القائمة الرئيسية — {BOT_NAME}:", reply_markup=main_menu(uid))


@bot.callback_query_handler(func=lambda c: c.data == "check_sub")
def check_sub(call):
    uid = call.from_user.id
    if not guard_user(uid):
        return
    if not is_subscribed(uid):
        bot.answer_callback_query(call.id, "لم تكمل الاشتراك بعد.", show_alert=True)
        return

    cur.execute("UPDATE users SET verified=1 WHERE user_id=?", (uid,))
    conn.commit()

    bot.edit_message_text(f"✅ تم التحقق بنجاح في {BOT_NAME}.", uid, call.message.message_id)
    bot.send_message(uid, f"القائمة الرئيسية — {BOT_NAME}:", reply_markup=main_menu(uid))


@bot.message_handler(func=lambda m: m.text == "💰 رصيدي")
def balance(msg):
    uid = msg.from_user.id
    if not guard_user(uid):
        return
    cur.execute("SELECT balance, locked_balance FROM users WHERE user_id=?", (uid,))
    bal, locked = cur.fetchone() or (0.0, 0.0)
    bot.send_message(
        uid,
        f"💰 رصيدك في {BOT_NAME}\n"
        f"• الرصيد المتاح: {bal}\n"
        f"• رصيد قيد المراجعة: {locked}\n"
        f"• الحد الأدنى للسحب: {MIN_WITHDRAW}",
    )


@bot.message_handler(func=lambda m: m.text == "📋 المهام")
def list_tasks(msg):
    uid = msg.from_user.id
    if not guard_user(uid):
        return
    cur.execute("SELECT id, title, url, reward FROM tasks ORDER BY id ASC")
    tasks = cur.fetchall()
    if not tasks:
        bot.send_message(uid, f"لا توجد مهام متاحة حاليًا في {BOT_NAME}.")
        return
    for tid, title, url, reward in tasks:
        cur.execute("SELECT 1 FROM completions WHERE user_id=? AND task_id=?", (uid, tid))
        if cur.fetchone():
            continue
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("فتح المهمة", url=url))
        kb.add(types.InlineKeyboardButton("تأكيد الإتمام", callback_data=f"done_{tid}"))
        bot.send_message(uid, f"• {title}\nالمكافأة: {reward}", reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("done_"))
def complete_task(call):
    uid = call.from_user.id
    if not guard_user(uid):
        return
    tid = int(call.data.split("_")[1])
    cur.execute("SELECT reward FROM tasks WHERE id=?", (tid,))
    row = cur.fetchone()
    if not row:
        return
    reward = row[0]
    try:
        cur.execute("INSERT INTO completions (user_id, task_id) VALUES (?, ?)", (uid, tid))
        cur.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (reward, uid))
        conn.commit()
        bot.answer_callback_query(call.id, f"تمت إضافة {reward} لرصيدك في {BOT_NAME}.")
    except sqlite3.IntegrityError:
        bot.answer_callback_query(call.id, "أكملت هذه المهمة مسبقًا.", show_alert=True)


# ================== نظام السحب للمستخدم ==================

@bot.message_handler(func=lambda m: m.text == "💸 سحب")
def withdraw_start(msg):
    uid = msg.from_user.id
    if not guard_user(uid):
        return
    methods = get_payment_methods()
    if not methods:
        bot.send_message(uid, "لا توجد طرق دفع متاحة حاليًا.")
        return

    cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,))
    bal = (cur.fetchone() or [0.0])[0]
    if bal < MIN_WITHDRAW:
        bot.send_message(
            uid,
            f"💸 السحب من {BOT_NAME}\n"
            f"رصيدك المتاح ({bal}) أقل من الحد الأدنى للسحب ({MIN_WITHDRAW}).",
        )
        return

    kb = types.InlineKeyboardMarkup()
    for method in methods:
        kb.add(types.InlineKeyboardButton(method, callback_data=f"wmethod_{method}"))

    withdraw_states[uid] = {"step": "method", "max_amount": bal}
    bot.send_message(
        uid,
        f"💸 السحب من {BOT_NAME}\n"
        f"رصيدك المتاح: {bal}\n"
        f"اختر وسيلة السحب:",
        reply_markup=kb,
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("wmethod_"))
def withdraw_choose_method(call):
    uid = call.from_user.id
    if not guard_user(uid):
        return
    method = call.data.replace("wmethod_", "", 1)
    state = withdraw_states.get(uid)
    if not state:
        return
    state["method"] = method
    state["step"] = "amount"
    bot.edit_message_text(
        f"💸 {BOT_NAME} — الوسيلة: {method}\n"
        f"أرسل المبلغ المطلوب سحبه (الحد الأدنى {MIN_WITHDRAW} / الأقصى {state['max_amount']}):",
        uid,
        call.message.message_id,
    )


@bot.message_handler(func=lambda m: withdraw_states.get(m.from_user.id, {}).get("step") == "amount")
def withdraw_amount(msg):
    uid = msg.from_user.id
    if not guard_user(uid):
        return
    state = withdraw_states[uid]
    try:
        amount = float(msg.text.strip())
    except ValueError:
        bot.send_message(uid, "أرسل رقمًا صحيحًا للمبلغ.")
        return

    cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,))
    bal = (cur.fetchone() or [0.0])[0]
    if amount < MIN_WITHDRAW or amount > bal:
        bot.send_message(uid, f"المبلغ يجب أن يكون بين {MIN_WITHDRAW} و {bal}.")
        return

    state["amount"] = amount
    state["step"] = "destination"
    bot.send_message(uid, "أرسل بيانات الاستلام:")


@bot.message_handler(func=lambda m: withdraw_states.get(m.from_user.id, {}).get("step") == "destination")
def withdraw_destination(msg):
    uid = msg.from_user.id
    if not guard_user(uid):
        return
    state = withdraw_states.pop(uid, None)
    if not state:
        return

    destination = msg.text.strip()
    amount = state["amount"]
    method = state["method"]

    cur.execute(
        "UPDATE users SET balance = balance - ?, locked_balance = locked_balance + ? WHERE user_id=? AND balance >= ?",
        (amount, amount, uid, amount),
    )
    if cur.rowcount == 0:
        conn.rollback()
        bot.send_message(uid, "تعذر حجز الرصيد، حاول مرة أخرى.")
        return

    cur.execute(
        "INSERT INTO withdrawals (user_id, amount, method, destination, status) VALUES (?, ?, ?, ?, 'pending')",
        (uid, amount, method, destination),
    )
    wid = cur.lastrowid
    conn.commit()

    bot.send_message(
        uid,
        f"⏳ {BOT_NAME} — تم استلام طلب السحب\n"
        f"• رقم الطلب: #{wid}\n"
        f"• المبلغ: {amount}\n"
        f"• الوسيلة: {method}\n"
        f"• الحالة: قيد المراجعة",
        reply_markup=main_menu(uid),
    )

    if ADMIN_ID:
        kb = types.InlineKeyboardMarkup()
        kb.row(
            types.InlineKeyboardButton("✅ موافقة", callback_data=f"w_approve_{wid}"),
            types.InlineKeyboardButton("❌ رفض", callback_data=f"w_reject_{wid}"),
        )
        bot.send_message(
            ADMIN_ID,
            f"📥 {BOT_NAME} — طلب سحب جديد #{wid}\n"
            f"• المستخدم: {uid}\n"
            f"• المبلغ: {amount}\n"
            f"• الوسيلة: {method}\n"
            f"• البيانات: {destination}",
            reply_markup=kb,
        )


# ================== زر الدعم ==================

@bot.message_handler(func=lambda m: m.text == "☎️ الدعم")
def support_handler(msg):
    uid = msg.from_user.id
    if not guard_user(uid):
        return

    if SUPPORT_URL:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("التواصل مع الدعم", url=SUPPORT_URL))
        bot.send_message(uid, f"☎️ الدعم الفني — {BOT_NAME}\nاضغط للانتقال إلى حساب الدعم:", reply_markup=kb)
        return

    if not ADMIN_ID:
        bot.send_message(uid, "الدعم الفني غير متاح حاليًا.")
        return

    support_states[uid] = True
    bot.send_message(uid, f"☎️ الدعم الفني — {BOT_NAME}\nاكتب رسالتك الآن وسيتم إرسالها للأدمن.")


@bot.message_handler(func=lambda m: support_states.get(m.from_user.id) is True)
def support_forward(msg):
    uid = msg.from_user.id
    support_states.pop(uid, None)

    if not guard_user(uid):
        return

    text = (msg.text or "").strip()
    if not text:
        bot.send_message(uid, "أرسل نصًا واضحًا لرسالة الدعم.", reply_markup=main_menu(uid))
        return

    username = f"@{msg.from_user.username}" if msg.from_user.username else "بدون يوزر"
    bot.send_message(
        ADMIN_ID,
        f"📩 رسالة دعم — {BOT_NAME}\n"
        f"• المستخدم: {uid} ({username})\n"
        f"• الرسالة:\n{text}",
    )
    bot.send_message(uid, "✅ تم إرسال رسالتك إلى فريق الدعم.", reply_markup=main_menu(uid))


# ================== لوحة الأدمن ==================

@bot.message_handler(commands=["admin"])
@bot.message_handler(func=lambda m: m.text == "🛠️ لوحة الأدمن")
def open_admin_panel(msg):
    uid = msg.from_user.id
    if not is_admin(uid):
        return
    admin_states.pop(uid, None)
    bot.send_message(uid, f"🛠️ لوحة الأدمن — {BOT_NAME}", reply_markup=admin_menu())


@bot.message_handler(func=lambda m: m.text == "🚫 حظر مستخدم")
def admin_ban_start(msg):
    if not is_admin(msg.from_user.id):
        return
    admin_states[msg.from_user.id] = {"step": "ban_user"}
    bot.send_message(msg.from_user.id, "أرسل user_id المستخدم المراد حظره:")


@bot.message_handler(func=lambda m: m.text == "✅ إلغاء حظر مستخدم")
def admin_unban_start(msg):
    if not is_admin(msg.from_user.id):
        return
    admin_states[msg.from_user.id] = {"step": "unban_user"}
    bot.send_message(msg.from_user.id, "أرسل user_id المستخدم لإلغاء حظره:")


@bot.message_handler(func=lambda m: m.text == "➕ اشتراك إجباري")
def admin_add_channel_start(msg):
    if not is_admin(msg.from_user.id):
        return
    admin_states[msg.from_user.id] = {"step": "add_channel"}
    bot.send_message(msg.from_user.id, "أرسل معرّف القناة (مثال: @MyChannel أو -100...):")


@bot.message_handler(func=lambda m: m.text == "➖ إلغاء اشتراك إجباري")
def admin_remove_channel_menu(msg):
    if not is_admin(msg.from_user.id):
        return
    channels = get_required_channels()
    if not channels:
        bot.send_message(msg.from_user.id, "لا توجد قنوات اشتراك إجباري مضافة.")
        return
    kb = types.InlineKeyboardMarkup()
    for ch in channels:
        kb.add(types.InlineKeyboardButton(f"❌ {ch}", callback_data=f"delch_{ch}"))
    bot.send_message(msg.from_user.id, "اختر القناة لإلغاء الاشتراك الإجباري:", reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("delch_"))
def admin_remove_channel_cb(call):
    if not is_admin(call.from_user.id):
        return
    ch = call.data.replace("delch_", "", 1)
    cur.execute("DELETE FROM channels WHERE channel=?", (ch,))
    conn.commit()
    bot.edit_message_text(f"✅ تم إلغاء الاشتراك الإجباري لـ {ch}.", call.from_user.id, call.message.message_id)
    bot.answer_callback_query(call.id, "تم الحذف.")


@bot.message_handler(func=lambda m: m.text == "💳 إضافة طريقة دفع")
def admin_add_method_start(msg):
    if not is_admin(msg.from_user.id):
        return
    admin_states[msg.from_user.id] = {"step": "add_method"}
    bot.send_message(msg.from_user.id, "أرسل اسم طريقة الدفع (مثال: Binance):")


@bot.message_handler(func=lambda m: m.text == "🗑️ إلغاء طريقة دفع")
def admin_remove_method_menu(msg):
    if not is_admin(msg.from_user.id):
        return
    methods = get_payment_methods()
    if not methods:
        bot.send_message(msg.from_user.id, "لا توجد طرق دفع مضافة.")
        return
    kb = types.InlineKeyboardMarkup()
    for m in methods:
        kb.add(types.InlineKeyboardButton(f"❌ {m}", callback_data=f"delpm_{m}"))
    bot.send_message(msg.from_user.id, "اختر طريقة الدفع لإلغائها:", reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("delpm_"))
def admin_remove_method_cb(call):
    if not is_admin(call.from_user.id):
        return
    m = call.data.replace("delpm_", "", 1)
    cur.execute("DELETE FROM payment_methods WHERE name=?", (m,))
    conn.commit()
    bot.edit_message_text(f"✅ تم إلغاء طريقة الدفع: {m}.", call.from_user.id, call.message.message_id)
    bot.answer_callback_query(call.id, "تم الحذف.")


@bot.message_handler(func=lambda m: m.text == "✉️ رسالة للمستخدمين")
def admin_message_users_start(msg):
    if not is_admin(msg.from_user.id):
        return
    admin_states[msg.from_user.id] = {"step": "broadcast"}
    bot.send_message(msg.from_user.id, "أرسل نص الرسالة لإرسالها لجميع المستخدمين:")


@bot.message_handler(func=lambda m: m.text == "➕ إضافة مهمة")
def admin_add_task_start(msg):
    if not is_admin(msg.from_user.id):
        return
    admin_states[msg.from_user.id] = {"step": "add_task"}
    bot.send_message(msg.from_user.id, "أرسل المهمة بالصيغة:\nالعنوان | الرابط | المكافأة")


@bot.message_handler(func=lambda m: m.text == "🗑️ حذف مهمة")
def admin_delete_task_menu(msg):
    if not is_admin(msg.from_user.id):
        return
    rows = cur.execute("SELECT id, title, reward FROM tasks ORDER BY id DESC").fetchall()
    if not rows:
        bot.send_message(msg.from_user.id, "لا توجد مهام لحذفها.")
        return
    kb = types.InlineKeyboardMarkup()
    for tid, title, reward in rows:
        kb.add(types.InlineKeyboardButton(f"🗑️ #{tid} {title} ({reward})", callback_data=f"deltask_{tid}"))
    bot.send_message(msg.from_user.id, "اختر المهمة لحذفها:", reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("deltask_"))
def admin_delete_task_cb(call):
    if not is_admin(call.from_user.id):
        return
    tid = int(call.data.replace("deltask_", ""))
    cur.execute("DELETE FROM completions WHERE task_id=?", (tid,))
    cur.execute("DELETE FROM tasks WHERE id=?", (tid,))
    conn.commit()
    bot.edit_message_text(f"🗑️ تم حذف المهمة #{tid}.", call.from_user.id, call.message.message_id)
    bot.answer_callback_query(call.id, "تم الحذف.")


@bot.message_handler(func=lambda m: m.text == "📈 زيادة سعر المهمات")
def admin_increase_tasks_start(msg):
    if not is_admin(msg.from_user.id):
        return
    admin_states[msg.from_user.id] = {"step": "inc_tasks"}
    bot.send_message(msg.from_user.id, "أرسل قيمة الزيادة لكل المهام (مثال: 2):")


@bot.message_handler(func=lambda m: m.text == "📉 تقليل سعر المهمات")
def admin_decrease_tasks_start(msg):
    if not is_admin(msg.from_user.id):
        return
    admin_states[msg.from_user.id] = {"step": "dec_tasks"}
    bot.send_message(msg.from_user.id, "أرسل قيمة التخفيض لكل المهام (مثال: 2):")


@bot.message_handler(func=lambda m: is_admin(m.from_user.id) and m.from_user.id in admin_states)
def admin_state_handler(msg):
    uid = msg.from_user.id
    state = admin_states.pop(uid, None)
    if not state:
        return

    step = state["step"]
    text = msg.text.strip()

    if step == "ban_user":
        try:
            target_id = int(text)
            cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target_id,))
            cur.execute("UPDATE users SET is_banned=1 WHERE user_id=?", (target_id,))
            conn.commit()
            bot.send_message(uid, f"🚫 تم حظر المستخدم {target_id}.", reply_markup=admin_menu())
        except ValueError:
            bot.send_message(uid, "أرسل رقم user_id صحيح.", reply_markup=admin_menu())

    elif step == "unban_user":
        try:
            target_id = int(text)
            cur.execute("UPDATE users SET is_banned=0 WHERE user_id=?", (target_id,))
            conn.commit()
            bot.send_message(uid, f"✅ تم إلغاء حظر المستخدم {target_id}.", reply_markup=admin_menu())
        except ValueError:
            bot.send_message(uid, "أرسل رقم user_id صحيح.", reply_markup=admin_menu())

    elif step == "add_channel":
        ch = text if (text.startswith("@") or text.startswith("-100")) else f"@{text}"
        cur.execute("INSERT OR IGNORE INTO channels (channel) VALUES (?)", (ch,))
        conn.commit()
        bot.send_message(uid, f"✅ تمت إضافة القناة {ch} للاشتراك الإجباري.", reply_markup=admin_menu())

    elif step == "add_method":
        cur.execute("INSERT OR IGNORE INTO payment_methods (name) VALUES (?)", (text,))
        conn.commit()
        bot.send_message(uid, f"✅ تمت إضافة طريقة الدفع: {text}", reply_markup=admin_menu())

    elif step == "broadcast":
        users = [r[0] for r in cur.execute("SELECT user_id FROM users WHERE is_banned=0").fetchall()]
        sent = 0
        failed = 0
        for target_id in users:
            try:
                bot.send_message(target_id, f"✉️ {BOT_NAME}\n\n{text}")
                sent += 1
            except Exception:
                failed += 1
        bot.send_message(uid, f"تم الإرسال لـ {sent} مستخدم (فشل: {failed}).", reply_markup=admin_menu())

    elif step == "add_task":
        try:
            title, url, reward = [x.strip() for x in text.split("|")]
            cur.execute("INSERT INTO tasks (title, url, reward) VALUES (?, ?, ?)", (title, url, float(reward)))
            conn.commit()
            bot.send_message(uid, f"✅ تمت إضافة المهمة: {title}", reply_markup=admin_menu())
        except Exception:
            bot.send_message(uid, "صيغة غير صحيحة. استخدم: العنوان | الرابط | المكافأة", reply_markup=admin_menu())

    elif step == "inc_tasks":
        try:
            delta = float(text)
            cur.execute("UPDATE tasks SET reward = reward + ?", (delta,))
            conn.commit()
            bot.send_message(uid, f"📈 تمت زيادة سعر جميع المهام بمقدار {delta}.", reply_markup=admin_menu())
        except ValueError:
            bot.send_message(uid, "أرسل رقمًا صحيحًا.", reply_markup=admin_menu())

    elif step == "dec_tasks":
        try:
            delta = float(text)
            cur.execute("UPDATE tasks SET reward = MAX(0, reward - ?)", (delta,))
            conn.commit()
            bot.send_message(uid, f"📉 تم تقليل سعر جميع المهام بمقدار {delta}.", reply_markup=admin_menu())
        except ValueError:
            bot.send_message(uid, "أرسل رقمًا صحيحًا.", reply_markup=admin_menu())


@bot.message_handler(commands=["withdraws"])
@bot.message_handler(func=lambda m: m.text == "🛡️ لوحة السحوبات")
def admin_withdraws(msg):
    if not is_admin(msg.from_user.id):
        return

    cur.execute(
        "SELECT id, user_id, amount, method, destination, created_at FROM withdrawals WHERE status='pending' ORDER BY id ASC LIMIT 15"
    )
    rows = cur.fetchall()
    if not rows:
        bot.send_message(ADMIN_ID, f"لا توجد طلبات سحب معلقة في {BOT_NAME}.")
        return

    for wid, uid, amount, method, dest, created_at in rows:
        kb = types.InlineKeyboardMarkup()
        kb.row(
            types.InlineKeyboardButton("✅ موافقة", callback_data=f"w_approve_{wid}"),
            types.InlineKeyboardButton("❌ رفض", callback_data=f"w_reject_{wid}"),
        )
        bot.send_message(
            ADMIN_ID,
            f"🛡️ {BOT_NAME} — طلب #{wid}\n"
            f"• المستخدم: {uid}\n"
            f"• المبلغ: {amount}\n"
            f"• الوسيلة: {method}\n"
            f"• البيانات: {dest}\n"
            f"• الوقت: {created_at}",
            reply_markup=kb,
        )


@bot.callback_query_handler(func=lambda c: c.data.startswith(("w_approve_", "w_reject_")))
def admin_decide_withdraw(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id, "غير مصرح.", show_alert=True)
        return

    action, wid_str = (
        ("approve", call.data.replace("w_approve_", ""))
        if call.data.startswith("w_approve_")
        else ("reject", call.data.replace("w_reject_", ""))
    )
    wid = int(wid_str)

    cur.execute("SELECT user_id, amount, status FROM withdrawals WHERE id=?", (wid,))
    row = cur.fetchone()
    if not row:
        bot.answer_callback_query(call.id, "الطلب غير موجود.", show_alert=True)
        return

    uid, amount, status = row
    if status != "pending":
        bot.answer_callback_query(call.id, f"تمت معالجة الطلب مسبقًا ({status}).", show_alert=True)
        return

    if action == "approve":
        cur.execute("UPDATE withdrawals SET status='approved' WHERE id=?", (wid,))
        cur.execute("UPDATE users SET locked_balance = MAX(0, locked_balance - ?) WHERE user_id=?", (amount, uid))
        conn.commit()
        bot.edit_message_text(
            f"{call.message.text}\n\n✅ {BOT_NAME} — تمت الموافقة على الطلب #{wid}.",
            ADMIN_ID,
            call.message.message_id,
        )
        bot.send_message(
            uid,
            f"✅ {BOT_NAME} — تمت الموافقة على طلب السحب\n"
            f"• رقم الطلب: #{wid}\n"
            f"• المبلغ المحوّل: {amount}",
        )
    else:
        cur.execute("UPDATE withdrawals SET status='rejected' WHERE id=?", (wid,))
        cur.execute(
            "UPDATE users SET locked_balance = MAX(0, locked_balance - ?), balance = balance + ? WHERE user_id=?",
            (amount, amount, uid),
        )
        conn.commit()
        bot.edit_message_text(
            f"{call.message.text}\n\n❌ {BOT_NAME} — تم رفض الطلب #{wid} وإرجاع الرصيد.",
            ADMIN_ID,
            call.message.message_id,
        )
        bot.send_message(
            uid,
            f"❌ {BOT_NAME} — تم رفض طلب السحب\n"
            f"• رقم الطلب: #{wid}\n"
            f"• تم إرجاع {amount} إلى رصيدك المتاح.",
        )

    bot.answer_callback_query(call.id, "تم التحديث.")


bot.infinity_polling(skip_pending=True)
