from aiogram import Router

from bot.handlers import admin, cart, catalog, checkout, orders, start

# admin goes before checkout: the checkout state filters match any text, /admin must not become a customer name
routers: list[Router] = [
    start.router,
    admin.router,
    catalog.router,
    cart.router,
    checkout.router,
    orders.router,
]
