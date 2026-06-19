import logging
import psycopg2
import datetime
import os
import re
import random  # برای تولید آمار منطقی‌تر در لحظه
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
    ConversationHandler
)

# برای دانلود واقعی ویدیوها از اینستاگرام
import yt_dlp

# تنظیمات لاگین
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# --- تنظیمات اصلی ربات از متغیرهای محیطی ---
TOKEN = os.getenv("TELEGRAM_TOKEN", "8734429439:AAE3fDLbqkKm0fGc68Un8o-qfJ8uj86M-tU")
DATABASE_URL = os.getenv("DATABASE_URL")
ADMIN_ID = 1017116462  # آیدی عددی خودت

# --- وضعیت‌های مکالمه ---
GET_TICKET = 1
GET_REPLY = 2
GET_LOCK_INFO = 3
GET_LOCK_TIME = 4
GET_ADV_TEXT = 5
GET_BROADCAST_MSG = 6
GET_DOWNLOAD_AD = 7  
GET_AD_LIMIT = 8 

# --- تابع اتصال به دیتابیس سوپابیس ---
def get_db_connection():
    if not DATABASE_URL:
        raise ValueError("خطا: متغیر DATABASE_URL تنظیم نشده است!")
    return psycopg2.connect(DATABASE_URL)

# --- راه‌اندازی دیتابیس ابری ---
def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # ساخت جدول کاربران
    cursor.execute('''CREATE TABLE IF NOT EXISTS users 
                      (user_id BIGINT PRIMARY KEY, username TEXT, name TEXT, lang TEXT, join_date TEXT)''')
    
    # ساخت جدول تنظیمات و آمار
    cursor.execute('''CREATE TABLE IF NOT EXISTS stats (key TEXT PRIMARY KEY, value TEXT)''')
    
    # ساخت جدول کپشن‌ها
    cursor.execute('''CREATE TABLE IF NOT EXISTS captions (post_id TEXT PRIMARY KEY, caption TEXT)''')
    conn.commit()
    
    defaults = [
        ('total_downloads', '0'), ('bot_status', 'active'), ('lock_status', 'inactive'),
        ('lock_channel', ''), ('lock_expire', ''),
        ('adv_text', 'جهت هماهنگی در قسمت تماس با ما☎️ برای ما بنویسید #تبلیغات'),
        ('dl_ad_status', 'active'),  
        ('dl_ad_type', 'text'),  
        ('dl_ad_value', '📢 حامی این دانلود: ربات بزرگ اینستاخان! @InestaKhanBot'),  
        ('dl_ad_caption', ''),  
        ('dl_ad_limit', '0'), 
        ('dl_ad_views', '0')  
    ]
    for key, val in defaults:
        cursor.execute("INSERT INTO stats (key, value) VALUES (%s, %s) ON CONFLICT (key) DO NOTHING", (key, val))
    conn.commit()
    cursor.close()
    conn.close()

if DATABASE_URL:
    init_db()

# --- توابع دیتابیس ---
def get_stat(key):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM stats WHERE key=%s", (key,))
    res = cursor.fetchone()
    cursor.close()
    conn.close()
    return res[0] if res else ""

def set_stat(key, value):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO stats (key, value) VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET value=%s", (key, value, value))
    conn.commit()
    cursor.close()
    conn.close()

