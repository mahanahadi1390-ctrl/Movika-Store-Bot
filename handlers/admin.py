
from aiogram import Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from database import fetchall, execute
from config import ADMIN_IDS

router = Router()


class ProductForm(StatesGroup):
    title = State()
    description = State()
    price = State()
    file = State()


def admin_only(user_id):
    allowed = user_id in ADMIN_IDS

    print(
        f"ADMIN CHECK | user_id={user_id} "
        f"| ADMIN_IDS={ADMIN_IDS} "
        f"| allowed={allowed}"
    )

    return allowed


def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ افزودن محصول", callback_data="admin:add")],
        [InlineKeyboardButton(text="📋 محصولات", callback_data="admin:list")],
        [InlineKeyboardButton(text="📊 آمار فروش", callback_data="admin:stats")],
        [InlineKeyboardButton(text="⬅️ بازگشت", callback_data="home")]
    ])


@router.callback_query(F.data == "admin:home")
async def admin_home(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("دسترسی ندارید.", show_alert=True)
        return

    await call.message.edit_text(
        "⚙️ پنل مدیریت فروشگاه",
        reply_markup=admin_kb()
    )
    await call.answer()


@router.callback_query(F.data == "admin:add")
async def add_start(call: CallbackQuery, state: FSMContext):
    if not admin_only(call.from_user.id):
        await call.answer("دسترسی ندارید.", show_alert=True)
        return

    await state.set_state(ProductForm.title)
    await call.message.answer("نام محصول را بفرستید:")
    await call.answer()


@router.message(ProductForm.title)
async def add_title(message: Message, state: FSMContext):
    if not admin_only(message.from_user.id):
        return

    title = (message.text or "").strip()

    if not title or len(title) > 100:
        await message.answer("نام محصول باید بین ۱ تا ۱۰۰ نویسه باشد.")
        return

    await state.update_data(title=title)
    await state.set_state(ProductForm.description)
    await message.answer("توضیحات محصول را بفرستید:")


@router.message(ProductForm.description)
async def add_description(message: Message, state: FSMContext):
    if not admin_only(message.from_user.id):
        return

    description = (message.text or "").strip()

    if not description:
        await message.answer("توضیحات نمی‌تواند خالی باشد.")
        return

    await state.update_data(description=description)
    await state.set_state(ProductForm.price)
    await message.answer("قیمت را به تعداد Stars (عدد صحیح) وارد کنید:")


@router.message(ProductForm.price)
async def add_price(message: Message, state: FSMContext):
    if not admin_only(message.from_user.id):
        return

    try:
        price = int((message.text or "").strip())
        if price < 1:
            raise ValueError
    except ValueError:
        await message.answer("قیمت باید عدد صحیح بزرگ‌تر از صفر باشد.")
        return

    await state.update_data(price=price)
    await state.set_state(ProductForm.file)
    await message.answer("فایل محصول را به‌صورت Document ارسال کنید:")


@router.message(ProductForm.file, F.document)
async def add_file(message: Message, state: FSMContext):
    if not admin_only(message.from_user.id):
        return

    data = await state.get_data()

    await execute(
        "INSERT INTO products(title, description, price_stars, file_id) VALUES(?,?,?,?)",
        (
            data["title"],
            data["description"],
            data["price"],
            message.document.file_id
        )
    )

    await state.clear()
    await message.answer("✅ محصول اضافه شد.", reply_markup=admin_kb())


@router.message(ProductForm.file)
async def wrong_file(message: Message):
    await message.answer("لطفاً فایل را به‌صورت Document ارسال کنید.")


@router.callback_query(F.data == "admin:list")
async def product_list(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("دسترسی ندارید.", show_alert=True)
        return

    rows = await fetchall(
        "SELECT id,title,price_stars,active FROM products ORDER BY id DESC"
    )

    text = "📋 محصولات ثبت‌شده:\n" + (
        "\n".join(
            f"#{pid} {title} — {price} ⭐ — {'فعال' if active else 'غیرفعال'}"
            for pid, title, price, active in rows
        )
        if rows else "هنوز محصولی ندارید."
    )

    await call.message.edit_text(text, reply_markup=admin_kb())
    await call.answer()


@router.callback_query(F.data == "admin:stats")
async def stats(call: CallbackQuery):
    if not admin_only(call.from_user.id):
        await call.answer("دسترسی ندارید.", show_alert=True)
        return

    rows = await fetchall(
        "SELECT COUNT(*), COALESCE(SUM(amount_stars),0) FROM orders WHERE status='paid'"
    )

    count, total = rows[0]

    await call.message.edit_text(
        f"📊 آمار فروش\nتعداد پرداخت موفق: {count}\nمجموع فروش: {total} ⭐",
        reply_markup=admin_kb()
    )
    await call.answer()
