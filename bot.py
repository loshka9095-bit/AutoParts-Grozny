import os
import sqlite3
import logging
from datetime import datetime

from dotenv import load_dotenv
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, ContextTypes, filters
)

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
DB_PATH = os.getenv("DB_PATH", "autoparts.db")

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
log = logging.getLogger("autoparts")

ADD_NAME, ADD_DESC, ADD_PRICE, ADD_STOCK = range(4)
MENU = ReplyKeyboardMarkup(
    [
        [KeyboardButton("🛍 Каталог"), KeyboardButton("🔎 Подобрать запчасть")],
        [KeyboardButton("📦 Мои заявки"), KeyboardButton("☎️ Связаться с менеджером")],
    ],
    resize_keyboard=True
)

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            description TEXT DEFAULT '', price REAL NOT NULL,
            stock INTEGER DEFAULT 0, active INTEGER DEFAULT 1
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            username TEXT DEFAULT '', customer_name TEXT DEFAULT '',
            phone TEXT DEFAULT '', car TEXT DEFAULT '', product_id INTEGER,
            product_name TEXT NOT NULL, quantity INTEGER NOT NULL,
            total REAL NOT NULL, status TEXT DEFAULT 'Новая',
            created_at TEXT NOT NULL
        )""")
        if con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            samples = [
                ("Моторное масло 5W-40, 4 л", "Демонстрационный товар. Уточняйте совместимость.", 4000, 5),
                ("Масляный фильтр", "Демонстрационный товар. Подбор по автомобилю.", 1200, 10),
                ("Воздушный фильтр", "Демонстрационный товар. Подбор по автомобилю.", 1500, 8),
                ("Тормозные колодки, передние", "Демонстрационный товар. Комплект.", 3500, 4),
                ("Аккумулятор 60 Ah", "Демонстрационный товар. Уточняйте параметры.", 7500, 3),
            ]
            con.executemany("INSERT INTO products(name,description,price,stock) VALUES(?,?,?,?)", samples)

def money(value):
    return f"{value:,.0f}".replace(",", " ") + " ₽"

def is_admin(user_id):
    return user_id in ADMIN_IDS

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "Здравствуйте! Добро пожаловать в AutoParts Grozny 🚗\n\n"
        "Я помогу посмотреть каталог, оставить заявку на запчасть и связаться с менеджером.\n\n"
        "Цены и наличие демонстрационных товаров необходимо подтвердить у менеджера.",
        reply_markup=MENU
    )

async def catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as con:
        products = con.execute("SELECT * FROM products WHERE active=1 ORDER BY id").fetchall()
    if not products:
        await update.message.reply_text("Каталог пока пуст.")
        return
    buttons = [[InlineKeyboardButton(f"{p['name']} — {money(p['price'])}", callback_data=f"product:{p['id']}")] for p in products]
    await update.message.reply_text("Выберите товар из каталога:", reply_markup=InlineKeyboardMarkup(buttons))

async def product_card(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    product_id = int(query.data.split(":")[1])
    with db() as con:
        p = con.execute("SELECT * FROM products WHERE id=? AND active=1", (product_id,)).fetchone()
    if not p:
        await query.edit_message_text("Товар не найден или уже недоступен.")
        return
    stock_text = "Есть в наличии (уточнить у менеджера)" if p["stock"] > 0 else "Наличие уточняйте"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Оставить заявку", callback_data=f"order:{p['id']}")],
        [InlineKeyboardButton("⬅️ К каталогу", callback_data="back_catalog")]
    ])
    await query.edit_message_text(
        f"*{p['name']}*\n\n{p['description']}\n\nЦена: {money(p['price'])}\nНаличие: {stock_text}\n\n"
        "Это демонстрационная карточка. Совместимость и фактическую цену подтвердит менеджер.",
        reply_markup=kb, parse_mode="Markdown"
    )

async def back_catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    with db() as con:
        products = con.execute("SELECT * FROM products WHERE active=1 ORDER BY id").fetchall()
    buttons = [[InlineKeyboardButton(f"{p['name']} — {money(p['price'])}", callback_data=f"product:{p['id']}")] for p in products]
    await query.edit_message_text("Выберите товар:", reply_markup=InlineKeyboardMarkup(buttons))

async def begin_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    product_id = int(query.data.split(":")[1])
    with db() as con:
        p = con.execute("SELECT * FROM products WHERE id=? AND active=1", (product_id,)).fetchone()
    if not p:
        await query.message.reply_text("Товар недоступен.")
        return ConversationHandler.END
    context.user_data["order_product"] = dict(p)
    await query.message.reply_text(f"Оформление заявки: {p['name']}\nУкажите количество (целое число):")
    return 1

async def get_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        qty = int(update.message.text.strip())
        if qty < 1 or qty > 100:
            raise ValueError
    except ValueError:
        await update.message.reply_text("Введите количество от 1 до 100.")
        return 1
    context.user_data["order_quantity"] = qty
    await update.message.reply_text("Укажите марку, модель и год автомобиля:")
    return 2

async def get_car(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["order_car"] = update.message.text.strip()[:200]
    await update.message.reply_text("Как к вам обращаться? Напишите имя:")
    return 3

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["order_name"] = update.message.text.strip()[:100]
    await update.message.reply_text(
        "Оставьте номер телефона для связи (можно отправить кнопкой):",
        reply_markup=ReplyKeyboardMarkup(
            [[KeyboardButton("📱 Отправить мой номер", request_contact=True)], [KeyboardButton("Отмена")]],
            resize_keyboard=True, one_time_keyboard=True
        )
    )
    return 4

async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone = update.message.contact.phone_number if update.message.contact else update.message.text.strip()
    if phone == "Отмена":
        await update.message.reply_text("Заявка отменена.", reply_markup=MENU)
        return ConversationHandler.END
    if len(phone) < 5:
        await update.message.reply_text("Пожалуйста, укажите корректный номер телефона.")
        return 4
    p = context.user_data["order_product"]
    qty = context.user_data["order_quantity"]
    total = float(p["price"]) * qty
    user = update.effective_user
    with db() as con:
        cur = con.execute(
            """INSERT INTO orders(user_id,username,customer_name,phone,car,product_id,product_name,quantity,total,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (user.id, user.username or "", context.user_data["order_name"], phone,
             context.user_data["order_car"], p["id"], p["name"], qty, total,
             datetime.now().strftime("%d.%m.%Y %H:%M"))
        )
        order_id = cur.lastrowid
    await update.message.reply_text(
        f"Спасибо! Заявка №{order_id} принята.\n\nТовар: {p['name']}\nКоличество: {qty}\n"
        f"Предварительная сумма: {money(total)}\nМенеджер свяжется с вами для подтверждения цены, наличия и совместимости.",
        reply_markup=MENU
    )
    admin_text = (
        f"🔔 НОВАЯ ЗАЯВКА №{order_id}\nТовар: {p['name']}\nКоличество: {qty}\nСумма: {money(total)}\n"
        f"Автомобиль: {context.user_data['order_car']}\nПокупатель: {context.user_data['order_name']}\n"
        f"Телефон: {phone}\nTelegram ID: {user.id}\nUsername: @{user.username or 'не указан'}"
    )
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(admin_id, admin_text)
        except Exception:
            log.exception("Не удалось отправить уведомление администратору %s", admin_id)
    context.user_data.clear()
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Действие отменено.", reply_markup=MENU)
    return ConversationHandler.END

