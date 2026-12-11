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
BTN_DELIVERY = "Доставка"
BTN_PICKUP = "Самовывоз"
BTN_DECLINE = "Отказ"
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
CART_REMINDER = "«{shop}»: в корзине осталось {count} шт. на {total}. Заказ можно оформить в пару нажатий."
BTN_WEBAPP = "Открыть магазин"
BTN_SEARCH = "Поиск"
BTN_FAVORITES = "Избранное"
BTN_BONUS = "Бонусы"
BTN_REPEAT = "Повторить заказ"
SEARCH_ASK = "Что ищем? Напишите часть названия, например «пепп»."
SEARCH_EMPTY = "Ничего не нашлось по запросу «{query}»."
SEARCH_TITLE = "Нашлось по запросу «{query}»:"
FAVORITES_TITLE = "Избранное:"
FAVORITES_EMPTY = "В избранном пока пусто. Нажмите «☆ В избранное» на карточке товара."
BONUS_TITLE = "<b>Бонусы</b>\nБаланс: <b>{balance}</b>\nЗа каждый выданный заказ возвращаем {percent}% от суммы товаров. Списать можно до 50% следующего заказа."
REPEAT_DONE = "Добавлено в корзину: {count} поз. Что-то из прошлого заказа уже недоступно: {skipped} поз."
REPEAT_NOTHING = "Из прошлого заказа сейчас ничего нельзя заказать."
REPEAT_NO_ORDERS = "Заказов пока нет, повторять нечего."
BONUS_ACCRUED = "Начислено бонусов: {bonus}. Баланс: {balance}."
BTN_FAV_ON = "☆ В избранное"
BTN_FAV_OFF = "★ В избранном"
BTN_PICK_DONE = "Добавить в корзину"
PICK_TITLE = "<b>{title}</b>\n\n{groups}\n\nИтого за штуку: <b>{price}</b>"
PICK_GROUP = "{title}: {chosen}"
PICK_NOTHING = "не выбрано"
PICK_NOTHING_REQUIRED = "выберите"
PICK_INVALID = "Выберите обязательные варианты."
PICK_OPTION_GONE = "Этого варианта больше нет."
PAY_LABELS = {"cod": "при получении", "card": "картой онлайн", "stars": "Telegram Stars"}
PAY_BUTTONS = {"cod": "Оплата при получении", "card": "Картой онлайн", "stars": "Telegram Stars"}
BTN_PROMO = "Промокод"
BTN_PROMO_OFF = "Убрать промокод {code}"
BTN_BONUS_ON = "Списать бонусы"
BTN_BONUS_OFF = "Бонусы списаны ✓"
PROMO_ASK = "Введите промокод."
PROMO_ERRORS = {
    "unknown": "Такого промокода нет.",
    "inactive": "Промокод отключён.",
    "expired": "Срок промокода истёк.",
    "used_up": "Промокод уже использован.",
    "too_small": "Для этого промокода сумма заказа слишком мала.",
}
BONUS_NONE = "Списывать пока нечего."
PAY_NOT_CONFIGURED = "Оплата картой пока не настроена. Выберите другой способ."
PAY_FAILED = "Не удалось выставить счёт. Заказ не создан, попробуйте ещё раз."
PAY_WAITING = "Заказ <b>№{number}</b> создан. Оплатите счёт ниже, после оплаты заказ уйдёт в работу."
PAY_DONE = "Оплата получена. Заказ <b>№{number}</b> принят."
PAY_REFUSED = "Заказ уже недоступен для оплаты."
PAY_LATE_BUYER = "Оплата по заказу №{number} получена, но заказ уже закрыт. Мы вернём деньги, магазин свяжется с вами."
PAY_LATE_ADMIN = (
    "<b>Оплата без открытого заказа №{number}</b>\n"
    "Сумма: {amount} ({currency}, для RUB в копейках)\n"
    "Charge id: <code>{charge}</code>\n"
    "Деньги списаны, вернуть их нужно вручную."
)
FAV_ADDED = "Добавлено в избранное"
FAV_REMOVED = "Убрано из избранного"

CART_TITLE = "Корзина"
CART_EMPTY = "Корзина пуста."
CART_LINE = "{title} × {qty} = {sum}"
CART_TOTAL = "Итого: <b>{total}</b> ({count} шт.)"

