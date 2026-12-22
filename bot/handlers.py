
import logging
import os

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)

from database.db import register_user, get_user_count

router = Router()
logger = logging.getLogger("nevpn.handlers")

GATEWAY_SECRET = os.getenv("GATEWAY_SECRET", "")
MAX_CONNECTIONS = int(
    os.getenv("GATEWAY_MAX_CONNECTIONS", "50")
)


def main_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔌 Подключиться",
                    callback_data="vpn_connect"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🌐 Серверы",
                    callback_data="vpn_servers"
                ),
                InlineKeyboardButton(
                    text="📊 Статистика",
                    callback_data="vpn_stats"
                )
            ],
            [
                InlineKeyboardButton(
                    text="👤 Мой профиль",
                    callback_data="vpn_profile"
                ),
                InlineKeyboardButton(
                    text="❓ Помощь",
                    callback_data="vpn_help"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔄 Главное меню",
                    callback_data="vpn_home"
                )
            ]
        ]
    )


def back_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ Главное меню",
                    callback_data="vpn_home"
                )
            ]
        ]
    )


def home_text():
    return (
        "⚡ NEVPN ULTRA MAX\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Добро пожаловать!\n\n"
        "Твой центр управления NeVPN.\n\n"
        "Выбери нужный раздел:"
    )


async def show_page(callback: CallbackQuery, text: str):
    try:
        await callback.answer()
    except Exception:
        logger.exception("Callback answer failed")

    try:
        if callback.message is None:
            return

        await callback.message.answer(
            text,
            reply_markup=back_keyboard()
        )

    except Exception:
        logger.exception("Could not display callback page")


@router.message(Command("start"))
async def start(message: Message):
    try:
        await register_user(message.from_user)

        await message.answer(
            home_text(),
            reply_markup=main_keyboard()
        )

    except Exception:
        logger.exception("Start command failed")
        await message.answer(
            "Не удалось открыть меню. Попробуй ещё раз."
        )


@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "❓ NEVPN HELP\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "/start — главное меню\n"
        "/connect — подключение\n"
        "/status — состояние системы\n"
        "/profile — твой профиль\n"
        "/help — помощь",
        reply_markup=back_keyboard()
    )


@router.message(Command("profile"))
async def profile(message: Message):
    user = message.from_user

    await message.answer(
        "👤 NEVPN PROFILE\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"ID: {user.id}\n"
        f"Username: @{user.username or 'не задан'}\n"
        f"Имя: {user.first_name or 'не задано'}\n"
        "Аккаунт: ACTIVE",
        reply_markup=back_keyboard()
    )


@router.message(Command("status"))
async def status(message: Message):
    try:
        count = await get_user_count()
    except Exception:
        logger.exception("Could not get user count")
        count = "недоступно"

    gateway_status = (
        "CONFIGURED" if GATEWAY_SECRET else "NOT CONFIGURED"
    )

    await message.answer(
        "📊 NEVPN SYSTEM STATUS\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Telegram Core: ONLINE\n"
        "API: ONLINE\n"
        f"Gateway Secret: {gateway_status}\n"
        f"Connection Limit: {MAX_CONNECTIONS}\n"
        "VPN Tunnel: NOT CONFIGURED\n\n"
        f"Пользователей: {count}",
        reply_markup=back_keyboard()
    )


@router.message(Command("connect"))
async def connect(message: Message):
    await message.answer(
        "🔐 NEVPN CONNECTION\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Gateway: подготовлен\n"
        "VPN Tunnel: NOT CONFIGURED\n\n"
        "Настоящий VPN-туннель пока не активирован.",
        reply_markup=back_keyboard()
    )


@router.callback_query(F.data == "vpn_home")
async def home_callback(callback: CallbackQuery):
    await show_page(
        callback,
        home_text()
    )


@router.callback_query(F.data == "vpn_connect")
async def connect_callback(callback: CallbackQuery):
    await show_page(
        callback,
        "🔐 NEVPN CONNECTION\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Gateway: подготовлен\n"
        "VPN Tunnel: NOT CONFIGURED\n\n"
        "Полноценное VPN-подключение пока не настроено."
    )


@router.callback_query(F.data == "vpn_servers")
async def servers_callback(callback: CallbackQuery):
    gateway_status = (
        "Настроен" if GATEWAY_SECRET else "Не настроен"
    )

    await show_page(
        callback,
        "🌐 NEVPN SERVERS\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Основной узел: Render\n"
        f"Gateway: {gateway_status}\n"
        "Транспорт: WebSocket\n"
        "VPN Tunnel: NOT CONFIGURED\n\n"
        "Сейчас работает один узел управления."
    )


@router.callback_query(F.data == "vpn_stats")
async def stats_callback(callback: CallbackQuery):
    try:
        count = await get_user_count()
    except Exception:
        logger.exception("Statistics query failed")
        count = "недоступно"

    await show_page(
        callback,
        "📊 NEVPN STATISTICS\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Пользователей: {count}\n"
        f"Лимит шлюза: {MAX_CONNECTIONS}\n"
        "Транспорт: WebSocket\n"
        "VPN-трафик: Не запущен\n"
        "Активные VPN-сессии: 0"
    )


@router.callback_query(F.data == "vpn_profile")
async def profile_callback(callback: CallbackQuery):
    user = callback.from_user

    await show_page(
        callback,
        "👤 NEVPN PROFILE\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"ID: {user.id}\n"
        f"Username: @{user.username or 'не задан'}\n"
        f"Имя: {user.first_name or 'не задано'}\n"
        "Аккаунт: ACTIVE"
    )


@router.callback_query(F.data == "vpn_help")
async def help_callback(callback: CallbackQuery):
    await show_page(
        callback,
        "❓ NEVPN HELP\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "🔌 Подключиться — состояние VPN.\n"
        "🌐 Серверы — информация об узлах.\n"
        "📊 Статистика — данные системы.\n"
        "👤 Профиль — данные аккаунта.\n\n"
        "VPN-туннель ещё предстоит настроить."
    )


@router.callback_query()
async def unknown_callback(callback: CallbackQuery):
    await show_page(
        callback,
        "Эта кнопка больше не поддерживается.\n"
        "Открой главное меню командой /start."
    )
