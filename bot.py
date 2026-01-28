import os
import logging
import json
import random
import string
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler, ContextTypes

# ==================== সেটিংস ====================
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("❌ BOT_TOKEN environment variable not set!")

ADMIN_ID = 1858324638
VIDEO_CHANNEL_ID = -1003872857468
CHANNEL_USERNAME = "@Cinaflixsteem"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==================== ডাটাবেজ ====================
class VideoDB:
    def __init__(self):
        self.file = "videos.json"
        self.data = self.load()
    
    def load(self):
        try:
            with open(self.file, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return {"videos": {}, "downloads": {}}
    
    def save(self):
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
    
    def add_video(self, shortcode, message_id, title=""):
        if shortcode in self.data["videos"]:
            return False
        
        self.data["videos"][shortcode] = {
            "message_id": message_id,
            "title": title or "Video",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M")
        }
        self.save()
        return True
    
    def get_video(self, shortcode):
        return self.data["videos"].get(shortcode)
    
    def get_download(self, shortcode):
        return self.data["downloads"].get(shortcode)

db = VideoDB()

# ==================== হেল্পার ফাংশন ====================
def generate_code():
    """৬ ডিজিটের র‍্যান্ডম কোড"""
    chars = string.ascii_uppercase + string.digits
    return ''.join(random.choices(chars, k=6))

async def check_user_subscribed(user_id, bot):
    """ইউজার চ্যানেলে জয়েন করেছে কিনা"""
    try:
        # চ্যানেল ID ব্যবহার করা হচ্ছে (সবচেয়ে নির্ভরযোগ্য)
        member = await bot.get_chat_member(VIDEO_CHANNEL_ID, user_id)
        return member.status not in ["left", "kicked"]
    except Exception as e:
        logger.error(f"Subscription check error: {e}")
        return False

# ==================== বট কমান্ড ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    
    if context.args:
        code = context.args[0]
        await handle_code(update, context, code)
    else:
        await update.message.reply_text(
            f"👋 Welcome {user.first_name}!\n\n"
            "🎬 *Cineflix Universe Pro*\n\n"
            "Use Mini App to browse videos:\n"
            "👉 https://cinaflix-streaming.vercel.app\n\n"
            f"📢 Channel: {CHANNEL_USERNAME}",
            parse_mode="Markdown"
        )

async def handle_code(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str):
    user = update.effective_user
    
    # চ্যানেল চেক
    if not await check_user_subscribed(user.id, context.bot):
        await ask_join_channel(update, context, code)
        return
    
    await process_code(update, context, code)

async def ask_join_channel(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str):
    keyboard = [
        [InlineKeyboardButton("✅ Join Channel", url=f"https://t.me/{CHANNEL_USERNAME[1:]}")],
        [InlineKeyboardButton("🔍 I Have Joined", callback_data=f"check_{code}")]
    ]
    
    await update.message.reply_text(
        "🔒 **Content Locked!**\n\n"
        f"Join {CHANNEL_USERNAME} to unlock content.\n"
        "After joining, click below:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def process_code(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str):
    # v_ বা d_ চেক
    if code.startswith("v_"):
        video = db.get_video(code)
        if not video:
            await update.message.reply_text("❌ Video not found!")
            return
        
        try:
            await context.bot.copy_message(
                chat_id=update.effective_user.id,
                from_chat_id=VIDEO_CHANNEL_ID,
                message_id=video["message_id"],
                caption=f"🎬 {video['title']}"
            )
        except Exception as e:
            await update.message.reply_text("❌ Failed to send video!")
    
    elif code.startswith("d_"):
        download = db.get_download(code)
        if not download:
            await update.message.reply_text("❌ Download not found!")
            return
        
        await update.message.reply_text(
            f"📥 **Download**\n\n"
            f"📝 {download['title']}\n"
            f"🔗 {download['link']}"
        )
    
    else:
        await update.message.reply_text("❌ Invalid code format!")

# ==================== চ্যানেল হ্যান্ডলার ====================
async def channel_video_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.channel_post
    
    if not (msg.video or msg.document):
        return
    
    # কোড তৈরি
    code = f"v_{generate_code()}"
    
    # ডাটাবেজে সেভ
    db.add_video(code, msg.message_id, msg.caption)
    
    # এডমিনকে জানান
    try:
        await context.bot.send_message(
            ADMIN_ID,
            f"🎬 **New Video!**\n\n"
            f"📝: {msg.caption or 'No Title'}\n"
            f"🔤 Code: `{code}`\n\n"
            f"📋 Add to Google Sheet: `{code}`",
            parse_mode="Markdown"
        )
    except:
        pass

# ==================== ক্যালব্যাক হ্যান্ডলার ====================
async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    
    if data.startswith("check_"):
        code = data.replace("check_", "")
        
        if not await check_user_subscribed(query.from_user.id, context.bot):
            await query.answer("❌ Not joined channel!", show_alert=True)
            return
        
        await query.edit_message_text("✅ Sending...")
        await process_code_from_callback(query, context, code)

async def process_code_from_callback(query, context, code):
    if code.startswith("v_"):
        video = db.get_video(code)
        if not video:
            await query.edit_message_text("❌ Video not found!")
            return
        
        try:
            await context.bot.copy_message(
                chat_id=query.from_user.id,
                from_chat_id=VIDEO_CHANNEL_ID,
                message_id=video["message_id"]
            )
        except:
            await query.edit_message_text("❌ Failed to send video!")
    
    elif code.startswith("d_"):
        download = db.get_download(code)
        if not download:
            await query.edit_message_text("❌ Download not found!")
            return
        
        await query.edit_message_text(
            f"📥 **Download**\n\n"
            f"📝 {download['title']}\n"
            f"🔗 {download['link']}"
        )

# ==================== এডমিন কমান্ড ====================
async def admin_add_download(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    
    if not context.args or len(context.args) < 2:
        await update.message.reply_text("❌ Format: /add <link> <title>")
        return
    
    link = context.args[0]
    title = " ".join(context.args[1:])
    
    # কোড তৈরি
    code = f"d_{generate_code()}"
    
    # ডাটাবেজে সেভ
    if "downloads" not in db.data:
        db.data["downloads"] = {}
    
    db.data["downloads"][code] = {
        "link": link,
        "title": title,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    db.save()
    
    await update.message.reply_text(
        f"✅ **Download Added!**\n\n"
        f"📝 Title: {title}\n"
        f"🔤 Code: `{code}`\n\n"
        f"📋 Add to Google Sheet: `{code}`",
        parse_mode="Markdown"
    )

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    
    videos_count = len(db.data.get("videos", {}))
    downloads_count = len(db.data.get("downloads", {}))
    
    await update.message.reply_text(
        f"📊 **Bot Status**\n\n"
        f"🎬 Videos: {videos_count}\n"
        f"📥 Downloads: {downloads_count}\n"
        f"📢 Channel: {CHANNEL_USERNAME}\n"
        f"🤖 Bot: @Cinaflix_Streembot",
        parse_mode="Markdown"
    )

# ==================== মেইন ফাংশন ====================
def main():
    app = Application.builder().token(BOT_TOKEN).build()
    
    # হ্যান্ডলার যোগ
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("add", admin_add_download))
    app.add_handler(CommandHandler("stats", admin_stats))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.ChatType.CHANNEL, channel_video_handler))
    
    print("🤖 Cineflix Bot Started!")
    print(f"📢 Channel: {CHANNEL_USERNAME}")
    print("✅ Bot is ready!")
    
    app.run_polling()

if __name__ == "__main__":
    main()
