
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

# شماره کارت خودت را اینجا وارد کن؛ آن را در مخزن عمومی گیت‌هاب منتشر نکن.
CARD_INFO = "شماره کارت را اینجا وارد کن"

db = sqlite3.connect("store.db", check_same_thread=False)

# جدول محصولات
db.execute("""
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    name TEXT,
    price INTEGER
)
""")

# جدول سفارش‌ها
db.execute("""
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    product TEXT,
    price INTEGER,
    status TEXT DEFAULT 'در انتظار پرداخت'
)
""")

# جدول اشتراک‌ها
db.execute("""
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    product TEXT,
    start_date TEXT,
    end_date TEXT,
    status TEXT DEFAULT 'فعال',
    order_id INTEGER
)
""")

# اگر جدول قبلاً ساخته شده باشد، ستون order_id را اضافه می‌کند.
columns = [
    row[1] for row in db.execute(
        "PRAGMA table_info(subscriptions)"
    ).fetchall()
]

if "order_id" not in columns:
    db.execute("ALTER TABLE subscriptions ADD COLUMN order_id INTEGER")

# جلوگیری از فعال‌شدن دوباره یک سفارش
db.execute("""
CREATE UNIQUE INDEX IF NOT EXISTS unique_subscription_order
ON subscriptions(order_id)
WHERE order_id IS NOT NULL
""")

# محصولات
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


def now():
    return datetime.now()


def is_admin(update):
    return (
        update.effective_user is not None
        and update.effective_user.id == ADMIN_ID
    )


def get_duration(product):
    if "دائمی" in product:
        return None
    if "۲ روزه" in product:
        return 2
    if "۱۰ روزه" in product:
        return 10
    if "۳۰ روزه" in product:
        return 30
    return None


def activate_subscription(order_id, user_id, product):
    # اگر این سفارش قبلاً اشتراک گرفته باشد، دوباره فعال نکن.
    existing = db.execute(
        "SELECT id FROM subscriptions WHERE order_id=?",
        (order_id,)
    ).fetchone()

    if existing:
        return

    current = now()
    duration = get_duration(product)

    # بررسی اشتراک قبلی کاربر
    previous = db.execute("""
        SELECT end_date, status
        FROM subscriptions
        WHERE user_id=? AND status='فعال'
        ORDER BY id DESC LIMIT 1
    """, (user_id,)).fetchone()

    start_date = current

    if previous:
        if previous[0] is None:
            # اشتراک دائمی قبلی
            db.execute("""
                INSERT INTO subscriptions
                (user_id, product, start_date, end_date, status, order_id)
                VALUES (?, ?, ?, NULL, 'فعال', ?)
            """, (
                user_id, product,
                current.isoformat(timespec="seconds"),
                order_id
            ))
            db.commit()
            return

        previous_end = datetime.fromisoformat(previous[0])

        if previous_end > current:
            start_date = previous_end

    if duration is None:
        end_date = None
    else:
        end_date = start_date + timedelta(days=duration)

    db.execute("""
        INSERT INTO subscriptions
        (user_id, product, start_date, end_date, status, order_id)
        VALUES (?, ?, ?, ?, 'فعال', ?)
    """, (
        user_id,
        product,
        start_date.isoformat(timespec="seconds"),
        end_date.isoformat(timespec="seconds") if end_date else None,
        order_id
    ))

    db.commit()


