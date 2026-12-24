import os
import sqlite3
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(
    os.getenv("ADMIN_ID")
    or os.getenv("ADMIN_IDS")
    or "9133240179"
)

STORE_NAME = "Movika.ai12"
CARD_INFO = "6219861975303164"

db = sqlite3.connect("store.db", check_same_thread=False)

db.execute("""
CREATE TABLE IF NOT EXISTS products (
 id INTEGER PRIMARY KEY,
 name TEXT,
 price INTEGER
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS orders (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER,
 product TEXT,
 price INTEGER,
 status TEXT DEFAULT 'در انتظار پرداخت'
)
""")

products = [
    (1, "تست ۲ روزه", 190000),
    (2, "اشتراک ۱۰ روزه", 490000),
    (3, "اشتراک ۳۰ روزه", 890000),
    (4, "دسترسی دائمی", 2890000)
]

for product in products:
    db.execute(
        "INSERT OR IGNORE INTO products VALUES (?, ?, ?)",
        product
    )

db.commit()


def is_admin(update):
    return update.effective_user.id == ADMIN_ID


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍 مشاهده محصولات", callback_data="shop")]
    ]
    if is_admin(update):
        keyboard.append([
            InlineKeyboardButton("⚙️ پنل مدیریت", callback_data="admin")
        ])

    await update.message.reply_text(
        f"به فروشگاه {STORE_NAME} خوش آمدید!",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def shop(update, context):
    query = update.callback_query
    await query.answer()

    items = db.execute(
        "SELECT id, name, price FROM products"
    ).fetchall()

    for p in items:
        keyboard = [[
            InlineKeyboardButton(
                "🛒 ثبت سفارش",
                callback_data=f"buy_{p[0]}"
            )
        ]]

        await query.message.reply_text(
            f"📦 {p[1]}\n💰 قیمت: {p[2]:,} تومان",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )


async def buy(update, context):
    query = update.callback_query
    await query.answer()

    product_id = int(query.data.split("_")[1])

    p = db.execute(
        "SELECT name, price FROM products WHERE id=?",
        (product_id,)
    ).fetchone()

    if not p:
        await query.message.reply_text("محصول پیدا نشد.")
        return

    cursor = db.execute(
        "INSERT INTO orders (user_id, product, price) VALUES (?, ?, ?)",
        (query.from_user.id, p[0], p[1])
    )
    db.commit()

    order_id = cursor.lastrowid

    await query.message.reply_text(
        f"سفارش شماره {order_id} ثبت شد.\n\n"
        f"محصول: {p[0]}\n"
        f"مبلغ: {p[1]:,} تومان\n\n"
        f"اطلاعات پرداخت:\n{CARD_INFO}\n\n"
        "پس از پرداخت، تصویر رسید را ارسال کن."
    )


async def receipt(update, context):
    if not update.message.photo:
        return

    order = db.execute(
        """SELECT id, product, price FROM orders
        WHERE user_id=? AND status='در انتظار پرداخت'
        ORDER BY id DESC LIMIT 1""",
        (update.effective_user.id,)
    ).fetchone()

    if not order:
        await update.message.reply_text("سفارش در انتظار پرداختی پیدا نشد.")
        return

    await context.bot.send_photo(
        chat_id=ADMIN_ID,
        photo=update.message.photo[-1].file_id,
        caption=(
            f"رسید سفارش شماره {order[0]}\n"
            f"محصول: {order[1]}\n"
            f"مبلغ: {order[2]:,} تومان\n"
            f"شناسه مشتری: {update.effective_user.id}\n"
            f"برای تأیید: /approve {order[0]}"
        ),
    
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ تأیید پرداخت", callback_data=f"approve_{order[0]}"),
                InlineKeyboardButton("❌ رد پرداخت", callback_data=f"reject_{order[0]}")
            ]]))

    await update.message.reply_text("رسید برای مدیر ارسال شد.")


async def admin_panel(update, context):
    if not is_admin(update):
        await update.message.reply_text("دسترسی ندارید.")
        return

    await update.message.reply_text(
        "پنل مدیریت\n\n"
        "/prices نمایش محصولات و قیمت‌ها\n"
        "/setprice شناسه محصول قیمت جدید\n"
        "/approve شناسه سفارش"
    )


