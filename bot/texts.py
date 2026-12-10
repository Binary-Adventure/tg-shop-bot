"""Every user-visible string. Handlers never hold Russian text inline.

Texts use Telegram HTML (<b>). The Bot is created with parse_mode=HTML as default (bot/main.py create_bot),
so handlers never pass parse_mode, and anything that comes from a user or the database goes through esc().
"""

from html import escape

MAIN_MENU = "Здравствуйте! Это «{shop}».\n\nЧто вас интересует?"

BTN_CATALOG = "Каталог"
BTN_CART = "Корзина"
BTN_MY_ORDERS = "Мои заказы"
BTN_BACK = "Назад"
BTN_BACK_TO_MENU = "В меню"
BTN_BACK_TO_CATEGORIES = "К категориям"
BTN_ADD_TO_CART = "В корзину"
BTN_CHECKOUT = "Оформить заказ"
BTN_SKIP = "Пропустить"
BTN_CANCEL = "Отмена"
BTN_CONFIRM = "Подтвердить"
BTN_SEND_PHONE = "Отправить телефон"

CATEGORIES_TITLE = "Категории:"
CATEGORY_EMPTY = "В этой категории пока пусто."
PRODUCT_GONE = "Такого товара больше нет."
CATEGORY_GONE = "Такой категории больше нет."
PRODUCT_CARD = (
    "<b>{title}</b>\n"
    "{description}\n\n"
    "Цена: <b>{price}</b>\n"
    "{stock}\n\n"
    "Категория: {category}"
)
IN_STOCK = "В наличии"
OUT_OF_STOCK = "Нет в наличии"

PRODUCT_ADDED = "Добавлено: {title}"

CART_TITLE = "Корзина"
CART_EMPTY = "Корзина пуста."
CART_LINE = "{title} × {qty} = {sum}"
CART_TOTAL = "Итого: <b>{total}</b> ({count} шт.)"

CHECKOUT_NAME = "Как вас зовут?"
CHECKOUT_NAME_BAD = "Имя слишком короткое. Напишите имя ещё раз."
CHECKOUT_PHONE = "Телефон для связи. Можно отправить кнопкой ниже или написать вручную."
CHECKOUT_PHONE_BAD = "Не похоже на номер. Нужно 10-15 цифр, например +7 912 345-67-89."
CHECKOUT_COMMENT = "Комментарий к заказу: адрес, время, пожелания. Или пропустите."
CHECKOUT_CONFIRM = "<b>Проверьте заказ</b>\n\n{body}\n\nИмя: {name}\nТелефон: {phone}\nКомментарий: {comment}"
CHECKOUT_CANCELLED = "Оформление отменено."

ORDER_CREATED = "Заказ <b>№{number}</b> принят.\n\n{body}\n\nИтого: <b>{total}</b>\nМы свяжемся по телефону {phone}."
ORDER_SKIPPED = "—"

ADMIN_NEW_ORDER = (
    "<b>Новый заказ №{number}</b>\n\n{body}\n\n"
    "Итого: <b>{total}</b>\n"
    "Имя: {name}\nТелефон: {phone}\nКомментарий: {comment}\n"
    "Клиент: {customer}"
)

MY_ORDERS_TITLE = "Ваши последние заказы:"
MY_ORDERS_EMPTY = "Заказов пока нет."
MY_ORDERS_LINE = "№{number} · {date} · <b>{total}</b> · {status}"

STATUS_LABELS = {
    "new": "новый",
    "accepted": "принят",
    "ready": "готов",
    "declined": "отказ",
    "done": "выдан",
}

ADMIN_DENIED = "Это служебный раздел."
ADMIN_MENU = "<b>Админка</b>\nНовых заказов: {new_count}"
BTN_ADMIN_QUEUE = "Новые заказы"
BTN_ADMIN_PRODUCTS = "Товары"
BTN_ADMIN_ADD = "Добавить товар"
ADMIN_QUEUE_TITLE = "Новые заказы:"
ADMIN_QUEUE_EMPTY = "Новых заказов нет."
ADMIN_ORDER_CARD = (
    "<b>Заказ №{number}</b> · {date}\n\n{body}\n\n"
    "Итого: <b>{total}</b>\n"
    "Имя: {name}\nТелефон: {phone}\nКомментарий: {comment}\n"
    "Статус: {status}"
)
ADMIN_PRODUCTS_TITLE = "Товары:"
ADMIN_PRODUCT_LINE = "{title} · {price} · {state}"
ADMIN_STATE_VISIBLE = "в продаже"
ADMIN_STATE_HIDDEN = "скрыт"
ADMIN_STATE_OUT = "нет в наличии"
ADMIN_ADD_NAME = "Название товара?"
ADMIN_ADD_PRICE = "Цена в рублях, например 459 или 459.50"
ADMIN_ADD_PRICE_BAD = "Не понял цену. Нужно число, например 459 или 459.50"
ADMIN_ADD_CATEGORY = "Категория?"
ADMIN_ADDED = "Товар «{title}» добавлен за {price}."
ADMIN_CANCELLED = "Добавление отменено."
ADMIN_ADD_LOST = "Данные товара потерялись или категории нет. Начните добавление заново."

ORDER_NOT_FOUND = "Заказ не найден"

CUSTOMER_STATUS_CHANGED = "Заказ №{number}: {status}."

ERROR_GENERIC = "Что-то пошло не так. Попробуйте ещё раз."

CMD_START = "Открыть меню"
CMD_ADMIN = "Панель администратора"


def esc(value) -> str:
    return escape(str(value), quote=False)


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)
