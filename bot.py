import time
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
    ContextTypes, ConversationHandler, CallbackQueryHandler
)
from config import BOT_TOKEN, ADMIN_ID
from database import init_db, get_user, update_user, get_setting, set_setting
import sqlite3
from config import DB_PATH

# حالت‌های گفتگو
WAIT_WALLET, WAIT_WITHDRAW_AMOUNT, WAIT_WITHDRAW_VOICE = range(3)

def main_keyboard(user_id):
    kb = [
        [KeyboardButton("💰 بالانس"), KeyboardButton("🎁 بونوس")],
        [KeyboardButton("👥 دعوت"), KeyboardButton("💳 والت")],
        [KeyboardButton("💸 برداشت"), KeyboardButton("📋 تسک")],
    ]
    if user_id == ADMIN_ID:
        kb.append([KeyboardButton("⚙️ پنل ادمین")])
    return ReplyKeyboardMarkup(kb, resize_keyboard=True)

async def is_member(bot, user_id, channel):
    try:
        m = await bot.get_chat_member(channel, user_id)
        return m.status not in ("left", "kicked")
    except Exception:
        return False

# ---------- استارت و بررسی عضویت ----------
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    get_user(user.id)
    
    # --- ثبت دعوت (قبل از بررسی عضویت) ---
    if ctx.args:
        try:
            inviter = int(ctx.args[0])
            if inviter != user.id:
                row = get_user(user.id)
                if row[5] is None: # اگر قبلاً دعوت نشده باشد
                    update_user(user.id, invited_by=inviter)
                    inviter_row = get_user(inviter)
                    reward = int(get_setting("referral_reward"))
                    update_user(inviter, balance=inviter_row[1] + reward, referral_count=inviter_row[6] + 1)
                    # به دعوت‌کننده اطلاع بده
                    try:
                        await ctx.bot.send_message(inviter, f"🎉 یک کاربر جدید با لینک شما وارد شد! {reward} افغانی به موجودی شما اضافه شد.")
                    except:
                        pass
        except Exception as e:
            print(f"Error in referral: {e}")
    # -------------------------------------

    # --- بررسی عضویت اجباری ---
    channels_str = get_setting("channels") or ""
    chans = [c.strip() for c in channels_str.split(",") if c.strip()]
    
    missing = []
    for ch in chans:
        if not await is_member(ctx.bot, user.id, ch):
            missing.append(ch)
    
    if missing:
        text = "⚠️ برای استفاده از ربات، ابتدا باید در کانال‌های زیر عضو شوید:\n\n"
        keyboard = []
        for ch in missing:
            clean_ch = ch.replace("@", "")
            link = f"https://t.me/{clean_ch}"
            keyboard.append([InlineKeyboardButton(f"📢 عضویت در {ch}", url=link)])
        
        keyboard.append([InlineKeyboardButton("✅ عضو شدم، بررسی کن", callback_data="check_join")])
        
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        return

    # --- نمایش منوی اصلی ---
    await update.message.reply_text(
        "خوش آمدی! 👋\nاز دکمه‌های زیر استفاده کن.",
        reply_markup=main_keyboard(user.id)
    )

async def check_join_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    user_id = q.from_user.id
    
    channels_str = get_setting("channels") or ""
    chans = [c.strip() for c in channels_str.split(",") if c.strip()]
    
    missing = []
    for ch in chans:
        if not await is_member(ctx.bot, user_id, ch):
            missing.append(ch)
            
    if missing:
        await q.edit_message_text("❌ شما هنوز در همه کانال‌ها عضو نشده‌اید. لطفاً دوباره تلاش کنید.")
    else:
        await q.edit_message_text("✅ عضویت شما تایید شد! حالا می‌توانید از ربات استفاده کنید.")
        await ctx.bot.send_message(
            user_id, 
            "از منوی زیر استفاده کن:", 
            reply_markup=main_keyboard(user_id)
        )

