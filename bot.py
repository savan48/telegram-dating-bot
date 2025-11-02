"""
Telegram Dating Bot — анкета через /start (UA)
"""
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardRemove
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationBuilder, CommandHandler, ConversationHandler,
    MessageHandler, CallbackQueryHandler, ContextTypes, filters
)
import os, re, sqlite3
from datetime import datetime

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
DB_PATH = "db.sqlite3"

PHOTO, FULLNAME, BIO, BLOCKLIST = range(4)

# ---------- DATABASE ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

with db() as conn:
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        tg_username TEXT,
        photo_file_id TEXT,
        full_name TEXT,
        bio TEXT,
        avoid_list TEXT,
        created_at TEXT,
        updated_at TEXT
    )""")
    conn.commit()

def now_iso(): return datetime.utcnow().isoformat()

def upsert(uid, **fields):
    with db() as conn:
        row = conn.execute("SELECT 1 FROM users WHERE user_id=?", (uid,)).fetchone()
        if row:
            sets = ",".join([f"{k}=?" for k in fields])
            conn.execute(f"UPDATE users SET {sets}, updated_at=? WHERE user_id=?",
                         [*fields.values(), now_iso(), uid])
        else:
            cols = ",".join(["user_id", *fields.keys(), "created_at", "updated_at"])
            vals = [uid, *fields.values(), now_iso(), now_iso()]
            conn.execute(f"INSERT INTO users({cols}) VALUES({','.join(['?']*len(vals))})", vals)
        conn.commit()

def get_user(uid):
    with db() as conn:
        return conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()

def profile_text(u):
    avoid = u["avoid_list"] or "—"
    return (f"<b>Профіль</b>\n\n<b>ПІБ:</b> {u['full_name'] or '—'}\n"
            f"<b>Біо:</b> {u['bio'] or '—'}\n<b>Не показувати:</b> {avoid}\n")

# ---------- CONVERSATION ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    upsert(user.id, tg_username=user.username)
    await update.message.reply_text(
        "Привіт! Створимо анкету. Спочатку надішли <b>своє фото</b>.",
        parse_mode=ParseMode.HTML,
        reply_markup=ReplyKeyboardRemove()
    )
    return PHOTO

async def photo_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.photo:
        await update.message.reply_text("Надішли фото як зображення, будь ласка.")
        return PHOTO
    upsert(update.effective_user.id, photo_file_id=update.message.photo[-1].file_id)
    await update.message.reply_text("Дякую! Введи свій <b>ПІБ</b> (повністю)", parse_mode=ParseMode.HTML)
    return FULLNAME

async def name_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    upsert(update.effective_user.id, full_name=name)
    await update.message.reply_text("Супер! Напиши <b>коротку біографію</b> (1–3 речення)", parse_mode=ParseMode.HTML)
    return BIO

async def bio_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    bio = update.message.text.strip()
    upsert(update.effective_user.id, bio=bio)
    await update.message.reply_text(
        "Останній крок. Вкажи <b>номери або @юзернейми</b>, яких не хочеш бачити (через кому), або '-' якщо нема.",
        parse_mode=ParseMode.HTML)
    return BLOCKLIST

def normalize_avoid(text: str):
    if text.strip() == "-": return ""
    parts = re.split(r"[\\s,;]+", text)
    return ", ".join([p.strip().lower() for p in parts if p.strip()])

async def avoid_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    avoid = normalize_avoid(update.message.text)
    upsert(update.effective_user.id, avoid_list=avoid)
    u = get_user(update.effective_user.id)

