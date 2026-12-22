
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
                    text="🔌 Подключение",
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
                    text="👤 Профиль",
                    callback_data="vpn_profile"
                ),
                InlineKeyboardButton(
                    text="❓ Помощь",
                    callback_data="vpn_help"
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
        "Добро пожаловать!\n"
        "Центр управления NeVPN.\n\n"
        "Выбери нужный раздел:"
    )


async def acknowledge(callback: CallbackQuery):
    try:
        await callback.answer()
    except Exception as error:
        if "query is too old" in str(error).lower():
            logger.warning("Expired callback ignored")
        else:
            logger.exception("Callback acknowledgement failed")


async def send_page(callback, text, keyboard=None):
    try:
        if callback.message:
            chat_id = callback.message.chat.id
        else:
            chat_id = callback.from_user.id

        await callback.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=keyboard or back_keyboard()
        )

    except Exception:
        logger.exception("Failed to send callback page")


@router.message(Command("start"))
async def start(message: Message):
    try:
        await register_user(message.from_user)
    except Exception:
        logger.exception("User registration failed")

    await message.answer(
        home_text(),
        reply_markup=main_keyboard()
    )


@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "❓ NEVPN HELP\n\n"
        "/start — главное меню\n"
        "/connect — подключение\n"
        "/status — состояние системы\n"
        "/profile — профиль",
        reply_markup=back_keyboard()
    )


@router.message(Command("profile"))
async def profile(message: Message):
    user = message.from_user

    await message.answer(
        "👤 NEVPN PROFILE\n\n"
        f"ID: {user.id}\n"
        f"Username: @{user.username or 'не задан'}\n"
        f"Имя: {user.first_name or 'не задано'}\n"
        "Аккаунт: ACTIVE",
        reply_markup=back_keyboard()
    )


@router.message(Command("connect"))
async def connect(message: Message):
    await message.answer(
        "🔐 NEVPN CONNECTION\n\n"
        "Gateway: подготовлен\n"
        "VPN Tunnel: NOT CONFIGURED\n\n"
        "Полноценный VPN пока не активирован.",
        reply_markup=back_keyboard()
    )


@router.message(Command("status"))
async def status(message: Message):
    try:
        count = await get_user_count()
    except Exception:
        logger.exception("User count failed")
        count = "недоступно"

    await message.answer(
        "📊 NEVPN STATUS\n\n"
        "Telegram Core: ONLINE\n"
        "API: ONLINE\n"
        f"Gateway Secret: {'CONFIGURED' if GATEWAY_SECRET else 'NOT CONFIGURED'}\n"
        f"Connection Limit: {MAX_CONNECTIONS}\n"
        "VPN Tunnel: NOT CONFIGURED\n\n"
        f"Пользователей: {count}",
        reply_markup=back_keyboard()
    )


@router.callback_query(F.data == "vpn_home")
async def home_callback(callback: CallbackQuery):
    await acknowledge(callback)
    await send_page(
        callback,
        home_text(),
        main_keyboard()
    )


@router.callback_query()
async def button_handler(callback: CallbackQuery):
    await acknowledge(callback)

    data = callback.data

    if data == "vpn_connect":
        text = (
            "🔐 NEVPN CONNECTION\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "Gateway: подготовлен\n"
            "VPN Tunnel: NOT CONFIGURED\n\n"
            "Полноценный VPN-туннель ещё не запущен."
        )

    elif data == "vpn_servers":
        gateway = (
            "CONFIGURED" if GATEWAY_SECRET
            else "NOT CONFIGURED"
        )

        text = (
            "🌐 NEVPN SERVERS\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "Основной узел: Render\n"
            "Транспорт: WebSocket\n"
            f"Gateway: {gateway}\n"
            "VPN: NOT CONFIGURED\n\n"
            "Доступен один узел управления."
        )

    elif data == "vpn_stats":
        try:
            count = await get_user_count()
        except Exception:
            logger.exception("Statistics failed")
            count = "недоступно"

        text = (
            "📊 NEVPN STATISTICS\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Пользователей: {count}\n"
            f"Лимит соединений: {MAX_CONNECTIONS}\n"
            "Транспорт: WebSocket\n"
            "VPN-трафик: не запущен\n"
            "Активные VPN-сессии: 0"
        )

    elif data == "vpn_profile":
        user = callback.from_user

        text = (
            "👤 NEVPN PROFILE\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"ID: {user.id}\n"
            f"Username: @{user.username or 'не задан'}\n"
            f"Имя: {user.first_name or 'не задано'}\n"
            "Аккаунт: ACTIVE"
        )

    elif data == "vpn_help":
        text = (
            "❓ NEVPN HELP\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "🔌 Подключение — состояние VPN.\n"
            "🌐 Серверы — информация об узлах.\n"
            "📊 Статистика — данные системы.\n"
            "👤 Профиль — данные аккаунта."
        )

    else:
        text = (
            "Эта кнопка устарела.\n"
            "Отправь /start для нового меню."
        )

    await send_page(
        callback,
        text,
        back_keyboard()
    )