async def pick_part(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Для подбора запчасти напишите одним сообщением:\n• марку и модель автомобиля;\n• год выпуска;\n"
        "• двигатель или VIN (если известен);\n• какую деталь ищете.\n\nМенеджер уточнит совместимость и свяжется с вами."
    )

async def contact_manager(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Чтобы менеджер связался с вами, напишите ваш вопрос и номер телефона. Либо оформите заявку через каталог."
    )

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("У вас нет доступа к панели администратора.")
        return
    kb = ReplyKeyboardMarkup(
        [[KeyboardButton("➕ Добавить товар"), KeyboardButton("📋 Список товаров")],
         [KeyboardButton("🧾 Последние заказы"), KeyboardButton("⬅️ Главное меню")]],
        resize_keyboard=True
    )
    await update.message.reply_text("Панель администратора AutoParts Grozny:", reply_markup=kb)

async def add_product_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return ConversationHandler.END
    await update.message.reply_text("Введите название нового товара:")
    return ADD_NAME

async def add_product_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["new_name"] = update.message.text.strip()[:150]
    await update.message.reply_text("Введите описание товара:")
    return ADD_DESC

async def add_product_desc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["new_desc"] = update.message.text.strip()[:500]
    await update.message.reply_text("Введите цену в рублях (число):")
    return ADD_PRICE