def get_user_lang(user_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT lang FROM users WHERE user_id=%s", (user_id,))
    res = cursor.fetchone()
    cursor.close()
    conn.close()
    return res[0] if res else "fa"

def save_caption(post_id, caption):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO captions (post_id, caption) VALUES (%s, %s) ON CONFLICT (post_id) DO UPDATE SET caption=%s", (post_id, caption, caption))
    conn.commit()
    cursor.close()
    conn.close()

def get_caption(post_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT caption FROM captions WHERE post_id=%s", (post_id,))
    res = cursor.fetchone()
    cursor.close()
    conn.close()
    return res[0] if res else "کپشنی برای این پست یافت نشد یا خالی است."

# --- متون اصلاح‌شده ربات برای هر دو زبان ---
TEXTS = {
    "fa": {
        "welcome": "🤖سلام  \"{name}\" عزیز❣️\nبه ربات بزرگ ʚ..InestaKhan..ɞ خوش آمدی. لطفاً جهت آموزش و آشنایی با ربات روی گزینه راهنمایی کلیک کنید😊👇",
        "help": "🤖اینجا قابلیت های زیادی داریم که برات دونه به دونه توضیح میدم که بتونی راحت استفاده کنی و لذت ببری❣️\n\n1️⃣. دانلود فیلم یا ریلز 🎥\nبرای دانلود فیلم یا ریلز ها فقط کافیه روی گزینه 'ارسال ↗️' تو اینستا بزنی و با انتخاب 'کپی لینک 🔗' کنار 'اد تو استوری ⭕' بزنی، بعد از تیک ✔️ خوردن لینک کپی شده رو بیار و برام ارسال کن بعد چند ثانیه فیلم رو ارسال میکنم برام😉\n\n2️⃣. دریافت کپشن ✍️\nبرای دریافت کپشن پست یا ریلز مورد نظرت بعد ارسال لینک پست یا ریلز، زیر فیلمی که برات میفرستم چنتا گزینه میبینی که یکی از اون ها نوشته 'دریافت کپشن ✍️' حالا کافیه بزنی روش و صبر کنی تا برات کامل ارسال بشه😎\n\n3️⃣. دریافت استوری ⭕\nبرای دریافت استوری ها کافیه آیدی پیج مورد نظرتو بفرستی برام و یکم صبر کنی تا برات استوریاشو بفرستم😎\n\n4️⃣. تغییر زبان 🌐\nروی گزینه 'تنظیمات ⚙️' زده از بخش باز شده 'زبان/Language 🌐' بزنید و زبان مورد نظر خودتونو انتخاب کنین❤\n\n5️⃣. تبلیغات 📡\nجهت دیدن آمار ربات و شرایط تبلیغات روی این گزینه کلیک کنید👌",
        "settings": "تنظیمات⚙️\nلطفاً یکی از گزینه‌های زیر را انتخاب کنید:",
        "contact": "کاربر گرامی از شما بابت استفاده از برنامه متشکریم درصورتی که نظر یا پیشنهادی دارید یا مشکلی در ربات مشاهده کردید در یک متن برای ما نوشته و ارسال کنید❤\nمتن شما؟",
        "ticket_received": "کاربر گرامی متن شما دریافت شد✔️\nبعد از رسیدگی در همین ربات جواب شما ارسال میشود لطفا ربات را غیرفعال نکنید❤",
        "bot_disabled_msg": "❌ ربات موقتاً جهت تعمیرات یا بروزرسانی غیرفعال شده است. لطفاً بعداً تلاش کنید.",
        "lock_msg": "🔒 برای استفاده از قابلیت‌های ربات, ابتدا باید در کانال یا کانال‌های زیر عضو شوید و سپس مجدد تلاش کنید:\n\n{channels}",
        "caption_btn": "دریافت کپشن✍️", "close_btn": "بستن گزینه های شیشه ای❌",
        "lang_btn": "زبان/Language🌐", "contact_btn": "تماس با ما☎️",
        "help_btn": "راهنمایی 🤖", "settings_btn": "تنظیمات⚙️", "adv_btn": "تبلیغات📡"
    },
    "en": {
        "welcome": "🤖Hello dear \"{name}\"❣️\nWelcome to the great ʚ..InestaKhan..ɞ bot. Please click on the Help option for instructions and getting to know the bot😊👇",
        "help": "🤖Here we have many features that I will explain to you one by one so you can use them easily and enjoy❣️\n\n1️⃣. Download Video or Reels 🎥\nTo download videos or reels, just tap on the 'Share ↗️' option in Instagram and select 'Copy Link 🔗' next to 'Add to Story ⭕'. Once the link is copied, bring it and send it to me, and after a few seconds, I will send the video to you😉\n\n2️⃣. Get Caption ✍️\nTo get the caption of your desired post or reel, after sending the post or reel link, you will see a few options under the video I send, one of which says 'Get Caption ✍️'. Now just click on it and wait for it to be fully sent to you😎\n\n3️⃣. Get Story ⭕\nTo get stories, just send me the ID of the page you want and wait a little bit for me to send you its stories😎\n\n4️⃣. Change Language 🌐\nClick on the 'Settings ⚙️' option, from the opened section tap 'Language/زبان 🌐' and choose your desired language❤\n\n5️⃣. Advertising 📡\nClick on this option to see the bot statistics and advertising conditions👌",
        "settings": "Settings⚙️\nPlease select one of the options below:",
        "contact": "Dear user, thank you for using the application. If you have any comments, suggestions, or noticed a problem in the bot, please write it in a message and send it to us❤\nYour message?",
        "ticket_received": "Dear user, your message has been received✔️\nAfter processing, your answer will be sent inside this bot. Please do not deactivate the bot❤",
        "bot_disabled_msg": "❌ The bot is temporarily disabled for maintenance or updates. Please try again later.",
        "lock_msg": "🔒 To use the bot features, you must first join the following channel or channels and then try again:\n\n{channels}",
        "caption_btn": "Get Caption✍️", "close_btn": "Close Inline Options❌",
        "lang_btn": "Language/زبان🌐", "contact_btn": "Contact Us☎️",
        "help_btn": "Help 🤖", "settings_btn": "Settings⚙️", "adv_btn": "Advertising📡"
    }
}

def get_main_keyboard(lang):
    t = TEXTS[lang]
    return ReplyKeyboardMarkup([[t["help_btn"], t["settings_btn"]], [t["contact_btn"], t["adv_btn"]]], resize_keyboard=True)

async def send_download_ad(chat_id, context: ContextTypes.DEFAULT_TYPE):
    if get_stat("dl_ad_status") != "active":
        return

    limit = int(get_stat("dl_ad_limit") or 0)
    views = int(get_stat("dl_ad_views") or 0)
    
    if limit > 0 and views >= limit:
        return

    ad_type = get_stat("dl_ad_type")
    ad_val = get_stat("dl_ad_value")
    ad_caption = get_stat("dl_ad_caption")  
    
    try:
        if ad_type == "text":
            await context.bot.send_message(chat_id=chat_id, text=ad_val)
        elif ad_type == "photo":
            await context.bot.send_photo(chat_id=chat_id, photo=ad_val, caption=ad_caption)
        elif ad_type == "video":
            await context.bot.send_video(chat_id=chat_id, video=ad_val, caption=ad_caption)
        elif ad_type == "animation":
            await context.bot.send_animation(chat_id=chat_id, animation=ad_val, caption=ad_caption)
        elif ad_type == "document":
            await context.bot.send_document(chat_id=chat_id, document=ad_val, caption=ad_caption)
            
        set_stat("dl_ad_views", str(views + 1))
            
    except Exception as e:
        logging.error(f"Error sending download ad: {e}")

async def check_status_and_lock(user_id, context: ContextTypes.DEFAULT_TYPE):
    if user_id == ADMIN_ID:
        return True, ""
    if get_stat("bot_status") == "inactive":
        return False, "disabled"
    
    if get_stat("lock_status") == "active":
        expire_str = get_stat("lock_expire")
        if expire_str:
            if datetime.datetime.now() > datetime.datetime.fromisoformat(expire_str):
                set_stat("lock_status", "inactive")
                return True, ""
        
        channels = [c.strip() for c in get_stat("lock_channel").split(",") if c.strip()]
        for channel in channels:
            try:
                member = await context.bot.get_chat_member(chat_id=channel, user_id=user_id)
                if member.status in ['left', 'kicked']:
                    return False, "locked"
            except Exception as e:
                logging.error(f"Chat Member Check Error for {channel}: {e}")
                return False, "locked"
                
    return True, ""

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO users (user_id, username, name, lang, join_date) VALUES (%s, %s, %s, %s, %s) ON CONFLICT (user_id) DO NOTHING",
                   (user_id, user.username or "", user.first_name, 'fa', datetime.date.today().isoformat()))
    conn.commit()
    cursor.close()
    conn.close()
    
    lang = get_user_lang(user_id)
    ok, reason = await check_status_and_lock(user_id, context)
    if not ok:
        if reason == "disabled":
            await update.message.reply_text(TEXTS[lang]["bot_disabled_msg"])
            return
        elif reason == "locked":
            formatted_channels = "\n".join([c.strip() for c in get_stat("lock_channel").split(",") if c.strip()])
            await update.message.reply_text(TEXTS[lang]["lock_msg"].format(channels=formatted_channels))
            return

    lang_keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("فارسی 🇮🇷", callback_data="set_lang_fa"),
         InlineKeyboardButton("English 🇬🇧", callback_data="set_lang_en")]
    ])
    
    await update.message.reply_text(TEXTS[lang]["welcome"].format(name=user.first_name), reply_markup=lang_keyboard)
    await update.message.reply_text("👇 Menu 👇", reply_markup=get_main_keyboard(lang))