CHECKOUT_NAME = "Как вас зовут?"
CHECKOUT_NAME_BAD = "Имя слишком короткое. Напишите имя ещё раз."
CHECKOUT_PHONE = "Телефон для связи. Можно отправить кнопкой ниже или написать вручную."
CHECKOUT_PHONE_BAD = "Не похоже на номер. Нужно 10-15 цифр, например +7 912 345-67-89."
CHECKOUT_COMMENT = "Комментарий к заказу: адрес, время, пожелания. Или пропустите."
CHECKOUT_CONFIRM = (
    "<b>Проверьте заказ</b>\n\n{body}\n\n"
    "Имя: {name}\nТелефон: {phone}\nКомментарий: {comment}\n\n"
    "Способ: {delivery}\nАдрес: {address}\n"
    "Товары: {goods}\nДоставка: {fee}{extras}\nИтого: <b>{total}</b>"
)
DELIVERY_PICKUP = "самовывоз"
DELIVERY_DELIVERY = "доставка"
CHECKOUT_DELIVERY = "Как получить заказ?"
CHECKOUT_ADDRESS = "Адрес доставки: улица, дом, квартира, подъезд."
CHECKOUT_ADDRESS_SHORT = "Адрес слишком короткий. Напишите улицу и дом."
PICKUP_DISABLED = "Самовывоз сейчас недоступен."
ORDER_TOO_SMALL = "Минимальная сумма заказа {minimum}. Сейчас в корзине {total}."
CHECKOUT_CANCELLED = "Оформление отменено."

ORDER_CREATED = (
    "Заказ <b>№{number}</b> принят.\n\n{body}\n\n"
    "Товары: {goods}\nДоставка: {fee}{extras}\nИтого: <b>{total}</b>\n"
    "Способ: {delivery}\nАдрес: {address}\n"
    "Мы свяжемся по телефону {phone}."
)
ORDER_SKIPPED = "—"

