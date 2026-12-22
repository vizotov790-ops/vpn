
import logging
from datetime import datetime, timezone

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)

from server_core import server_core


from database.db import (
    register_user,
    is_admin,
    get_user_count,
    get_subscription,
    grant_subscription,
    revoke_subscription
)


router = Router()
logger = logging.getLogger("nevpn.handlers")


PLANS = {
    "7": ("START", 7),
    "30": ("BASIC", 30),
    "90": ("PRO", 90),
    "180": ("ULTRA", 180),
    "365": ("MAX", 365)
}


class SubscriptionStates(StatesGroup):
    waiting_user_id = State()
    waiting_revoke_id = State()
    waiting_device_name = State()


def button(text, callback):
    return InlineKeyboardButton(
        text=text,
        callback_data=callback
    )


def main_keyboard(admin=False):
    buttons = []

    if admin:
        buttons.append([
            button("⚙️ Админ-панель", "admin_panel")
        ])

    buttons.extend([
        [button("🔐 Подключить VPN", "vpn_connect")],
        [button("🎫 Моя подписка", "sub_my")],
        [
            InlineKeyboardButton(
                text="💎 Купить подписку",
                url="https://t.me/fuckanomalsky"
            )
        ],
        [button("❓ Помощь", "sub_help")]
    ])

    return InlineKeyboardMarkup(
        inline_keyboard=buttons
    )


def admin_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [button("🎫 Выдать подписку", "admin_grant")],
            [button("🔄 Продлить подписку", "admin_extend")],
            [button("🚫 Отозвать подписку", "admin_revoke")],
            [button("📊 Статистика", "admin_stats")],
            [button("⬅️ Главное меню", "sub_home")]
        ]
    )


def plan_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [button("START · 7 дней", "plan_7")],
            [button("BASIC · 30 дней", "plan_30")],
            [button("PRO · 90 дней", "plan_90")],
            [button("ULTRA · 180 дней", "plan_180")],
            [button("MAX · 365 дней", "plan_365")],
            [button("⬅️ Назад", "admin_panel")]
        ]
    )


def back_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [button("⬅️ Главное меню", "sub_home")]
        ]
    )


def format_date(timestamp):
    return datetime.fromtimestamp(
        timestamp,
        timezone.utc
    ).strftime("%d.%m.%Y %H:%M UTC")


async def safe_answer(callback):
    try:
        await callback.answer()
    except Exception:
        logger.warning("Callback acknowledgement failed")


async def check_admin(user_id):
    return await is_admin(user_id)


async def show_home(message):
    admin = await check_admin(message.from_user.id)

    await message.answer(
        "⚡ NEVPN ULTRA MAX\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "Добро пожаловать!\n"
        "Центр управления NeVPN.\n\n"
        "Выбери нужный раздел:",
        reply_markup=main_keyboard(admin)
    )


@router.message(Command("start"))
async def start(message: Message, state: FSMContext):
    await state.clear()
    await register_user(message.from_user)
    await show_home(message)


@router.message(Command("admin"))
async def admin_command(message: Message):
    if not await check_admin(message.from_user.id):
        await message.answer("⛔ Доступ запрещён.")
        return

    await message.answer(
        "⚙️ NEVPN ADMIN PANEL\n\n"
        "Выбери действие:",
        reply_markup=admin_keyboard()
    )


@router.message(Command("cancel"))
async def cancel_command(message: Message, state: FSMContext):
    await state.clear()
    await show_home(message)


@router.callback_query(F.data == "sub_home")
async def home_callback(callback: CallbackQuery, state: FSMContext):
    await safe_answer(callback)
    await state.clear()

    admin = await check_admin(callback.from_user.id)

    await callback.message.answer(
        "⚡ NEVPN ULTRA MAX\n\nГлавное меню:",
        reply_markup=main_keyboard(admin)
    )


@router.callback_query(F.data == "admin_panel")
async def admin_panel(callback: CallbackQuery, state: FSMContext):
    await safe_answer(callback)
    await state.clear()

    if not await check_admin(callback.from_user.id):
        await callback.message.answer("⛔ Доступ запрещён.")
        return

    await callback.message.answer(
        "⚙️ NEVPN ADMIN PANEL\n\n"
        "Управление подписками:",
        reply_markup=admin_keyboard()
    )


@router.callback_query(F.data.in_({"admin_grant", "admin_extend"}))
async def admin_grant(callback: CallbackQuery, state: FSMContext):
    await safe_answer(callback)

    if not await check_admin(callback.from_user.id):
        await callback.message.answer("⛔ Доступ запрещён.")
        return

    await state.set_state(
        SubscriptionStates.waiting_user_id
    )

    action = (
        "выдачи" if callback.data == "admin_grant"
        else "продления"
    )

    await callback.message.answer(
        f"🎫 ЭТАП {action.upper()}\n\n"
        "Отправь Telegram ID пользователя.\n\n"
        "Для отмены отправь /cancel"
    )