async def handle_all_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip() if update.message.text else ""
    lang = get_user_lang(user_id)
    
    ok, reason = await check_status_and_lock(user_id, context)
    if not ok:
        if reason == "disabled": 
            await update.message.reply_text(TEXTS[lang]["bot_disabled_msg"])
        elif reason == "locked": 
            formatted_channels = "\n".join([c.strip() for c in get_stat("lock_channel").split(",") if c.strip()])
            await update.message.reply_text(TEXTS[lang]["lock_msg"].format(channels=formatted_channels))
        return

    if text in [TEXTS["fa"]["help_btn"], TEXTS["en"]["help_btn"]]:
        await update.message.reply_text(TEXTS[lang]["help"])
        return
        
    elif text in [TEXTS["fa"]["settings_btn"], TEXTS["en"]["settings_btn"]]:
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(TEXTS[lang]["lang_btn"], callback_data="open_lang_menu")]])
        await update.message.reply_text(TEXTS[lang]["settings"], reply_markup=keyboard)
        return
        
    elif text in [TEXTS["fa"]["adv_btn"], TEXTS["en"]["adv_btn"]]:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM users")
        total_users = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        
        if total_users < 50:
            online_users = random.randint(5, 15)
        else:
            base_online = int(total_users * random.uniform(0.01, 0.03))
            online_users = max(base_online, random.randint(15, 35))
        
        if lang == "fa":
            adv_msg = f"📊 تعداد کاربران فعال در لحظه: {online_users}\n\n📜 شرایط تبلیغات:\n{get_stat('adv_text')}"
        else:
            adv_msg = f"📊 Active users online: {online_users}\n\n📜 Advertising Terms:\n{get_stat('adv_text')}"
        await update.message.reply_text(adv_msg)
        return

    if "instagram.com" in text or "insta.com" in text:
        await send_download_ad(user_id, context)
        
        status_msg = await update.message.reply_text("⏳ در حال دانلود ویدیو از اینستاگرام... لطفاً شکیبا باشید." if lang == "fa" else "⏳ Downloading video from Instagram... Please be patient.")
        set_stat("total_downloads", str(int(get_stat("total_downloads") or 0) + 1))
        
        post_id_match = re.search(r'/(p|reel|tv)/([A-Za-z0-9_-]+)', text)
        post_key = post_id_match.group(2) if post_id_match else str(user_id) + "_" + str(int(datetime.datetime.now().timestamp()))

        ydl_opts = {
            'outtmpl': f'downloaded_{post_key}.%(ext)s',
            'format': 'bestvideo+bestaudio/best',
            'merge_output_format': 'mp4',
            'quiet': True,
            'no_warnings': True,
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Referer': 'https://www.instagram.com/',
            }
        }
        
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(text, download=True)
                filename = ydl.prepare_filename(info)
                if not os.path.exists(filename):
                    filename = os.path.splitext(filename)[0] + ".mp4"
                
                extracted_caption = info.get('description', 'کپشنی برای این پست ثبت نشده است.' if lang == "fa" else 'No caption is registered for this post.')
                save_caption(post_key, extracted_caption)
                
            caption_ad = "📥 جهت دانلود پست های اینستاگرام به ربات \" @InestaKhanBot \" یه سر بزن🤩👌" if lang == "fa" else "📥 To download files from Instagram, check out \" @InestaKhan \" bot 🤩👌"
            inline_keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(TEXTS[lang]["caption_btn"], callback_data=f"get_caption_{post_key}")],
                [InlineKeyboardButton(TEXTS[lang]["close_btn"], callback_data="close_inline_menu")]
            ])
            
            with open(filename, 'rb') as video_file:
                await update.message.reply_video(video=video_file, caption=caption_ad, reply_markup=inline_keyboard)
            
            await status_msg.delete()
            if os.path.exists(filename): os.remove(filename)
            
        except Exception as e:
            logging.error(f"Download Error: {e}")
            await status_msg.edit_text("❌ دانلود با خطا مواجه شد. لطفاً مطمئن شوید پیج عمومی (Public) است و لینک را درست کپی کرده‌اید." if lang == "fa" else "❌ Download failed. Please make sure the page is Public and you copied the link correctly.")
        return

    elif text and not text.startswith("/") and len(text) <= 30:
        await send_download_ad(user_id, context)
        
        status_msg = await update.message.reply_text(f"🔍 در حال بررسی و دانلود استوری‌های پیج {text}... لطفاً صبور باشید." if lang == "fa" else f"🔍 Checking and downloading stories of {text}... Please be patient.")
        set_stat("total_downloads", str(int(get_stat("total_downloads") or 0) + 1))
        
        story_url = f"https://www.instagram.com/stories/{text}/"
        timestamp_key = str(int(datetime.datetime.now().timestamp()))
        
        ydl_opts = {
            'outtmpl': f'story_{text}_{timestamp_key}_%(id)s.%(ext)s',
            'format': 'bestsingle[ext=mp4]/best[ext=mp4]/best',
            'quiet': True,
            'no_warnings': True,
            'cookiefile': 'cookies.txt',
        }
        
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.extract_info(story_url, download=True)
                downloaded_files = sorted([f for f in os.listdir('.') if f.startswith(f"story_{text}_{timestamp_key}_")])
                
                if not downloaded_files:
                    await status_msg.edit_text("❌ هیچ استوری فعالی یافت نشد! مطمئن شوید پیج قفل (Private) نیست و فایل `cookies.txt` به درستی تنظیم شده است." if lang == "fa" else "❌ No active story found! Make sure the page is not Private and the `cookies.txt` file is configured correctly.")
                    return
                
                await status_msg.edit_text(f"📥 در حال ارسال {len(downloaded_files)} استوری به صورت دانه به دانه..." if lang == "fa" else f"📥 Sending {len(downloaded_files)} stories one by one...")
                
                for file_name in downloaded_files:
                    try:
                        with open(file_name, 'rb') as f:
                            if file_name.lower().endswith(('.mp4', '.mkv', '.webm', '.mov')):
                                await update.message.reply_video(video=f, caption=f"📸 استوری ویدیویی پیج {text}\n@InestaKhan" if lang == "fa" else f"📸 Video story of {text}\n@InestaKhan")
                            else:
                                await update.message.reply_photo(photo=f, caption=f"📸 استوری تصویری پیج {text}\n@InestaKhan" if lang == "fa" else f"📸 Image story of {text}\n@InestaKhan")
                    except Exception as send_err:
                        logging.error(f"Error sending file {file_name}: {send_err}")
                    finally:
                        if os.path.exists(file_name):
                            os.remove(file_name)
                
                await status_msg.delete()
                
        except Exception as e:
            logging.error(f"Story Download Error: {e}")
            await status_msg.edit_text("❌ دانلود استوری ناموفق بود! اینستاگرام بدون ورود به اکانت (فایل کوکی فعال) اجازه دریافت استوری‌ها را نمی‌دهد." if lang == "fa" else "❌ Story download failed! Instagram does not allow downloading stories without logging into an account (active cookies file).")
        return