# ---------- دکمه‌های اصلی ----------
async def balance(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    row = get_user(update.effective_user.id)
    await update.message.reply_text(f"💰 موجودی شما: {row[1]} افغانی")

async def bonus(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = get_user(uid)
    now = int(time.time())
    if now - row[3] < 86400:
        rem = 86400 - (now - row[3])
        h, m = rem // 3600, (rem % 3600) // 60
        await update.message.reply_text(f"⏳ {h} ساعت و {m} دقیقه دیگر امتحان کن.")
        return
    amt = int(get_setting("bonus_amount"))
    update_user(uid, balance=row[1] + amt, last_bonus_time=now)
    await update.message.reply_text(f"🎁 {amt} افغانی بونوس گرفتی!")

async def invite(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = get_user(uid)
    bot_username = (await ctx.bot.get_me()).username
    link = f"https://t.me/{bot_username}?start={uid}"
    await update.message.reply_text(
        f"👥 لینک دعوت تو:\n{link}\n\n"
        f"تعداد دعوت: {row[6]}\n"
        f"درآمد از دعوت: {row[6] * int(get_setting('referral_reward'))} افغانی"
    )

async def wallet(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    row = get_user(update.effective_user.id)
    if row[2]:
        await update.message.reply_text(f"💳 شماره والت ثبت‌شده: {row[2]}\nبرای تغییر، شماره جدید را بفرست:")
    else:
        await update.message.reply_text("💳 شماره والت (همراه/اتصال) خود را بفرست:")
    return WAIT_WALLET

async def wallet_save(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    update_user(update.effective_user.id, wallet_number=update.message.text)
    await update.message.reply_text("✅ شماره والت ذخیره شد.", reply_markup=main_keyboard(update.effective_user.id))
    return ConversationHandler.END

# ---------- برداشت با ویس رضایت ----------
async def withdraw(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = get_user(uid)
    minw = int(get_setting("min_withdraw"))
    if not row[2]:
        await update.message.reply_text("اول شماره والت را ثبت کن (دکمه 💳 والت).")
        return ConversationHandler.END
    if row[1] < minw:
        await update.message.reply_text(f"حداقل برداشت {minw} افغانی است. موجودی تو: {row[1]}")
        return ConversationHandler.END
    
    await update.message.reply_text(f"مبلغ برداشت را بنویس (حداقل {minw}):")
    return WAIT_WITHDRAW_AMOUNT

async def withdraw_amount(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = get_user(uid)
    try:
        amt = int(update.message.text)
    except ValueError:
        await update.message.reply_text("عدد معتبر بفرست.")
        return WAIT_WITHDRAW_AMOUNT
    
    minw = int(get_setting("min_withdraw"))
    if amt < minw or amt > row[1]:
        await update.message.reply_text("مبلغ نامعتبر است یا موجودی کافی نیست.")
        return WAIT_WITHDRAW_AMOUNT
    
    ctx.user_data['withdraw_amount'] = amt
    
    await update.message.reply_text(
        "🎙 **مرحله نهایی:**\n"
        "لطفاً یک **ویس (پیام صوتی)** ضبط کن و در آن بگو:\n"
        f"«اینجانب با برداشت مبلغ {amt} افغانی از حساب خود در این ربات موافقت می‌کنم.»\n\n"
        "این ویس برای تایید نهایی به ادمین ارسال می‌شود.",
        parse_mode="Markdown"
    )
    return WAIT_WITHDRAW_VOICE

async def withdraw_voice(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not update.message.voice:
        await update.message.reply_text("❌ لطفاً فقط یک **ویس (Voice)** بفرست، نه متن یا عکس.")
        return WAIT_WITHDRAW_VOICE

    uid = update.effective_user.id
    amt = ctx.user_data.get('withdraw_amount')
    
    if not amt:
        await update.message.reply_text("خطایی رخ داد. لطفاً از اول شروع کن.")
        return ConversationHandler.END

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO withdrawals (user_id, amount, created_at) VALUES (?, ?, ?)",
              (uid, amt, int(time.time())))
    wid = c.lastrowid
    conn.commit()
    conn.close()
    
    await update.message.reply_text(
        "✅ درخواست و ویس شما ثبت شد. پس از بررسی توسط ادمین، نتیجه به شما اطلاع داده می‌شود.",
        reply_markup=main_keyboard(uid)
    )
    
    admin_kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ تأیید", callback_data=f"appr_{wid}"),
        InlineKeyboardButton("❌ رد", callback_data=f"rej_{wid}"),
    ]])
    
    await ctx.bot.send_message(
        ADMIN_ID,
        f"📥 درخواست برداشت جدید #{wid}\n"
        f"👤 آیدی: {uid}\n"
        f"💰 مبلغ: {amt} افغانی\n"
        f"🎙 ویس رضایت در پیام بعدی ارسال می‌شود...",
        reply_markup=admin_kb
    )
    
    await ctx.bot.send_voice(
        ADMIN_ID,
        update.message.voice.file_id,
        caption=f"🎙 ویس رضایت مربوط به درخواست #{wid}"
    )
    
    ctx.user_data.pop('withdraw_amount', None)
    return ConversationHandler.END

# ---------- تسک ----------
async def task(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    row = get_user(uid)
    now = int(time.time())
    task_channel = get_setting("task_channel")
    
    if not task_channel:
        await update.message.reply_text("⚠️ هیچ تسکی توسط ادمین تنظیم نشده است.")
        return
        
    if now - row[4] < 86400:
        await update.message.reply_text("📋 تسک امروز انجام شده. فردا بیا.")
        return

    clean_ch = task_channel.replace("@", "")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔗 مشاهده کانال تسک", url=f"https://t.me/{clean_ch}")],
        [InlineKeyboardButton("✅ بررسی و دریافت پاداش", callback_data="check_task")]
    ])
    await update.message.reply_text(
        "📋 برای انجام تسک امروز، ابتدا روی لینک زیر کلیک کن و عضو کانال شو، سپس دکمه بررسی را بزن:",
        reply_markup=kb
    )

async def task_check_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    row = get_user(uid)
    now = int(time.time())
    task_channel = get_setting("task_channel")
    
    if not task_channel:
        await q.edit_message_text("⚠️ تسک تنظیم نشده است.")
        return
        
    if now - row[4] < 86400:
        await q.edit_message_text("📋 تسک امروز انجام شده. فردا بیا.")
        return

    if await is_member(ctx.bot, uid, task_channel):
        amt = int(get_setting("task_amount"))
        update_user(uid, balance=row[1] + amt, last_task_time=now)
        await q.edit_message_text(f"✅ تبریک! تسک انجام شد و {amt} افغانی به موجودی شما اضافه شد.")
    else:
        await q.edit_message_text("❌ شما هنوز عضو کانال تسک نشده‌اید. لطفاً ابتدا عضو شوید و سپس دوباره بررسی کنید.")

# ---------- پنل ادمین ----------
async def admin_panel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    
    kb = [
        [InlineKeyboardButton("📢 تنظیم کانال‌های عضویت", callback_data="admin_set_channels")],
        [InlineKeyboardButton("🎁 تنظیم مبلغ بونوس", callback_data="admin_set_bonus")],
        [InlineKeyboardButton("📋 تنظیم مبلغ تسک", callback_data="admin_set_task")],
        [InlineKeyboardButton("🔗 تنظیم کانال تسک", callback_data="admin_set_task_channel")],
        [InlineKeyboardButton("💸 تنظیم حداقل برداشت", callback_data="admin_set_min")],
        [InlineKeyboardButton("👥 تنظیم پاداش دعوت", callback_data="admin_set_reward")],
        [InlineKeyboardButton("📝 تنظیم کانال لاگ", callback_data="admin_set_log")],
    ]
    await update.message.reply_text(
        "⚙️ پنل ادمین\nلطفاً یکی از گزینه‌های زیر را انتخاب کنید:",
        reply_markup=InlineKeyboardMarkup(kb)
    )

async def admin_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != ADMIN_ID:
        await q.answer("⛔ شما دسترسی ندارید.", show_alert=True)
        return
    await q.answer()
    
    data = q.data
    if data == "admin_set_channels":
        ctx.user_data['admin_key'] = 'channels'
        await q.edit_message_text("کانال‌های عضویت اجباری را با کاما جدا کرده و بفرستید (مثال: @ch1,@ch2):")
    elif data == "admin_set_bonus":
        ctx.user_data['admin_key'] = 'bonus_amount'
        await q.edit_message_text("مبلغ بونوس را به عدد بفرستید:")
    elif data == "admin_set_task":
        ctx.user_data['admin_key'] = 'task_amount'
        await q.edit_message_text("مبلغ پاداش تسک را به عدد بفرستید:")
    elif data == "admin_set_task_channel":
        ctx.user_data['admin_key'] = 'task_channel'
        await q.edit_message_text("آیدی کانال تسک را بفرستید (مثال: @taskchannel):")
    elif data == "admin_set_min":
        ctx.user_data['admin_key'] = 'min_withdraw'
        await q.edit_message_text("حداقل مبلغ برداشت را به عدد بفرستید:")
    elif data == "admin_set_reward":
        ctx.user_data['admin_key'] = 'referral_reward'
        await q.edit_message_text("پاداش دعوت را به عدد بفرستید:")
    elif data == "admin_set_log":
        ctx.user_data['admin_key'] = 'log_channel'
        await q.edit_message_text("آیدی کانال لاگ را بفرستید (مثال: @logchannel):")

async def admin_value_input(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    key = ctx.user_data.get('admin_key')
    if not key:
        return
    value = update.message.text.strip()
    set_setting(key, value)
    ctx.user_data.pop('admin_key', None)
    await update.message.reply_text(
        f"✅ تنظیمات ذخیره شد.\nکلید: {key}\nمقدار جدید: {value}",
        reply_markup=main_keyboard(update.effective_user.id)
    )

# ---------- تأیید/رد برداشت و ارسال به کانال ----------
async def withdraw_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != ADMIN_ID:
        await q.answer("⛔ فقط ادمین", show_alert=True)
        return
    await q.answer()
    
    action, wid = q.data.split("_")
    wid = int(wid)
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT user_id, amount, status FROM withdrawals WHERE id=?", (wid,))
    row = c.fetchone()
    
    if not row or row[2] != "pending":
        conn.close()
        await q.edit_message_text("این درخواست قبلاً بررسی شده.")
        return
    
    uid, amt, _ = row
    
    if action == "appr":
        u = get_user(uid)
        if u[1] < amt:
            c.execute("UPDATE withdrawals SET status='rejected' WHERE id=?", (wid,))
            conn.commit()
            conn.close()
            await q.edit_message_text("موجودی کاربر کافی نبود، رد شد.")
            return
        
        update_user(uid, balance=u[1] - amt)
        c.execute("UPDATE withdrawals SET status='approved' WHERE id=?", (wid,))
        conn.commit()
        conn.close()
        
        await q.edit_message_text(f"✅ برداشت #{wid} تأیید شد.")
        
        # --- ارسال به کانال لاگ (بدون فرمت‌بندی خاص) ---
        log_ch = get_setting("log_channel")
        if log_ch:
            if not log_ch.startswith("@") and not log_ch.startswith("-"):
                log_ch = "@" + log_ch
                
            try:
                await ctx.bot.send_message(
                    log_ch,
                    f"✅ برداشت تأیید شد\n\n"
                    f"🆔 شماره درخواست: #{wid}\n"
                    f"👤 آیدی کاربر: {uid}\n"
                    f"💰 مبلغ: {amt} افغانی\n"
                    f"💳 شماره والت: *** (مخفی)\n"
                    f"📅 زمان: {time.strftime('%Y-%m-%d %H:%M')}"
                )
            except Exception as e:
                await ctx.bot.send_message(
                    ADMIN_ID, 
                    f"⚠️ خطا در ارسال به کانال لاگ ({log_ch}):\n{e}"
                )
        else:
            await ctx.bot.send_message(
                ADMIN_ID, 
                "⚠️ کانال لاگ تنظیم نشده است. لطفاً از پنل ادمین آن را تنظیم کنید."
            )
                
        try:
            await ctx.bot.send_message(uid, f"✅ برداشت {amt} افغانی تأیید شد.")
        except Exception:
            pass
    else:
        c.execute("UPDATE withdrawals SET status='rejected' WHERE id=?", (wid,))
        conn.commit()
        conn.close()
        await q.edit_message_text(f"❌ برداشت #{wid} رد شد.")
        try:
            await ctx.bot.send_message(uid, f"❌ درخواست برداشت {amt} افغانی رد شد.")
        except Exception:
            pass

# ---------- بررسی خروج از کانال ----------
async def on_my_chat_member(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    cm = update.my_chat_member
    if not cm:
        return
    if cm.new_chat_member.status in ("left", "kicked"):
        try:
            await ctx.bot.send_message(
                cm.from_user.id,
                "⚠️ از کانال خارج شدی! برای ادامه استفاده از ربات دوباره عضو شو و /start بزن."
            )
        except Exception:
            pass

# ---------- اجرا ----------
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    conv_wallet = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^💳 والت$"), wallet)],
        states={WAIT_WALLET: [MessageHandler(filters.TEXT & ~filters.COMMAND, wallet_save)]},
        fallbacks=[],
    )
    conv_withdraw = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^💸 برداشت$"), withdraw)],
        states={
            WAIT_WITHDRAW_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, withdraw_amount)],
            WAIT_WITHDRAW_VOICE: [MessageHandler(filters.VOICE, withdraw_voice)]
        },
        fallbacks=[],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Regex("^⚙️ پنل ادمین$"), admin_panel))
    app.add_handler(MessageHandler(filters.Regex("^💰 بالانس$"), balance))
    app.add_handler(MessageHandler(filters.Regex("^🎁 بونوس$"), bonus))
    app.add_handler(MessageHandler(filters.Regex("^👥 دعوت$"), invite))
    app.add_handler(MessageHandler(filters.Regex("^📋 تسک$"), task))
    
    app.add_handler(conv_wallet)
    app.add_handler(conv_withdraw)
    
    app.add_handler(CallbackQueryHandler(check_join_callback, pattern="^check_join$"))
    app.add_handler(CallbackQueryHandler(task_check_callback, pattern="^check_task$"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^admin_set_"))
    app.add_handler(CallbackQueryHandler(withdraw_callback, pattern="^(appr|rej)_"))
    
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, admin_value_input))
    
    app.add_handler(MessageHandler(filters.StatusUpdate.ALL, on_my_chat_member))

    print("ربات روشن شد...")
    app.run_polling()

if __name__ == "__main__":
    main()
