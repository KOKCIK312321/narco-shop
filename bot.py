import json
import os
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes
)

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DATA_FILE = Path("products.json")

def load_products():
    if not DATA_FILE.exists():
        DATA_FILE.write_text("[]", encoding="utf-8")
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))

def save_products(products):
    DATA_FILE.write_text(json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8")

def cart(context):
    return context.user_data.setdefault("cart", {})

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍 Каталог", callback_data="catalog")],
        [InlineKeyboardButton("🛒 Корзина", callback_data="cart")]
    ]
    await update.message.reply_text(
        "Добро пожаловать в Demo Shop!\nВыберите раздел:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def show_catalog(query, context):
    products = load_products()
    if not products:
        await query.edit_message_text("Каталог пока пуст. Администратор может добавить товары командой /add.")
        return
    rows = [[InlineKeyboardButton(
        f'{p["name"]} — {p["price"]} UAH',
        callback_data=f'product:{p["id"]}'
    )] for p in products]
    rows.append([InlineKeyboardButton("🛒 Корзина", callback_data="cart")])
    await query.edit_message_text("Каталог товаров:", reply_markup=InlineKeyboardMarkup(rows))

async def show_cart(query, context):
    items = cart(context)
    products = load_products()
    by_id = {str(p["id"]): p for p in products}
    lines, total = [], 0
    for pid, qty in items.items():
        p = by_id.get(str(pid))
        if p:
            subtotal = int(p["price"]) * qty
            total += subtotal
            lines.append(f'{p["name"]} × {qty} — {subtotal} грн')
    if not lines:
        text = "Корзина пуста."
    else:
        text = "Ваша корзина:\n" + "\n".join(lines) + f"\n\nИтого: {total} грн"
    keyboard = [
        [InlineKeyboardButton("🛍 Продолжить покупки", callback_data="catalog")],
        [InlineKeyboardButton("🧾 Отправить заказ админу", callback_data="checkout")]
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "catalog":
        await show_catalog(query, context)
    elif data == "cart":
        await show_cart(query, context)
    elif data.startswith("product:"):
        pid = data.split(":", 1)[1]
        product = next((p for p in load_products() if str(p["id"]) == pid), None)
        if not product:
            await query.edit_message_text("Товар не найден.")
            return
        keyboard = [
            [InlineKeyboardButton("➕ Добавить в корзину", callback_data=f"add:{pid}")],
            [InlineKeyboardButton("⬅️ Назад в каталог", callback_data="catalog")]
        ]
        description = product.get("description", "")
        await query.edit_message_text(
            f'{product["name"]}\n{description}\nЦена: {product["price"]} грн',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif data.startswith("add:"):
        pid = data.split(":", 1)[1]
        items = cart(context)
        items[pid] = items.get(pid, 0) + 1
        await query.edit_message_text("Добавлено в корзину.", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🛒 Открыть корзину", callback_data="cart")],
            [InlineKeyboardButton("🛍 Каталог", callback_data="catalog")]
        ]))
    elif data == "checkout":
        items = cart(context)
        if not items:
            await query.edit_message_text("Корзина пуста.")
            return
        products = {str(p["id"]): p for p in load_products()}
        total, lines = 0, []
        for pid, qty in items.items():
            p = products.get(str(pid))
            if p:
                subtotal = int(p["price"]) * qty
                total += subtotal
                lines.append(f'{p["name"]} × {qty}: {subtotal} грн')
        message = (
            f"Новый заказ от @{query.from_user.username or 'без username'} "
            f"(ID {query.from_user.id})\n" + "\n".join(lines) +
            f"\nИтого: {total} грн"
        )
        if ADMIN_ID:
            await context.bot.send_message(chat_id=ADMIN_ID, text=message)
        await query.edit_message_text("Заказ отправлен администратору. Он свяжется с вами для подтверждения.")
        context.user_data["cart"] = {}

async def add_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID or not ADMIN_ID:
        await update.message.reply_text("Команда доступна только администратору.")
        return
    # Format: /add Название | цена_грн | описание
    raw = update.message.text.partition(" ")[2]
    parts = [x.strip() for x in raw.split("|")]
    if len(parts) < 2 or not parts[1].isdigit():
        await update.message.reply_text("Формат: /add Название | цена | описание")
        return
    products = load_products()
    next_id = max([int(p["id"]) for p in products], default=0) + 1
    products.append({
        "id": next_id,
        "name": parts[0],
        "price": int(parts[1]),
        "description": parts[2] if len(parts) > 2 else ""
    })
    save_products(products)
    await update.message.reply_text(f"Товар добавлен: {parts[0]} — {parts[1]} грн")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/start — открыть магазин\n"
        "/add Название | цена | описание — добавить товар (админ)\n"
        "Цены указываются в гривнах. Это стартовый шаблон для законных товаров."
    )

def main():
    if not TOKEN:
        raise RuntimeError("Установите переменную окружения BOT_TOKEN.")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("add", add_product))
    app.add_handler(CallbackQueryHandler(buttons))
    app.run_polling()

if __name__ == "__main__":
    main()