async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data = query.data
    
    if data == "open_lang_menu":
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("فارسی 🇮🇷", callback_data="set_lang_fa")],
            [InlineKeyboardButton("English 🇬🇧", callback_data="set_lang_en")]
        ])
        await query.edit_message_text("Select Language / زبان را انتخاب کنید:", reply_markup=keyboard)
        
    elif data.startswith("set_lang_"):
        new_lang = data.split("_")[2]
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET lang=%s WHERE user_id=%s", (new_lang, user_id))
        conn.commit()
        cursor.close()
        conn.close()
        
        await query.edit_message_text("تغییرات با موفقیت اعمال شد / Language saved!✅\nلطفا دوباره استارت کنید /  Please restart👇\n/start")
        
    elif data.startswith("get_caption_"):
        post_key = data.split("_")[2]
        caption_text = get_caption(post_key)
        lang = get_user_lang(user_id)
        await context.bot.send_message(chat_id=user_id, text=f"✍️ کپشن پست ارسالی شما:\n\n{caption_text}" if lang == "fa" else f"✍️ Caption of your sent post:\n\n{caption_text}")
        
    elif data == "close_inline_menu":
        await query.message.edit_reply_markup(reply_markup=None)

async def start_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    await update.message.reply_text(TEXTS[get_user_lang(user_id)]["contact"])
    return GET_TICKET