ADMIN_NEW_ORDER = (
    "<b>Новый заказ №{number}</b>\n\n{body}\n\n"
    "Товары: {goods}\nДоставка: {fee}{extras}\nИтого: <b>{total}</b>\n"
    "Способ: {delivery}\nАдрес: {address}\n"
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
ADMIN_QUEUE_TITLE = "Заказы:"
ADMIN_QUEUE_EMPTY = "Заказов с таким статусом нет."
ADMIN_ORDER_CARD = (
    "<b>Заказ №{number}</b> · {date}\n\n{body}\n\n"
    "Товары: {goods}\nДоставка: {fee}{extras}\nИтого: <b>{total}</b>\n"
    "Способ: {delivery}\nАдрес: {address}\n"
    "Имя: {name}\nТелефон: {phone}\nКомментарий: {comment}\n"
    "Статус: {status}"
)
BTN_QUEUE_NEW = "Новые"
BTN_QUEUE_ACCEPTED = "Принятые"
BTN_QUEUE_READY = "Готовые"
BTN_QUEUE_ALL = "Все"
BTN_ADMIN_STATS = "Сводка за день"
ADMIN_STATS = (
    "<b>Сегодня</b>\n"
    "Заказов: {orders}\n"
    "Выручка по выданным: <b>{revenue}</b>\n"
    "Средний чек: {average}"
)
BTN_ADMIN_PRICE = "Цена"
BTN_ADMIN_DESCRIPTION = "Описание"
BTN_ADMIN_CATEGORY = "Категория"
BTN_ADMIN_DELETE = "Удалить"
ADMIN_EDIT_PRICE = "Новая цена в рублях, например 459 или 459.50"
ADMIN_EDIT_DESCRIPTION = "Новое описание товара (до 400 символов)"
ADMIN_EDIT_SAVED = "Сохранено: {title}."
ADMIN_EDIT_BAD = "Не понял значение, попробуйте ещё раз."
ADMIN_DELETE_ORDERED = "Товар уже был в заказах, поэтому скрыт, а не удалён."
ADMIN_DELETED = "Товар удалён."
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
BTN_ADMIN_PHOTO = "Фото"
BTN_ADMIN_ADD_PHOTO = "Добавить фото"
BTN_ADMIN_HOME = "В админку"
ADMIN_PHOTO_ASK = "Пришлите фото товара «{title}» одним сообщением (как фото, не файлом)."
ADMIN_PHOTO_BAD = "Нужно фото. Пришлите картинку или отмените."
ADMIN_ADD_LOST = "Данные товара потерялись или категории нет. Начните добавление заново."

BTN_ADMIN_PROMOS = "Промокоды"
BTN_ADMIN_CAST = "Рассылка"
BTN_ADMIN_WEB = "Веб-панель"
BTN_ADMIN_OPTIONS = "Варианты"
BTN_PROMO_NEW = "Новый промокод"
BTN_CAST_SEND = "Отправить {count}"
BTN_OPTIONS_CLEAR = "Убрать все варианты"
BTN_PROMO_TOGGLE = "{mark} {code}"
ADMIN_PROMOS_TITLE = "<b>Промокоды</b>\n\n{lines}"
ADMIN_PROMOS_EMPTY = "Промокодов пока нет."
ADMIN_PROMO_LINE = "{code} · {value} · использован {used}{limit}{state}"
ADMIN_PROMO_ASK = (
    "Новый промокод одной строкой:\n"
    "<code>ЛЕТО10 10%</code> скидка 10%\n"
    "<code>WELCOME 200 min=1000 uses=50 days=30</code> 200 ₽, от 1000 ₽, 50 раз, 30 дней"
)
ADMIN_PROMO_BAD = "Не понял. Нужно: КОД (3-20 букв и цифр), скидка (10% или сумма в рублях), затем по желанию min= uses= days=."
ADMIN_PROMO_EXISTS = "Такой промокод уже есть."
ADMIN_PROMO_SAVED = "Промокод {code} создан."
ADMIN_CAST_ASK = "Пришлите текст рассылки или фото с подписью. Её получат все, кто писал боту."
ADMIN_CAST_BAD = "Нужен текст или фото с подписью."
ADMIN_CAST_PREVIEW = "Так увидят клиенты:\n\n{text}\n\nПолучателей: {count}."
ADMIN_CAST_STARTED = "Рассылка пошла. Сообщу, когда закончится."
ADMIN_CAST_DONE = "Рассылка завершена. Доставлено: {sent}, не дошло: {failed}."
ADMIN_CAST_LOST = "Текст рассылки потерялся, начните заново."
ADMIN_OPTIONS_TITLE = "<b>Варианты: {title}</b>\n\n{groups}"
ADMIN_OPTIONS_NONE = "Вариантов нет."
ADMIN_OPTIONS_ASK = (
    "Одна группа одной строкой:\n"
    "<code>Размер*: 30 см, 40 см +100, 50 см +200</code> звёздочка: обязательный выбор одного\n"
    "<code>Добавки+: Сыр +50, Бекон +80</code> плюс: можно выбрать несколько\n"
    "Цифры после «+» это рубли к цене товара."
)
ADMIN_OPTIONS_BAD = "Не понял. Формат: Название*: вариант, вариант +цена"
ADMIN_OPTIONS_SAVED = "Группа «{title}» добавлена."
ADMIN_OPTIONS_CLEARED = "Варианты убраны."
ADMIN_WEB_OFF = "Веб-панель выключена: задайте WEBAPP_URL в .env."
ADMIN_WEB_LINK = "Одноразовая ссылка на панель, действует 10 минут:\n{url}"
ORDER_NOT_FOUND = "Заказ не найден"

CUSTOMER_STATUS_CHANGED = "Заказ №{number}: {status}."

ERROR_GENERIC = "Что-то пошло не так. Попробуйте ещё раз."

CMD_START = "Открыть меню"
CMD_ADMIN = "Панель администратора"


def esc(value) -> str:
    return escape(str(value), quote=False)


def order_extras(discount_kop: int, promo_code: str | None, bonus_kop: int, payment: str) -> str:
    """Lines between the delivery fee and the total. Starts with a newline, so it glues onto '{fee}'."""
    from bot.money import format_price

    lines = []
    if discount_kop:
        code = f" ({esc(promo_code)})" if promo_code else ""
        lines.append(f"Скидка{code}: −{format_price(discount_kop)}")
    if bonus_kop:
        lines.append(f"Бонусы: −{format_price(bonus_kop)}")
    lines.append(f"Оплата: {PAY_LABELS.get(payment, payment)}")
    return "".join(f"\n{line}" for line in lines)


def line_title(title: str, chosen: str = "") -> str:
    """'Пепперони (40 см, Сыр)', escaped: the form of a cart or order line."""
    return f"{esc(title)} ({esc(chosen)})" if chosen else esc(title)


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)