async def show_subscription(update, context):
    user_id = update.effective_user.id

    subscription = db.execute("""
        SELECT product, start_date, end_date, status
        FROM subscriptions
        WHERE user_id=?
        ORDER BY id DESC LIMIT 1
    """, (user_id,)).fetchone()

    if not subscription:
        message = "📅 هنوز اشتراک فعالی ندارید."
    else:
        product, start_date, end_date, status = subscription
        current = now()

        start = datetime.fromisoformat(start_date)

        if end_date is None:
            message = (
                "📅 وضعیت اشتراک شما\n\n"
                f"📦 نام اشتراک: {product}\n"
                f"🟢 وضعیت: فعال\n"
                f"📆 تاریخ شروع: {start.strftime('%Y/%m/%d %H:%M')}\n"
                "♾ مدت اشتراک: دائمی"
            )
        else:
            end = datetime.fromisoformat(end_date)

            if end > current and status == "فعال":
                remaining = end - current
                days = remaining.days
                hours = remaining.seconds // 3600

                state = "🟢 فعال"
                remaining_text = f"{days} روز و {hours} ساعت"
            else:
                state = "🔴 منقضی شده"
                remaining_text = "پایان یافته"

            message = (
                "📅 وضعیت اشتراک شما\n\n"
                f"📦 نام اشتراک: {product}\n"
                f"📌 وضعیت: {state}\n"
                f"📆 تاریخ شروع: {start.strftime('%Y/%m/%d %H:%M')}\n"
                f"📆 تاریخ پایان: {end.strftime('%Y/%m/%d %H:%M')}\n"
                f"⏳ زمان باقی‌مانده: {remaining_text}"
            )

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(message)
    else:
        await update.message.reply_text(message)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍 مشاهده محصولات", callback_data="shop")],
        [InlineKeyboardButton("📅 وضعیت اشتراک", callback_data="subscription")]
    ]

    if is_admin(update):
        keyboard.append([
            InlineKeyboardButton("⚙️ پنل مدیریت", callback_data="admin")
        ])

    await update.message.reply_text(
        f"به فروشگاه {STORE_NAME} خوش آمدید!\n\n"
        "از منوی زیر گزینه موردنظرت را انتخاب کن:",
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

    product = db.execute(
        "SELECT name, price FROM products WHERE id=?",
        (product_id,)
    ).fetchone()

    if not product:
        await query.message.reply_text("محصول پیدا نشد.")
        return

    cursor = db.execute(
        """
        INSERT INTO orders (user_id, product, price)
        VALUES (?, ?, ?)
        """,
        (query.from_user.id, product[0], product[1])
    )
    db.commit()

    order_id = cursor.lastrowid

    await query.message.reply_text(
        f"✅ سفارش شماره {order_id} ثبت شد.\n\n"
        f"📦 محصول: {product[0]}\n"
        f"💰 مبلغ: {product[1]:,} تومان\n\n"
        f"💳 اطلاعات پرداخت:\n{CARD_INFO}\n\n"
        "پس از پرداخت، تصویر رسید را ارسال کن."
    )


async def receipt(update, context):
    if not update.message.photo:
        return

    order = db.execute("""
        SELECT id, product, price
        FROM orders
        WHERE user_id=? AND status='در انتظار پرداخت'
        ORDER BY id DESC LIMIT 1
    """, (update.effective_user.id,)).fetchone()

    if not order:
        await update.message.reply_text(
            "سفارش در انتظار پرداختی پیدا نشد."
        )
        return

    await context.bot.send_photo(
        chat_id=ADMIN_ID,
        photo=update.message.photo[-1].file_id,
        caption=(
            f"رسید سفارش شماره {order[0]}\n"
            f"محصول: {order[1]}\n"
            f"مبلغ: {order[2]:,} تومان\n"
            f"شناسه مشتری: {update.effective_user.id}"
        ),
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "✅ تأیید پرداخت",
                callback_data=f"approve_{order[0]}"
            ),
            InlineKeyboardButton(
                "❌ رد پرداخت",
                callback_data=f"reject_{order[0]}"
            )
        ]])
    )

    await update.message.reply_text("رسید برای مدیر ارسال شد.")


async def admin_panel(update, context):
    if not is_admin(update):
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.message.reply_text("دسترسی ندارید.")
        else:
            await update.message.reply_text("دسترسی ندارید.")
        return

    message = (
        "⚙️ پنل مدیریت\n\n"
        "/prices نمایش محصولات و قیمت‌ها\n"
        "/setprice شناسه محصول قیمت جدید\n"
        "/approve شناسه سفارش"
    )

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(message)
    else:
        await update.message.reply_text(message)


async def prices(update, context):
    if not is_admin(update):
        return

    items = db.execute(
        "SELECT id, name, price FROM products"
    ).fetchall()

    message = "📦 محصولات:\n\n"

    for p in items:
        message += f"{p[0]} - {p[1]} : {p[2]:,} تومان\n"

    await update.message.reply_text(message)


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
            await update.message.reply_text(
                "✅ قیمت با موفقیت تغییر کرد."
            )

    except (ValueError, IndexError):
        await update.message.reply_text(
            "فرمت صحیح:\n/setprice 1 250000"
        )


async def approve_order(order_id, context):
    order = db.execute("""
        SELECT user_id, status, product
        FROM orders WHERE id=?
    """, (order_id,)).fetchone()

    if not order:
        return False, "سفارش پیدا نشد."

    if order[1] != "در انتظار پرداخت":
        return False, "این سفارش قبلاً بررسی شده است."

    db.execute(
        "UPDATE orders SET status='تأیید شده' WHERE id=?",
        (order_id,)
    )
    db.commit()

    # فعال‌سازی خودکار اشتراک
    activate_subscription(order_id, order[0], order[2])

    await context.bot.send_message(
        order[0],
        f"✅ پرداخت سفارش {order_id} تأیید شد.\n"
        "اشتراک شما فعال شد. برای مشاهده وضعیت، از دستور /status استفاده کن."
    )

    return True, "سفارش تأیید و اشتراک فعال شد."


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

    success, message = await approve_order(order_id, context)
    await update.message.reply_text(message)