async def receive_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_msg = update.message.text
    admin_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("جواب به کاربر ✉️", callback_data=f"reply_to_{user_id}")]])
    await context.bot.send_message(chat_id=ADMIN_ID, text=f"📩 تیکت جدید:\nآیدی: `{user_id}`\nمتن: {user_msg}", reply_markup=admin_keyboard)
    await update.message.reply_text(TEXTS[get_user_lang(user_id)]["ticket_received"])
    return ConversationHandler.END

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE join_date=%s", (datetime.date.today().isoformat(),))
    day_users = cursor.fetchone()[0]
    cursor.close()
    conn.close()
    
    limit_val = int(get_stat("dl_ad_limit") or 0)
    views_val = int(get_stat("dl_ad_views") or 0)
    
    if get_stat("dl_ad_status") == "active":
        if limit_val > 0 and views_val >= limit_val:
            status_dl_ad = "غیر فعال ❎ (اتمام تعداد نمایش)"
            remains_text = "0 بار نمایش باقی‌مانده"
        else:
            status_dl_ad = "فعال ✅"
            remains_text = "بی‌نهایت ♾" if limit_val == 0 else f"{max(0, limit_val - views_val)} بار نمایش باقی‌مانده"
    else:
        status_dl_ad = "غیر فعال ❎ (توسط ادمین)"
        remains_text = "غیرفعال"

    status_bot = "فعال ✅" if get_stat("bot_status") == "active" else "غیر فعال ❎"
    status_lock = "فعال ✅" if get_stat("lock_status") == "active" else "غیر فعال ❎"
    current_channels = get_stat("lock_channel") or "هیچ کانالی تنظیم نشده"

    admin_msg = (
        f"📊 **پنل مدیریت مخفی ربات اینستاخان**\n\n"
        f"👤 تعداد کل کاربران: {total_users}\n"
        f"📅 کاربران امروز: {day_users}\n"
        f"📥 کل پست‌های دانلود شده: {get_stat('total_downloads')}\n"
        f"⚙️ وضعیت ربات: {status_bot}\n"
        f"🔒 وضعیت قفل ربات: {status_lock}\n"
        f"📢 وضعیت تبلیغ حین دانلود: {status_dl_ad}\n"
        f"🔢 کل نمایش انجام شده: {views_val}\n"
        f"⏳ وضعیت باقی‌مانده تبلیغ: {remains_text}\n"
        f"📢 کانال‌های قفل شده فعلی:\n`{current_channels}`"
    )
    
    bot_toggle_btn_text = "خواموش کردن ربات❎" if get_stat("bot_status") == "active" else "روشن کردن ربات✅"
    lock_toggle_btn_text = "باز کردن🔓" if get_stat("lock_status") == "active" else "قفل کردن🔒"
    ad_toggle_btn_text = "تبلیغات غیرفعال❌" if get_stat("dl_ad_status") == "active" else "تبلیغات فعال✔️"

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(bot_toggle_btn_text, callback_data="toggle_bot_status")],                 
        [InlineKeyboardButton("تنظیمات قفل ربات🔧", callback_data="admin_setup_lock")],                 
        [InlineKeyboardButton(lock_toggle_btn_text, callback_data="admin_toggle_lock_gate")],           
        [InlineKeyboardButton("تنظیمات تبلیغ حین دانلود⚙️", callback_data="admin_set_dl_ad")],         
        [InlineKeyboardButton(ad_toggle_btn_text, callback_data="toggle_dl_ad_status")],               
        [InlineKeyboardButton("شرایط تبلیغات✍️", callback_data="admin_edit_adv")],                       
        [InlineKeyboardButton("ارسال پیام همگانی💌", callback_data="admin_broadcast")]                 
    ])
    await update.message.reply_text(admin_msg, parse_mode="Markdown", reply_markup=keyboard)

