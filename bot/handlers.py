from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from database.db import (
    register_user,
    get_user_count
)

router = Router()


@router.message(Command("start"))
async def start(message: Message):

    await register_user(message.from_user)

    await message.answer(
        "⚡ NEVPNBOT ULTRA MAX\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Добро пожаловать!\n\n"
        "Твой центр управления NeVPN.\n\n"
        "Выбери команду:\n\n"
        "/connect — VPN-подключение\n"
        "/status — состояние системы\n"
        "/profile — твой профиль\n"
        "/help — помощь"
    )


@router.message(Command("help"))
async def help_command(message: Message):

    await message.answer(
        "✦ NEVPNBOT HELP\n\n"
        "/start — главное меню\n"
        "/connect — подключение\n"
        "/status — состояние\n"
        "/profile — профиль\n"
        "/help — помощь"
    )


@router.message(Command("profile"))
async def profile(message: Message):

    user = message.from_user

    await message.answer(
        "✦ NEVPN PROFILE\n\n"
        f"ID: {user.id}\n"
        f"Username: @{user.username or 'не задан'}\n"
        f"Имя: {user.first_name}\n"
        "Статус: ACTIVE"
    )


@router.message(Command("status"))
async def status(message: Message):

    count = await get_user_count()

    await message.answer(
        "✦ NEVPN SYSTEM STATUS\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Telegram Core: ONLINE\n"
        "API: ONLINE\n"
        "Database: ONLINE\n"
        "WireGuard: NOT CONFIGURED\n\n"
        f"Пользователей: {count}\n\n"
        "VPN-туннель пока не активирован."
    )


@router.message(Command("connect"))
async def connect(message: Message):

    await message.answer(
        "🔐 NEVPN CONNECTION\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Система управления подключениями готова.\n\n"
        "Настоящий VPN-сервер пока не настроен.\n"
        "Поэтому рабочая конфигурация ещё не выдаётся."
    )