async def prices(update, context):
    if not is_admin(update):
        return

    items = db.execute(
        "SELECT id, name, price FROM products"
    ).fetchall()

    text = "محصولات:\n\n"
    for p in items:
        text += f"{p[0]} - {p[1]} : {p[2]:,} تومان\n"

    await update.message.reply_text(text)


async def setprice(update, context):
    if not is_admin(update):
        return

    try:
        product_id = int(context.args[0])
        price = int(context.args[1])

        if price <= 0:
            raise ValueError

        result = db.execute(
            "UPDATE products SET price=? WHERE id=?",
            (price, product_id)
        )

        if result.rowcount == 0:
            await update.message.reply_text("شناسه محصول نامعتبر است.")
        else:
            db.commit()
            await update.message.reply_text("قیمت با موفقیت تغییر کرد.")

    except (ValueError, IndexError):
        await update.message.reply_text(
            "فرمت صحیح:\n/setprice 1 250000"
        )


async def approve(update, context):
    if not is_admin(update):
        return

    try:
        order_id = int(context.args[0])
    except (ValueError, IndexError):
        await update.message.reply_text(
            "فرمت صحیح:\n/approve شناسه سفارش"
        )
        return

    order = db.execute(
        "SELECT user_id, status FROM orders WHERE id=?",
        (order_id,)
    ).fetchone()

    if not order:
        await update.message.reply_text("سفارش پیدا نشد.")
        return

    if order[1] != "در انتظار پرداخت":
        await update.message.reply_text(
            "این سفارش قبلاً بررسی شده است."
        )
        return

    db.execute(
        "UPDATE orders SET status='تأیید شده' WHERE id=?",
        (order_id,)
    )
    db.commit()

    await context.bot.send_message(
        order[0],
        f"پرداخت سفارش {order_id} تأیید شد. ممنون از خرید شما!"
    )

    await update.message.reply_text("سفارش تأیید شد.")



async def payment_decision(update, context):
    query = update.callback_query
    await query.answer()

    if query.from_user.id != ADMIN_ID:
        await query.message.reply_text("دسترسی ندارید.")
        return

    action, order_id = query.data.split("_")
    order_id = int(order_id)

    order = db.execute(
        "SELECT user_id, status FROM orders WHERE id=?",
        (order_id,)
    ).fetchone()

    if not order or order[1] != "در انتظار پرداخت":
        await query.message.reply_text("این سفارش پیدا نشد یا قبلاً بررسی شده.")
        return

    if action == "approve":
        status = "تأیید شده"
        message = "پرداخت سفارش شما تأیید شد."
    else:
        status = "رد شده"
        message = "پرداخت سفارش شما تأیید نشد."

    db.execute(
        "UPDATE orders SET status=? WHERE id=?",
        (status, order_id)
    )
    db.commit()

    await context.bot.send_message(order[0], message)
    await query.edit_message_caption(
    caption=query.message.caption + f"\n\nوضعیت: {status}"
)
    await query.message.reply_text("وضعیت سفارش به‌روزرسانی شد.")
async def myid(update, context):
    await update.message.reply_text(
        f"شناسه عددی شما: {update.effective_user.id}"
    )


def main():
    if not TOKEN:
        raise ValueError("توکن تنظیم نشده است.")

    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CommandHandler("prices", prices))
    app.add_handler(CommandHandler("setprice", setprice))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CommandHandler("myid", myid))

    app.add_handler(CallbackQueryHandler(shop, pattern="^shop$"))
    app.add_handler(CallbackQueryHandler(admin_panel, pattern="^admin$"))
    app.add_handler(CallbackQueryHandler(buy, pattern="^buy_"))
    app.add_handler(
    CallbackQueryHandler(payment_decision, pattern="^(approve|reject)_")
)
    app.add_handler(
        MessageHandler(filters.PHOTO, receipt)
    )

    print(f"{STORE_NAME} اجرا شد!")
    app.run_polling()


if __name__ == "__main__":
    main()
