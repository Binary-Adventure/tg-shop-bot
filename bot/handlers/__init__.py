from aiogram import Router

from bot.handlers import admin, admin_shop, browse, cart, catalog, checkout, orders, payment, start

# admin goes before checkout: the checkout state filters match any text, /admin must not become a customer name
routers: list[Router] = [
    start.router,
    admin_shop.router,
    admin.router,
    browse.router,
    catalog.router,
    cart.router,
    checkout.router,
    payment.router,
    orders.router,
]
