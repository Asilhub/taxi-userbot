import sqlite3
import os
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), "taxibot.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    # Enable WAL mode for better concurrency
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER UNIQUE NOT NULL,
        username TEXT,
        full_name TEXT,
        phone TEXT,
        is_active INTEGER DEFAULT 1,
        is_admin INTEGER DEFAULT 0,
        subscription_end TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        phone TEXT NOT NULL,
        session_string TEXT,
        is_active INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        group_id INTEGER NOT NULL,
        group_title TEXT,
        group_username TEXT,
        is_active INTEGER DEFAULT 1,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        text TEXT,
        media_file_id TEXT,
        media_type TEXT,
        interval_minutes INTEGER DEFAULT 60,
        is_active INTEGER DEFAULT 0,
        send_on_activity INTEGER DEFAULT 0,
        msg_count_threshold INTEGER DEFAULT 1,
        last_sent TEXT,
        next_send TEXT,
        send_count INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS send_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        message_id INTEGER NOT NULL,
        group_id INTEGER NOT NULL,
        status TEXT DEFAULT 'ok',
        sent_at TEXT DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        amount INTEGER,
        months INTEGER DEFAULT 1,
        status TEXT DEFAULT 'pending',
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );
    """)
    
    # Migration: Ehtimoliy yangi ustunni qo'shish
    try:
        c.execute("ALTER TABLE messages ADD COLUMN msg_count_threshold INTEGER DEFAULT 1")
    except Exception:
        pass

    conn.commit()
    conn.close()
    print("✅ Database initialized")

# ── USERS ──────────────────────────────────────────────
def get_user(telegram_id):
    conn = get_conn()
    user = conn.execute(
        "SELECT * FROM users WHERE telegram_id=?", (telegram_id,)
    ).fetchone()
    conn.close()
    return user

def create_user(telegram_id, username, full_name):
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO users (telegram_id, username, full_name) VALUES (?,?,?)",
        (telegram_id, username, full_name)
    )
    conn.commit()
    conn.close()

def set_admin(telegram_id, is_admin=1):
    conn = get_conn()
    conn.execute("UPDATE users SET is_admin=? WHERE telegram_id=?", (is_admin, telegram_id))
    conn.commit()
    conn.close()

def get_all_users():
    conn = get_conn()
    users = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
    conn.close()
    return users

def set_subscription(telegram_id, months=1):
    conn = get_conn()
    user = conn.execute("SELECT subscription_end FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
    now = datetime.now()
    if user and user["subscription_end"] and len(user["subscription_end"]) > 5:
        try:
            current_end = datetime.fromisoformat(user["subscription_end"])
            if current_end > now:
                new_end = current_end + timedelta(days=30 * months)
            else:
                new_end = now + timedelta(days=30 * months)
        except Exception:
            new_end = now + timedelta(days=30 * months)
    else:
        new_end = now + timedelta(days=30 * months)
    conn.execute(
        "UPDATE users SET subscription_end=?, is_active=1 WHERE telegram_id=?",
        (new_end.isoformat(), telegram_id)
    )
    conn.commit()
    conn.close()
    return new_end

def is_subscribed(telegram_id):
    """Obunani tekshirish"""
    conn = get_conn()
    user = conn.execute(
        "SELECT subscription_end FROM users WHERE telegram_id=?", (telegram_id,)
    ).fetchone()
    conn.close()
    
    if not user or not user["subscription_end"]:
        return False
        
    try:
        end_date = datetime.fromisoformat(user["subscription_end"])
        return end_date > datetime.now()
    except Exception:
        return False

# ── SESSIONS ──────────────────────────────────────────
def save_session(user_id, phone, session_string):
    conn = get_conn()
    conn.execute("UPDATE sessions SET is_active=0 WHERE user_id=?", (user_id,))
    conn.execute(
        "INSERT OR REPLACE INTO sessions (user_id, phone, session_string, is_active) VALUES (?,?,?,1)",
        (user_id, phone, session_string)
    )
    conn.commit()
    conn.close()

def get_session(user_id):
    conn = get_conn()
    s = conn.execute(
        "SELECT * FROM sessions WHERE user_id=? AND is_active=1", (user_id,)
    ).fetchone()
    conn.close()
    return s

def invalidate_session(user_id):
    """Sessionni yaroqsiz deb belgilash (chiqarib yuborilganda)"""
    conn = get_conn()
    conn.execute("UPDATE sessions SET is_active=0 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()

def get_all_active_sessions():
    conn = get_conn()
    rows = conn.execute("""
        SELECT s.*, u.telegram_id FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.is_active=1
    """).fetchall()
    conn.close()
    return rows

# ── GROUPS ────────────────────────────────────────────
def add_group(user_id, group_id, group_title, group_username=""):
    conn = get_conn()
    existing = conn.execute(
        "SELECT id FROM groups WHERE user_id=? AND group_id=?", (user_id, group_id)
    ).fetchone()
    if not existing:
        conn.execute(
            "INSERT INTO groups (user_id, group_id, group_title, group_username, is_active) VALUES (?,?,?,?,1)",
            (user_id, group_id, group_title, group_username)
        )
    else:
        conn.execute(
            "UPDATE groups SET is_active=1, group_title=?, group_username=? WHERE id=?",
            (group_title, group_username, existing["id"])
        )
    conn.commit()
    conn.close()

def get_groups(user_id):
    conn = get_conn()
    groups = conn.execute(
        "SELECT * FROM groups WHERE user_id=? AND is_active=1", (user_id,)
    ).fetchall()
    conn.close()
    return groups

def delete_group(group_db_id, user_id):
    conn = get_conn()
    conn.execute("UPDATE groups SET is_active=0 WHERE id=? AND user_id=?", (group_db_id, user_id))
    conn.commit()
    conn.close()

# ── MESSAGES ──────────────────────────────────────────
def save_message(user_id, text="", media_file_id="", media_type="", interval_minutes=60, send_on_activity=0, msg_count_threshold=1):
    conn = get_conn()
    user_id = int(user_id)
    # Avvalgi barcha xabarlarni nofaol qilish
    conn.execute("UPDATE messages SET is_active=0 WHERE user_id=?", (user_id,))
    now = datetime.now()
    # Birinchi xabar darhol yuborilishi uchun next_send ni hozirgi vaqtga qo'yamiz
    next_send = now.isoformat()
    conn.execute("""
        INSERT INTO messages (user_id, text, media_file_id, media_type, interval_minutes, is_active, send_on_activity, msg_count_threshold, next_send)
        VALUES (?,?,?,?,?,1,?,?,?)
    """, (user_id, text, media_file_id, media_type, interval_minutes, send_on_activity, msg_count_threshold, next_send))
    conn.commit()
    conn.close()

def get_message(user_id):
    conn = get_conn()
    msg = conn.execute(
        "SELECT * FROM messages WHERE user_id=? AND is_active=1 ORDER BY id DESC LIMIT 1", (user_id,)
    ).fetchone()
    conn.close()
    return msg

def get_due_messages():
    """Vaqti kelgan xabarlarni qaytaradi"""
    conn = get_conn()
    now = datetime.now().isoformat()
    rows = conn.execute("""
        SELECT m.*, u.telegram_id FROM messages m
        JOIN users u ON u.id = m.user_id
        WHERE m.id IN (SELECT MAX(id) FROM messages WHERE is_active=1 GROUP BY user_id)
        AND m.next_send <= ?
    """, (now,)).fetchall()
    conn.close()
    return rows

def update_message_sent(message_id, interval_minutes):
    conn = get_conn()
    now = datetime.now()
    next_send = (now + timedelta(minutes=interval_minutes)).isoformat()
    conn.execute("""
        UPDATE messages SET last_sent=?, next_send=?, send_count=send_count+1
        WHERE id=?
    """, (now.isoformat(), next_send, message_id))
    conn.commit()
    conn.close()

def stop_message(user_id):
    conn = get_conn()
    conn.execute("UPDATE messages SET is_active=0 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()

def log_send(user_id, message_id, group_id, status="ok"):
    """Yuborilgan xabarni log qilish - group_id bu Telegram ID bo'lishi kerak"""
    conn = get_conn()
    conn.execute(
        "INSERT INTO send_log (user_id, message_id, group_id, status) VALUES (?,?,?,?)",
        (user_id, message_id, group_id, status)
    )
    conn.commit()
    conn.close()