async def payment_decision(update, context):
    query = update.callback_query
    await query.answer()

    if query.from_user.id != ADMIN_ID:
        await query.message.reply_text("دسترسی ندارید.")
        return

    action, order_id = query.data.split("_")
    order_id = int(order_id)

    if action == "approve":
        success, message = await approve_order(order_id, context)

        if success:
            status = "تأیید شده"
        else:
            await query.message.reply_text(message)
            return

    else:
        order = db.execute(
            "SELECT user_id, status FROM orders WHERE id=?",
            (order_id,)
        ).fetchone()

        if not order or order[1] != "در انتظار پرداخت":
            await query.message.reply_text(
                "این سفارش پیدا نشد یا قبلاً بررسی شده."
            )
            return

        db.execute(
            "UPDATE orders SET status='رد شده' WHERE id=?",
            (order_id,)
        )
        db.commit()

        status = "رد شده"

        await context.bot.send_message(
            order[0],
            "❌ پرداخت سفارش شما تأیید نشد."
        )

    await query.edit_message_caption(
        caption=(query.message.caption or "") + f"\n\nوضعیت: {status}",
        reply_markup=None
    )

    await query.message.reply_text(message)


async def status_command(update, context):
    await show_subscription(update, context)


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
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("myid", myid))

    app.add_handler(CallbackQueryHandler(shop, pattern="^shop$"))
    app.add_handler(
        CallbackQueryHandler(show_subscription, pattern="^subscription$")
    )
    app.add_handler(CallbackQueryHandler(admin_panel, pattern="^admin$"))
    app.add_handler(CallbackQueryHandler(buy, pattern="^buy_"))
    app.add_handler(
        CallbackQueryHandler(
            payment_decision,
            pattern="^(approve|reject)_"
        )
    )

    app.add_handler(MessageHandler(filters.PHOTO, receipt))

    print(f"{STORE_NAME} اجرا شد!")
    app.run_polling()


if __name__ == "__main__":
    main()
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

# شماره کارت خودت را اینجا وارد کن؛ آن را در مخزن عمومی گیت‌هاب منتشر نکن.
CARD_INFO = "شماره کارت را اینجا وارد کن"

db = sqlite3.connect("store.db", check_same_thread=False)

# جدول محصولات
db.execute("""
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    name TEXT,
    price INTEGER
)
""")

# جدول سفارش‌ها
db.execute("""
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    product TEXT,
    price INTEGER,
    status TEXT DEFAULT 'در انتظار پرداخت'
)
""")

# جدول اشتراک‌ها
db.execute("""
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    product TEXT,
    start_date TEXT,
    end_date TEXT,
    status TEXT DEFAULT 'فعال',
    order_id INTEGER
)
""")

# اگر جدول قبلاً ساخته شده باشد، ستون order_id را اضافه می‌کند.
columns = [
    row[1] for row in db.execute(
        "PRAGMA table_info(subscriptions)"
    ).fetchall()
]

if "order_id" not in columns:
    db.execute("ALTER TABLE subscriptions ADD COLUMN order_id INTEGER")

# جلوگیری از فعال‌شدن دوباره یک سفارش
db.execute("""
CREATE UNIQUE INDEX IF NOT EXISTS unique_subscription_order
ON subscriptions(order_id)
WHERE order_id IS NOT NULL
""")

# محصولات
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


def now():
    return datetime.now()


def is_admin(update):
    return (
        update.effective_user is not None
        and update.effective_user.id == ADMIN_ID
    )


def get_duration(product):
    if "دائمی" in product:
        return None
    if "۲ روزه" in product:
        return 2
    if "۱۰ روزه" in product:
        return 10
    if "۳۰ روزه" in product:
        return 30
    return None


