from aiogram import Router, F, Bot
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from database import fetchall, execute
from keyboards import home_kb, back_kb
from config import ADMIN_IDS, SUPPORT_USERNAME

router = Router()

@router.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "سلام! به فروشگاه دیجیتال خوش آمدید.\nبرای دیدن محصولات از دکمه زیر استفاده کنید.",
        reply_markup=home_kb(message.from_user.id in ADMIN_IDS)
    )

@router.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text(
        "به فروشگاه دیجیتال خوش آمدید.",
        reply_markup=home_kb(call.from_user.id in ADMIN_IDS)
    )
    await call.answer()

@router.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    products = await fetchall(
        "SELECT id, title, price_stars FROM products WHERE active=1 ORDER BY id DESC"
    )
    if not products:
        await call.message.edit_text("فعلاً محصولی موجود نیست.", reply_markup=back_kb())
    else:
        rows = [[{"text": f"{title} — {price} ⭐", "callback_data": f"product:{pid}"}]
                for pid, title, price in products]
        rows.append([{"text": "⬅️ بازگشت", "callback_data": "home"}])
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(**button) for button in row] for row in rows
        ])
        await call.message.edit_text("یک محصول را انتخاب کنید:", reply_markup=kb)
    await call.answer()

@router.callback_query(F.data.startswith("product:"))
async def product(call: CallbackQuery):
    try:
        pid = int(call.data.split(":")[1])
    except ValueError:
        await call.answer("درخواست نامعتبر است.", show_alert=True)
        return
    rows = await fetchall(
        "SELECT title, description, price_stars FROM products WHERE id=? AND active=1",
        (pid,)
    )
    if not rows:
        await call.answer("محصول پیدا نشد.", show_alert=True)
        return
    title, description, price = rows[0]
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"خرید با {price} ⭐", callback_data=f"buy:{pid}")],
        [InlineKeyboardButton(text="⬅️ محصولات", callback_data="catalog")]
    ])
    await call.message.edit_text(
        f"<b>{title}</b>\n\n{description}\n\nقیمت: <b>{price} ⭐</b>",
        reply_markup=kb, parse_mode="HTML"
    )
    await call.answer()

@router.callback_query(F.data.startswith("buy:"))
async def buy(call: CallbackQuery, bot: Bot):
    try:
        pid = int(call.data.split(":")[1])
    except ValueError:
        await call.answer("درخواست نامعتبر است.", show_alert=True)
        return
    rows = await fetchall(
        "SELECT title, price_stars FROM products WHERE id=? AND active=1", (pid,)
    )
    if not rows:
        await call.answer("محصول موجود نیست.", show_alert=True)
        return
    title, price = rows[0]
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title=title[:32],
        description=f"محصول دیجیتال: {title}"[:255],
        payload=f"digital-product:{pid}:{call.from_user.id}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=title[:32], amount=price)]
    )
    await call.answer()

@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    try:
        _, pid_text, uid_text = query.invoice_payload.split(":")
        pid, uid = int(pid_text), int(uid_text)
        rows = await fetchall(
            "SELECT price_stars FROM products WHERE id=? AND active=1", (pid,)
        )
        valid = (
            rows and uid == query.from_user.id and query.currency == "XTR"
            and rows[0][0] == query.total_amount
        )
    except (ValueError, IndexError):
        valid = False
    if valid:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="سفارش معتبر نیست؛ دوباره تلاش کنید.")

@router.message(F.successful_payment)
async def paid(message: Message, bot: Bot):
    payment = message.successful_payment
    try:
        _, pid_text, uid_text = payment.invoice_payload.split(":")
        pid, uid = int(pid_text), int(uid_text)
    except (ValueError, IndexError):
        await message.answer("پرداخت دریافت شد؛ برای بررسی سفارش با پشتیبانی تماس بگیرید.")
        return
    if uid != message.from_user.id:
        await message.answer("برای بررسی پرداخت با پشتیبانی تماس بگیرید.")
        return

    # ثبت id یکتای پرداخت مانع ثبت دوباره یک تراکنش می‌شود.
    try:
        await execute(
            """INSERT INTO orders(user_id, product_id, amount_stars, status, telegram_charge_id)
               VALUES(?, ?, ?, 'paid', ?)""",
            (uid, pid, payment.total_amount, payment.telegram_payment_charge_id)
        )
    except Exception:
        await message.answer("این پرداخت قبلاً ثبت شده یا نیاز به بررسی مدیر دارد.")
        return

    products = await fetchall(
        "SELECT title, file_id FROM products WHERE id=? AND active=1", (pid,)
    )
    if not products:
        await message.answer("پرداخت ثبت شد، اما محصول برای تحویل نیاز به بررسی مدیر دارد.")
        return
    title, file_id = products[0]
    await message.answer(f"✅ پرداخت «{title}» با موفقیت ثبت شد.")
    await bot.send_document(message.chat.id, file_id, caption=f"📦 محصول شما: {title}")

@router.callback_query(F.data == "orders")
async def orders(call: CallbackQuery):
    rows = await fetchall("""
        SELECT p.title, o.amount_stars, o.status, o.created_at
        FROM orders o LEFT JOIN products p ON p.id=o.product_id
        WHERE o.user_id=? ORDER BY o.id DESC LIMIT 20
    """, (call.from_user.id,))
    if not rows:
        text = "هنوز سفارشی ثبت نکرده‌اید."
    else:
        text = "📦 سفارش‌های شما:\n" + "\n".join(
            f"• {title or 'محصول حذف‌شده'} | {amount} ⭐ | {status} | {created}"
            for title, amount, status, created in rows
        )
    await call.message.edit_text(text, reply_markup=back_kb())
    await call.answer()

@router.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    text = "برای پشتیبانی با مدیر فروشگاه تماس بگیرید."
    if SUPPORT_USERNAME:
        text += f"\nآیدی پشتیبانی: @{SUPPORT_USERNAME.lstrip('@')}"
    await call.message.edit_text(text, reply_markup=back_kb())
    await call.answer()
