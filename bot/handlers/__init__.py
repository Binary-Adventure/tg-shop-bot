from aiogram import Router

from bot.handlers import admin, cart, catalog, checkout, orders, start

routers: list[Router] = [
    start.router,
    catalog.router,
    cart.router,
    checkout.router,
    orders.router,
    admin.router,
]