def activate_subscription(order_id, user_id, product):
    # اگر این سفارش قبلاً اشتراک گرفته باشد، دوباره فعال نکن.
    existing = db.execute(
        "SELECT id FROM subscriptions WHERE order_id=?",
        (order_id,)
    ).fetchone()

    if existing:
        return

    current = now()
    duration = get_duration(product)

    # بررسی اشتراک قبلی کاربر
    previous = db.execute("""
        SELECT end_date, status
        FROM subscriptions
        WHERE user_id=? AND status='فعال'
        ORDER BY id DESC LIMIT 1
    """, (user_id,)).fetchone()

    start_date = current

    if previous:
        if previous[0] is None:
            # اشتراک دائمی قبلی
            db.execute("""
                INSERT INTO subscriptions
                (user_id, product, start_date, end_date, status, order_id)
                VALUES (?, ?, ?, NULL, 'فعال', ?)
            """, (
                user_id, product,
                current.isoformat(timespec="seconds"),
                order_id
            ))
            db.commit()
            return

        previous_end = datetime.fromisoformat(previous[0])

        if previous_end > current:
            start_date = previous_end

    if duration is None:
        end_date = None
    else:
        end_date = start_date + timedelta(days=duration)

    db.execute("""
        INSERT INTO subscriptions
        (user_id, product, start_date, end_date, status, order_id)
        VALUES (?, ?, ?, ?, 'فعال', ?)
    """, (
        user_id,
        product,
        start_date.isoformat(timespec="seconds"),
        end_date.isoformat(timespec="seconds") if end_date else None,
        order_id
    ))

    db.commit()


async def show_subscription(update, context):
    user_id = update.effective_user.id

    subscription = db.execute("""
        SELECT product, start_date, end_date, status
        FROM subscriptions
        WHERE user_id=?
        ORDER BY id DESC LIMIT 1
    """, (user_id,)).fetchone()

    if not subscription:
        message = "📅 هنوز اشتراک فعالی ندارید."
    else:
        product, start_date, end_date, status = subscription
        current = now()

        start = datetime.fromisoformat(start_date)

        if end_date is None:
            message = (
                "📅 وضعیت اشتراک شما\n\n"
                f"📦 نام اشتراک: {product}\n"
                f"🟢 وضعیت: فعال\n"
                f"📆 تاریخ شروع: {start.strftime('%Y/%m/%d %H:%M')}\n"
                "♾ مدت اشتراک: دائمی"
            )
        else:
            end = datetime.fromisoformat(end_date)

            if end > current and status == "فعال":
                remaining = end - current
                days = remaining.days
                hours = remaining.seconds // 3600

                state = "🟢 فعال"
                remaining_text = f"{days} روز و {hours} ساعت"
            else:
                state = "🔴 منقضی شده"
                remaining_text = "پایان یافته"

            message = (
                "📅 وضعیت اشتراک شما\n\n"
                f"📦 نام اشتراک: {product}\n"
                f"📌 وضعیت: {state}\n"
                f"📆 تاریخ شروع: {start.strftime('%Y/%m/%d %H:%M')}\n"
                f"📆 تاریخ پایان: {end.strftime('%Y/%m/%d %H:%M')}\n"
                f"⏳ زمان باقی‌مانده: {remaining_text}"
            )

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(message)
    else:
        await update.message.reply_text(message)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍 مشاهده محصولات", callback_data="shop")],
        [InlineKeyboardButton("📅 وضعیت اشتراک", callback_data="subscription")]
    ]

    if is_admin(update):
        keyboard.append([
            InlineKeyboardButton("⚙️ پنل مدیریت", callback_data="admin")
        ])

    await update.message.reply_text(
        f"به فروشگاه {STORE_NAME} خوش آمدید!\n\n"
        "از منوی زیر گزینه موردنظرت را انتخاب کن:",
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

    product = db.execute(
        "SELECT name, price FROM products WHERE id=?",
        (product_id,)
    ).fetchone()

    if not product:
        await query.message.reply_text("محصول پیدا نشد.")
        return

    cursor = db.execute(
        """
        INSERT INTO orders (user_id, product, price)
        VALUES (?, ?, ?)
        """,
        (query.from_user.id, product[0], product[1])
    )
    db.commit()

    order_id = cursor.lastrowid

    await query.message.reply_text(
        f"✅ سفارش شماره {order_id} ثبت شد.\n\n"
        f"📦 محصول: {product[0]}\n"
        f"💰 مبلغ: {product[1]:,} تومان\n\n"
        f"💳 اطلاعات پرداخت:\n{CARD_INFO}\n\n"
        "پس از پرداخت، تصویر رسید را ارسال کن."
    )


async def receipt(update, context):
    if not update.message.photo:
        return

    order = db.execute("""
        SELECT id, product, price
        FROM orders
        WHERE user_id=? AND status='در انتظار پرداخت'
        ORDER BY id DESC LIMIT 1
    """, (update.effective_user.id,)).fetchone()

    if not order:
        await update.message.reply_text(
            "سفارش در انتظار پرداختی پیدا نشد."
        )
        return

    await context.bot.send_photo(
        chat_id=ADMIN_ID,
        photo=update.message.photo[-1].file_id,
        caption=(
            f"رسید سفارش شماره {order[0]}\n"
            f"محصول: {order[1]}\n"
            f"مبلغ: {order[2]:,} تومان\n"
            f"شناسه مشتری: {update.effective_user.id}"
        ),
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "✅ تأیید پرداخت",
                callback_data=f"approve_{order[0]}"
            ),
            InlineKeyboardButton(
                "❌ رد پرداخت",
                callback_data=f"reject_{order[0]}"
            )
        ]])
    )

    await update.message.reply_text("رسید برای مدیر ارسال شد.")