@router.message(SubscriptionStates.waiting_user_id)
async def receive_user_id(message: Message, state: FSMContext):
    if not await check_admin(message.from_user.id):
        await state.clear()
        await message.answer("⛔ Доступ запрещён.")
        return

    if not message.text or not message.text.strip().isdigit():
        await message.answer("❌ Отправь числовой Telegram ID.")
        return

    user_id = int(message.text.strip())

    if user_id <= 0:
        await message.answer("❌ Некорректный ID.")
        return

    await state.update_data(target_user_id=user_id)

    await message.answer(
        f"👤 Пользователь: {user_id}\n\n"
        "Выбери тариф:",
        reply_markup=plan_keyboard()
    )


@router.callback_query(F.data.startswith("plan_"))
async def select_plan(callback: CallbackQuery, state: FSMContext):
    await safe_answer(callback)

    if not await check_admin(callback.from_user.id):
        await state.clear()
        await callback.message.answer("⛔ Доступ запрещён.")
        return

    data = await state.get_data()
    user_id = data.get("target_user_id")

    if not user_id:
        await callback.message.answer(
            "Сначала укажи Telegram ID.",
            reply_markup=admin_keyboard()
        )
        return

    key = callback.data.replace("plan_", "")

    if key not in PLANS:
        await callback.message.answer("❌ Неизвестный тариф.")
        return

    plan, days = PLANS[key]

    try:
        expires_at = await grant_subscription(
            user_id,
            plan,
            days,
            callback.from_user.id
        )

        await state.clear()

        await callback.message.answer(
            "✅ ПОДПИСКА АКТИВИРОВАНА\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Пользователь: {user_id}\n"
            f"Тариф: {plan}\n"
            f"Добавлено дней: {days}\n"
            f"Действует до: {format_date(expires_at)}",
            reply_markup=admin_keyboard()
        )

        try:
            await callback.bot.send_message(
                user_id,
                "🎉 ТЕБЕ ВЫДАНА NEVPN ПОДПИСКА!\n\n"
                f"Тариф: {plan}\n"
                f"Срок: {days} дней\n"
                f"Действует до: {format_date(expires_at)}"
            )
        except Exception:
            logger.warning(
                "User notification failed: %s",
                user_id
            )

    except Exception:
        logger.exception("Subscription grant failed")
        await callback.message.answer(
            "❌ Ошибка выдачи подписки. Проверь Render Logs."
        )


@router.callback_query(F.data == "admin_revoke")
async def admin_revoke(callback: CallbackQuery, state: FSMContext):
    await safe_answer(callback)

    if not await check_admin(callback.from_user.id):
        await callback.message.answer("⛔ Доступ запрещён.")
        return

    await state.set_state(
        SubscriptionStates.waiting_revoke_id
    )

    await callback.message.answer(
        "🚫 ОТЗЫВ ПОДПИСКИ\n\n"
        "Отправь Telegram ID пользователя.\n"
        "Для отмены отправь /cancel"
    )


@router.message(SubscriptionStates.waiting_revoke_id)
async def receive_revoke_id(message: Message, state: FSMContext):
    if not await check_admin(message.from_user.id):
        await state.clear()
        await message.answer("⛔ Доступ запрещён.")
        return

    if not message.text or not message.text.strip().isdigit():
        await message.answer("❌ Отправь числовой Telegram ID.")
        return

    user_id = int(message.text.strip())

    result = await revoke_subscription(
        user_id,
        message.from_user.id
    )

    await state.clear()

    if result:
        await message.answer(
            f"✅ Подписка пользователя {user_id} отозвана.",
            reply_markup=admin_keyboard()
        )

        try:
            await message.bot.send_message(
                user_id,
                "⚠️ Твоя NEVPN подписка была отозвана."
            )
        except Exception:
            logger.warning(
                "Revocation notification failed: %s",
                user_id
            )
    else:
        await message.answer(
            "Подписка не найдена или уже не активна.",
            reply_markup=admin_keyboard()
        )


@router.callback_query(F.data == "admin_stats")
async def admin_stats(callback: CallbackQuery):
    await safe_answer(callback)

    if not await check_admin(callback.from_user.id):
        await callback.message.answer("⛔ Доступ запрещён.")
        return

    count = await get_user_count()

    await callback.message.answer(
        "📊 NEVPN STATISTICS\n\n"
        f"Пользователей: {count}\n"
        "Оплата: DISABLED\n"
        "Выдача подписок: MANUAL",
        reply_markup=admin_keyboard()
    )