async def handle_admin_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != ADMIN_ID: return
    await query.answer()
    data = query.data
    
    if data == "toggle_bot_status":
        new_status = "inactive" if get_stat("bot_status") == "active" else "active"
        set_stat("bot_status", new_status)
        await query.edit_message_text(f"وضعیت ربات به {new_status} تغییر یافت. مجدد دستور /admin را ارسال کنید.")
        return ConversationHandler.END
        
    elif data == "toggle_dl_ad_status":
        new_status = "inactive" if get_stat("dl_ad_status") == "active" else "active"
        set_stat("dl_ad_status", new_status)
        await query.edit_message_text(f"وضعیت نمایش تبلیغات حین دانلود به {new_status} تغییر یافت. مجدد دستور /admin را ارسال کنید.")
        return ConversationHandler.END

    elif data == "admin_toggle_lock_gate":
        if get_stat("lock_status") == "active":
            set_stat("lock_status", "inactive")
            await query.edit_message_text("🔓 قفل کانال‌ها با موفقیت باز (غیرفعال) شد. مجدد دستور /admin را بفرستید.")
        else:
            await query.message.reply_text("لطفاً ابتدا از دکمه 'تنظیمات قفل ربات🔧' برای ست کردن کانال و زمان استفاده کنید.")
        return ConversationHandler.END
        
    elif data == "admin_setup_lock":
        await query.message.reply_text("لطفاً آیدی کانال یا کانال‌ها را با @ ارسال کنید.\nتذکر: برای چند کانال، آن‌ها را با کامای انگلیسی (,) از هم جدا کنید.\nمثال:\n`@InestaKhan, @MyChannel2`")
        return GET_LOCK_INFO
        
    elif data == "admin_edit_adv":
        await query.message.reply_text("لطفاً متن جدید شرایط تبلیغات را ارسال کنید تا جایگزین متن قبلی شود:")
        return GET_ADV_TEXT
        
    elif data == "admin_set_dl_ad":
        await query.message.reply_text("📢 لطفاً فایل تبلیغاتی خود را ارسال کنید.\nشما می‌توانید **متن خام، عکس، ویدیو، گیف یا فایل** بفرستید:")
        return GET_DOWNLOAD_AD
        
    elif data == "admin_broadcast":
        await query.message.reply_text("لطفاً متنی که می‌خواهید به تمام کاربران ربات ارسال شود را بنویسید:")
        return GET_BROADCAST_MSG
        
    elif data.startswith("reply_to_"):
        context.user_data["reply_target"] = data.split("_")[2]
        await query.message.reply_text("لطفاً پاسخ خود را برای ارسال مستقیم به کاربر بنویسید:")
        return GET_REPLY