async def admin_panel(update, context):
    if not is_admin(update):
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.message.reply_text("دسترسی ندارید.")
        else:
            await update.message.reply_text("دسترسی ندارید.")
        return

    message = (
        "⚙️ پنل مدیریت\n\n"
        "/prices نمایش محصولات و قیمت‌ها\n"
        "/setprice شناسه محصول قیمت جدید\n"
        "/approve شناسه سفارش"
    )

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(message)
    else:
        await update.message.reply_text(message)


async def prices(update, context):
    if not is_admin(update):
        return

    items = db.execute(
        "SELECT id, name, price FROM products"
    ).fetchall()

    message = "📦 محصولات:\n\n"

    for p in items:
        message += f"{p[0]} - {p[1]} : {p[2]:,} تومان\n"

    await update.message.reply_text(message)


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
            await update.message.reply_text(
                "✅ قیمت با موفقیت تغییر کرد."
            )

    except (ValueError, IndexError):
        await update.message.reply_text(
            "فرمت صحیح:\n/setprice 1 250000"
        )


async def approve_order(order_id, context):
    order = db.execute("""
        SELECT user_id, status, product
        FROM orders WHERE id=?
    """, (order_id,)).fetchone()

    if not order:
        return False, "سفارش پیدا نشد."

    if order[1] != "در انتظار پرداخت":
        return False, "این سفارش قبلاً بررسی شده است."

    db.execute(
        "UPDATE orders SET status='تأیید شده' WHERE id=?",
        (order_id,)
    )
    db.commit()

    # فعال‌سازی خودکار اشتراک
    activate_subscription(order_id, order[0], order[2])

    await context.bot.send_message(
        order[0],
        f"✅ پرداخت سفارش {order_id} تأیید شد.\n"
        "اشتراک شما فعال شد. برای مشاهده وضعیت، از دستور /status استفاده کن."
    )

    return True, "سفارش تأیید و اشتراک فعال شد."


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

    success, message = await approve_order(order_id, context)
    await update.message.reply_text(message)


async def payment_decision(update, context):
    query = update.callback_query
    await query.answer()

    if query.from_user.id != ADMIN_ID:
        await query.message.reply_text("دسترسی ندارید.")
        return

    action, order_id = query.data.split("_")
    order_id = int(order_id)

    if action == "approve":
        success, message = await approve_order(order_id, context)

        if success:
            status = "تأیید شده"
        else:
            await query.message.reply_text(message)
            return

    else:
        order = db.execute(
            "SELECT user_id, status FROM orders WHERE id=?",
            (order_id,)
        ).fetchone()

        if not order or order[1] != "در انتظار پرداخت":
            await query.message.reply_text(
                "این سفارش پیدا نشد یا قبلاً بررسی شده."
            )
            return

        db.execute(
            "UPDATE orders SET status='رد شده' WHERE id=?",
            (order_id,)
        )
        db.commit()

        status = "رد شده"

        await context.bot.send_message(
            order[0],
            "❌ پرداخت سفارش شما تأیید نشد."
        )

    await query.edit_message_caption(
        caption=(query.message.caption or "") + f"\n\nوضعیت: {status}",
        reply_markup=None
    )

    await query.message.reply_text(message)


async def status_command(update, context):
    await show_subscription(update, context)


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
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("myid", myid))

    app.add_handler(CallbackQueryHandler(shop, pattern="^shop$"))
    app.add_handler(
        CallbackQueryHandler(show_subscription, pattern="^subscription$")
    )
    app.add_handler(CallbackQueryHandler(admin_panel, pattern="^admin$"))
    app.add_handler(CallbackQueryHandler(buy, pattern="^buy_"))
    app.add_handler(
        CallbackQueryHandler(
            payment_decision,
            pattern="^(approve|reject)_"
        )
    )

    app.add_handler(MessageHandler(filters.PHOTO, receipt))

    print(f"{STORE_NAME} اجرا شد!")
    app.run_polling()


if __name__ == "__main__":
    main()