async def add_product_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        price = float(update.message.text.replace(",", ".").strip())
        if price <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("Введите цену числом, например 2500.")
        return ADD_PRICE
    context.user_data["new_price"] = price
    await update.message.reply_text("Введите количество в наличии (0, если неизвестно):")
    return ADD_STOCK

async def add_product_stock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        stock = int(update.message.text.strip())
        if stock < 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("Введите целое число: 0 или больше.")
        return ADD_STOCK
    with db() as con:
        con.execute(
            "INSERT INTO products(name,description,price,stock) VALUES(?,?,?,?)",
            (context.user_data["new_name"], context.user_data["new_desc"], context.user_data["new_price"], stock)
        )
    context.user_data.clear()
    await update.message.reply_text("✅ Товар добавлен в каталог.", reply_markup=MENU)
    return ConversationHandler.END

async def admin_products(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    with db() as con:
        rows = con.execute("SELECT id,name,price,stock FROM products WHERE active=1 ORDER BY id").fetchall()
    if not rows:
        await update.message.reply_text("Каталог пуст.")
        return
    await update.message.reply_text("Товары в каталоге:\n\n" + "\n".join(
        f"#{r['id']} — {r['name']} — {money(r['price'])} — остаток: {r['stock']}" for r in rows
    ))

async def admin_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    with db() as con:
        rows = con.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 10").fetchall()
    if not rows:
        await update.message.reply_text("Заказов пока нет.")
        return
    for r in rows:
        await update.message.reply_text(
            f"Заявка №{r['id']} — {r['status']}\n{r['product_name']} × {r['quantity']}\n{money(r['total'])}\n"
            f"Авто: {r['car']}\nКлиент: {r['customer_name']}\nТелефон: {r['phone']}\nДата: {r['created_at']}"
        )

async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🛍 Каталог":
        return await catalog(update, context)
    if text == "🔎 Подобрать запчасть":
        return await pick_part(update, context)
    if text == "📦 Мои заявки":
        await update.message.reply_text("Чтобы уточнить статус заявки, напишите менеджеру и укажите номер заявки.")
        return
    if text == "☎️ Связаться с менеджером":
        return await contact_manager(update, context)
    if text == "➕ Добавить товар":
        return await add_product_start(update, context)
    if text == "📋 Список товаров":
        return await admin_products(update, context)
    if text == "🧾 Последние заказы":
        return await admin_orders(update, context)
    if text == "⬅️ Главное меню":
        await update.message.reply_text("Главное меню:", reply_markup=MENU)
        return
    await update.message.reply_text("Пожалуйста, выберите действие в меню или нажмите /start.", reply_markup=MENU)

def main():
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN. Заполните файл .env.")
    init_db()
    app = Application.builder().token(TOKEN).build()
    order_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(begin_order, pattern=r"^order:\d+$")],
        states={
            1: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_quantity)],
            2: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_car)],
            3: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            4: [MessageHandler((filters.TEXT | filters.CONTACT) & ~filters.COMMAND, get_phone)],
        },
        fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True
    )
    add_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^➕ Добавить товар$"), add_product_start)],
        states={
            ADD_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_name)],
            ADD_DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_desc)],
            ADD_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_price)],
            ADD_STOCK: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_product_stock)],
        },
        fallbacks=[CommandHandler("cancel", cancel)], allow_reentry=True
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(order_conv)
    app.add_handler(add_conv)
    app.add_handler(CallbackQueryHandler(product_card, pattern=r"^product:\d+$"))
    app.add_handler(CallbackQueryHandler(back_catalog, pattern=r"^back_catalog$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    log.info("AutoParts Grozny bot started")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