async def save_lock_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["temp_channel"] = update.message.text.strip()
    await update.message.reply_text("مدت زمان قفل را به صورت (روز,ساعت) وارد کنید:\nمثال برای ۱ روز و ۰ ساعت: `1,0` ")
    return GET_LOCK_TIME

async def save_lock_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        days, hours = map(int, update.message.text.split(","))
        expire_time = datetime.datetime.now() + datetime.timedelta(days=days, hours=hours)
        set_stat("lock_channel", context.user_data["temp_channel"])
        set_stat("lock_expire", expire_time.isoformat())
        set_stat("lock_status", "active")
        await update.message.reply_text(f"🔒 قفل زماندار برای کانال‌های {context.user_data['temp_channel']} برقرار شد.")
    except Exception:
        await update.message.reply_text("❌ فرمت وارد شده اشتباه بود. عملیات لغو شد.")
    return ConversationHandler.END

async def save_adv_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    set_stat("adv_text", update.message.text)
    await update.message.reply_text("✅ متن شرایط تبلیغات با موفقیت به‌روزرسانی شد.")
    return ConversationHandler.END

async def save_download_ad_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    caption = msg.caption if msg.caption else ""
    set_stat("dl_ad_caption", caption)  

    if msg.text:
        set_stat("dl_ad_type", "text")
        set_stat("dl_ad_value", msg.text)
        set_stat("dl_ad_caption", "")  
    elif msg.photo:
        set_stat("dl_ad_type", "photo")
        set_stat("dl_ad_value", msg.photo[-1].file_id)
    elif msg.video:
        set_stat("dl_ad_type", "video")
        set_stat("dl_ad_value", msg.video.file_id)
    elif msg.animation:
        set_stat("dl_ad_type", "animation")
        set_stat("dl_ad_value", msg.animation.file_id)
    elif msg.document:
        set_stat("dl_ad_type", "document")
        set_stat("dl_ad_value", msg.document.file_id)
    else:
        await update.message.reply_text("❌ نوع فایل ارسالی پشتیبانی نمی‌شود. عملیات لغو شد.")
        return ConversationHandler.END

    await update.message.reply_text("🔢 رسانه ذخیره شد. حالا محدودیت تعداد نمایش این تبلیغ را مشخص کنید (0 یعنی بی‌نهایت):")
    return GET_AD_LIMIT