@router.callback_query(F.data == "vpn_connect")
async def vpn_connect(callback: CallbackQuery, state: FSMContext):
    await safe_answer(callback)

    # Check status AND expiration before asking for a device name.
    access = await server_core.check_access(callback.from_user.id)

    if not access.get("allowed"):
        reasons = {
            "subscription_not_found": "У тебя пока нет подписки.",
            "subscription_inactive": "Твоя подписка сейчас не активна.",
            "subscription_expired": "Срок твоей подписки закончился."
        }
        reason = reasons.get(
            access.get("reason"),
            "Для подключения нужна действующая подписка."
        )
        await state.clear()
        await callback.message.answer(
            "🔒 ДОСТУП ЗАКРЫТ\n\n"
            f"{reason}\n"
            "Свяжись с администратором для получения доступа.",
            reply_markup=back_keyboard()
        )
        return

    clients = await server_core.get_clients(callback.from_user.id)
    usable_clients = [
        item for item in clients
        if item.get("status") in ("pending", "active")
    ]

    if len(usable_clients) >= 5:
        lines = [
            f"• {item.get('client_name', 'Устройство')} — "
            f"{item.get('status', 'unknown')}"
            for item in usable_clients
        ]
        await callback.message.answer(
            "📱 ЛИМИТ УСТРОЙСТВ ДОСТИГНУТ\n\n"
            "У тебя уже зарегистрировано 5 устройств.\n"
            + "\n".join(lines)
            + "\n\nЧтобы добавить новое, сначала потребуется отозвать старое.",
            reply_markup=back_keyboard()
        )
        return

    await state.set_state(SubscriptionStates.waiting_device_name)
    await callback.message.answer(
        "✅ ПОДПИСКА АКТИВНА\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Тариф: {access.get('plan', 'ACTIVE')}\n"
        f"Устройств: {len(usable_clients)}/5\n\n"
        "Отправь название устройства для нового ключа "
        "(например: Android или Телефон).\n\n"
        "Для отмены отправь /cancel."
    )


@router.message(SubscriptionStates.waiting_device_name)
async def receive_device_name(message: Message, state: FSMContext):
    if not message.text or not message.text.strip():
        await message.answer("❌ Отправь название устройства текстом.")
        return

    device_name = message.text.strip()
    if len(device_name) > 64:
        await message.answer("❌ Название слишком длинное. Максимум 64 символа.")
        return

    # Re-check subscription at the moment the device is registered.
    access = await server_core.check_access(message.from_user.id)
    if not access.get("allowed"):
        await state.clear()
        await message.answer(
            "🔒 Подписка больше не активна. VPN-ключ не создан.",
            reply_markup=back_keyboard()
        )
        return

    try:
        client = await server_core.register_client(
            message.from_user.id,
            device_name
        )
        await state.clear()

        await message.answer(
            "✅ УСТРОЙСТВО ЗАРЕГИСТРИРОВАНО\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Название: {client.get('client_name', device_name)}\n"
            f"Устройств: не более 5\n"
            f"Статус: {client.get('status', 'pending')}\n\n"
            "Запись устройства сохранена. Ссылка для Happ появится "
            "после подключения и проверки Xray VPN-сервера. "
            "Пока это ещё не готовый VPN-ключ.",
            reply_markup=back_keyboard()
        )

    except ValueError as exc:
        await state.clear()
        await message.answer(
            f"❌ Не удалось добавить устройство: {exc}",
            reply_markup=back_keyboard()
        )
    except PermissionError:
        await state.clear()
        await message.answer(
            "🔒 Для создания устройства нужна активная подписка.",
            reply_markup=back_keyboard()
        )
    except Exception:
        logger.exception("VPN device registration failed")
        await state.clear()
        await message.answer(
            "❌ Ошибка регистрации устройства. Проверь Render Logs.",
            reply_markup=back_keyboard()
        )


@router.callback_query(F.data == "sub_my")
async def my_subscription(callback: CallbackQuery):
    await safe_answer(callback)

    subscription = await get_subscription(
        callback.from_user.id
    )

    if not subscription:
        text = (
            "🎫 МОЯ ПОДПИСКА\n\n"
            "У тебя пока нет подписки.\n"
            "Для приобретения нажми «Купить подписку»."
        )

    elif subscription["status"] == "active":
        text = (
            "🎫 МОЯ ПОДПИСКА\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Тариф: {subscription['plan']}\n"
            "Статус: ACTIVE\n"
            f"Действует до: {format_date(subscription['expires_at'])}"
        )

    elif subscription["status"] == "expired":
        text = (
            "🎫 МОЯ ПОДПИСКА\n\n"
            f"Тариф: {subscription['plan']}\n"
            "Статус: EXPIRED"
        )

    else:
        text = (
            "🎫 МОЯ ПОДПИСКА\n\n"
            f"Тариф: {subscription['plan']}\n"
            "Статус: REVOKED"
        )

    await callback.message.answer(
        text,
        reply_markup=back_keyboard()
    )


@router.callback_query(F.data == "sub_help")
async def help_callback(callback: CallbackQuery):
    await safe_answer(callback)

    await callback.message.answer(
        "❓ NEVPN HELP\n\n"
        "🔐 Подключить VPN — проверка подписки.\n"
        "🎫 Моя подписка — просмотр срока действия.\n"
        "💎 Купить подписку — связь с администратором.\n"
        "/start — главное меню.",
        reply_markup=back_keyboard()
    )