def get_stats(user_id):
    conn = get_conn()
    total = conn.execute(
        "SELECT COUNT(*) as c FROM send_log WHERE user_id=?", (user_id,)
    ).fetchone()["c"]
    today = conn.execute(
        "SELECT COUNT(*) as c FROM send_log WHERE user_id=? AND date(sent_at)=date('now')",
        (user_id,)
    ).fetchone()["c"]
    groups = conn.execute(
        "SELECT COUNT(*) as c FROM groups WHERE user_id=? AND is_active=1", (user_id,)
    ).fetchone()["c"]
    conn.close()
    return {"total": total, "today": today, "groups": groups}

def get_recent_logs(user_id, limit=5):
    conn = get_conn()
    logs = conn.execute("""
        SELECT l.*, g.group_title 
        FROM send_log l
        JOIN groups g ON l.group_id = g.group_id
        WHERE l.user_id = ?
        ORDER BY l.sent_at DESC
        LIMIT ?
    """, (user_id, limit)).fetchall()
    conn.close()
    return logs

def get_admin_stats():
    conn = get_conn()
    total_users = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
    active_subs = conn.execute(
        "SELECT COUNT(*) as c FROM users WHERE subscription_end > datetime('now')"
    ).fetchone()["c"]
    total_sends = conn.execute("SELECT COUNT(*) as c FROM send_log").fetchone()["c"]
    today_sends = conn.execute(
        "SELECT COUNT(*) as c FROM send_log WHERE date(sent_at)=date('now')"
    ).fetchone()["c"]
    conn.close()
    return {
        "total_users": total_users,
        "active_subs": active_subs,
        "total_sends": total_sends,
        "today_sends": today_sends
    }

def get_users_detailed_stats():
    """Admin uchun barcha foydalanuvchilarning kengaytirilgan statistikasi"""
    conn = get_conn()
    now = datetime.now().isoformat()
    # Har bir user uchun session, message va bugungi statistika
    rows = conn.execute("""
        SELECT 
            u.id, u.telegram_id, u.full_name, u.username, u.subscription_end,
            (SELECT COUNT(*) FROM sessions s WHERE s.user_id = u.id AND s.is_active = 1) as has_session,
            (SELECT COUNT(*) FROM messages m WHERE m.user_id = u.id AND m.is_active = 1) as has_active_msg,
            (SELECT COUNT(*) FROM send_log l WHERE l.user_id = u.id AND date(l.sent_at) = date('now')) as today_sends
        FROM users u
        ORDER BY u.subscription_end DESC, u.created_at DESC
    """).fetchall()
    conn.close()
    return rows
