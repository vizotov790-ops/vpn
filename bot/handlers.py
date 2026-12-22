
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
                    text="🔄 Обновить",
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
        "Добро пожаловать в NeVPN!\n\n"
        "Панель управления сервером.\n\n"
        "Выбери нужный раздел ниже."
    )


@router.message(Command("start"))
async def start(message: Message):
    await register_user(message.from_user)

    await message.answer(
        home_text(),
        reply_markup=main_keyboard()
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
        "/help — помощь\n\n"
        "Для подключения настоящего VPN "
        "ещё требуется настроить сетевой туннель.",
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
    count = await get_user_count()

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
        f"Пользователей: {count}\n\n"
        "Внимание: шлюз пока не является "
        "полноценным VPN-сервером.",
        reply_markup=back_keyboard()
    )


@router.message(Command("connect"))
async def connect(message: Message):
    await message.answer(
        "🔐 NEVPN CONNECTION\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Шлюз управления подготовлен.\n\n"
        "Настоящий VPN-туннель пока не настроен.\n"
        "Рабочую VPN-конфигурацию пока выдать нельзя.\n\n"
        "Мы продолжаем разработку сетевого модуля.",
        reply_markup=back_keyboard()
    )


@router.callback_query(F.data == "vpn_home")
async def home_callback(callback: CallbackQuery):
    await callback.answer()
    await callback.message.edit_text(
        home_text(),
        reply_markup=main_keyboard()
    )


@router.callback_query(F.data == "vpn_connect")
async def connect_callback(callback: CallbackQuery):
    await callback.answer()

    await callback.message.edit_text(
        "🔐 NEVPN CONNECTION\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Шлюз управления подготовлен.\n\n"
        "VPN-туннель: NOT CONFIGURED\n\n"
        "Пока нельзя подключить устройство "
        "как к полноценному VPN.\n\n"
        "Следующий этап — разработка "
        "сетевого транспортного модуля.",
        reply_markup=back_keyboard()
    )


@router.callback_query(F.data == "vpn_servers")
async def servers_callback(callback: CallbackQuery):
    await callback.answer()

    gateway_status = (
        "Настроен" if GATEWAY_SECRET else "Не настроен"
    )

    await callback.message.edit_text(
        "🌐 NEVPN SERVERS\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Основной узел: Render\n"
        f"Gateway: {gateway_status}\n"
        "Транспорт: WebSocket\n"
        "VPN: Не активирован\n\n"
        "Сейчас используется один узел "
        "управления. Полноценный VPN-сервер "
        "ещё предстоит настроить.",
        reply_markup=back_keyboard()
    )


@router.callback_query(F.data == "vpn_stats")
async def stats_callback(callback: CallbackQuery):
    await callback.answer()

    count = await get_user_count()

    await callback.message.edit_text(
        "📊 NEVPN STATISTICS\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Пользователей: {count}\n"
        f"Лимит шлюза: {MAX_CONNECTIONS}\n"
        "Транспорт: WebSocket\n"
        "VPN-трафик: Не запущен\n"
        "Активные VPN-сессии: 0",
        reply_markup=back_keyboard()
    )


@router.callback_query(F.data == "vpn_profile")
async def profile_callback(callback: CallbackQuery):
    await callback.answer()

    user = callback.from_user

    await callback.message.edit_text(
        "👤 NEVPN PROFILE\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"ID: {user.id}\n"
        f"Username: @{user.username or 'не задан'}\n"
        f"Имя: {user.first_name or 'не задано'}\n"
        "Аккаунт: ACTIVE",
        reply_markup=back_keyboard()
    )


@router.callback_query(F.data == "vpn_help")
async def help_callback(callback: CallbackQuery):
    await callback.answer()

    await callback.message.edit_text(
        "❓ NEVPN HELP\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "🔌 Подключиться — состояние VPN.\n"
        "🌐 Серверы — информация об узлах.\n"
        "📊 Статистика — данные системы.\n"
        "👤 Профиль — данные аккаунта.\n\n"
        "Для настоящего VPN ещё нужен "
        "рабочий сетевой туннель.",
        reply_markup=back_keyboard()
    )
