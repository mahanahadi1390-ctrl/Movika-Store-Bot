from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def home_kb(is_admin=False):
    rows = [
        [InlineKeyboardButton(text="🛍 محصولات", callback_data="catalog")],
        [InlineKeyboardButton(text="📦 سفارش‌های من", callback_data="orders")],
        [InlineKeyboardButton(text="🆘 پشتیبانی", callback_data="support")],
    ]
    if is_admin:
        rows.append([InlineKeyboardButton(text="⚙️ پنل مدیریت", callback_data="admin:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def back_kb(target="home"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ بازگشت", callback_data=target)]
    ])