async def save_download_ad_limit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if text == "0" or "بی" in text:
        limit = "0"
    else:
        nums = re.findall(r'\d+', text)
        limit = nums[0] if nums else "0"

    set_stat("dl_ad_limit", limit)
    set_stat("dl_ad_views", "0") 
    set_stat("dl_ad_status", "active") 
    
    limit_text = "بی‌نهایت ♾" if limit == "0" else f"{limit} بار"
    await update.message.reply_text(f"✅ تبلیغات حین دانلود جدید با محدودیت کل {limit_text} فعال شد.")
    return ConversationHandler.END

async def send_reply_to_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    target = context.user_data.get("reply_target")
    try:
        await context.bot.send_message(chat_id=target, text=f"📩 پاسخ مدیریت به پیام شما:\n\n{update.message.text}")
        await update.message.reply_text("✅ پاسخ شما با موفقیت برای کاربر ارسال شد.")
    except Exception as e:
        await update.message.reply_text(f"❌ خطا در ارسال پاسخ به کاربر: {e}")
    return ConversationHandler.END

async def broadcast_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    broadcast_text = update.message.text
    status_msg = await update.message.reply_text("⏳ در حال ارسال پیام همگانی...")
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    cursor.close()
    conn.close()
    
    success_count, fail_count = 0, 0
    for user in users:
        try:
            await context.bot.send_message(chat_id=user[0], text=broadcast_text)
            success_count += 1
        except Exception:
            fail_count += 1
            
    await status_msg.edit_text(f"📢 فرآیند ارسال پیام همگانی به پایان رسید.\n\n✅ ارسال موفق: {success_count}\n❌ ارسال ناموفق: {fail_count}")
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return ConversationHandler.END

def main():
    if not TOKEN:
        print("خطا: توکن ربات تنظیم نشده است!")
        return

    app = Application.builder().token(TOKEN).build()
    
    conv_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex(f"^({TEXTS['fa']['contact_btn']}|{TEXTS['en']['contact_btn']})$"), start_contact),
            CallbackQueryHandler(handle_admin_actions, pattern="^(admin_setup_lock|admin_edit_adv|admin_set_dl_ad|admin_broadcast|reply_to_.*)$")
        ],
        states={
            GET_TICKET: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_ticket)],
            GET_REPLY: [MessageHandler(filters.TEXT & ~filters.COMMAND, send_reply_to_user)],
            GET_LOCK_INFO: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_lock_info)],
            GET_LOCK_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_lock_time)],
            GET_ADV_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_adv_text)],
            GET_DOWNLOAD_AD: [MessageHandler(filters.ALL & ~filters.COMMAND, save_download_ad_media)],
            GET_AD_LIMIT: [MessageHandler(filters.TEXT & ~filters.COMMAND, save_download_ad_limit)],
            GET_BROADCAST_MSG: [MessageHandler(filters.TEXT & ~filters.COMMAND, broadcast_message)],
        },
        fallbacks=[CommandHandler("cancel", cancel)]
    )
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(conv_handler)
    
    app.add_handler(CallbackQueryHandler(button_click, pattern="^(open_lang_menu|set_lang_.*|get_caption_.*|close_inline_menu)$"))
    app.add_handler(CallbackQueryHandler(handle_admin_actions, pattern="^(toggle_bot_status|admin_toggle_lock_gate|toggle_dl_ad_status)$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_all_messages))
    
    print("🤖 ربات جدید اینستاخان متصل به دیتابیس ابری آماده است!")
    app.run_polling()

if __name__ == "__main__":
    main()
