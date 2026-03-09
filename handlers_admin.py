# handlers_admin.py
import asyncio
from datetime import datetime, timedelta
import csv
import io
import os
import shutil
from aiogram import types
from aiogram.dispatcher import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, InputFile

import database as db
from states import *
from keyboards import *
from utils import is_admin, is_tech_admin
from config import ADMIN_IDS, TECH_ADMIN_IDS, BACKUP_PATH, DB_NAME, TASK_REWARD, HUNT_777_BROADCAST, REFERRAL_REWARD
from loader import bot, dp

# -------------------- АДМИН-ПАНЕЛЬ --------------------
@dp.message_handler(commands=['admin'])
async def admin_panel(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Доступ запрещен")
        return
    keyboard = get_admin_panel_keyboard()
    await message.answer(
        "🛠 <b>Административная панель</b>\n\n"
        "Выберите действие:",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.callback_query_handler(lambda c: c.data == 'admin_stats')
async def admin_stats(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    stats = db.get_user_stats()
    text = get_stats_text(
        stats['total_users'],
        stats['total_stars'],
        stats['total_channels'],
        stats['total_referrals'],
        stats['total_earned_refs']
    )
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=get_back_to_menu_keyboard())

# -------------------- УПРАВЛЕНИЕ КАНАЛАМИ --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_channels')
async def admin_channels_menu(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    channels = db.get_channels()
    text = "📋 <b>Управление каналами</b>\n\n"
    if channels:
        for ch in channels:
            ch_id, channel_id, username, link, ctype, required, deadline, max_sub, cur_sub = ch
            status = "🔴 обязательный" if required else "🟢 задание"
            deadline_str = f" до {deadline}" if deadline else ""
            limit_str = f" лимит {cur_sub}/{max_sub}" if max_sub > 0 else ""
            text += f"• {username or channel_id} ({status}{deadline_str}{limit_str})\n"
    else:
        text += "Нет каналов\n"
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("➕ Добавить канал", callback_data="admin_add_channel"),
        InlineKeyboardButton("🗑 Удалить канал", callback_data="admin_del_channel"),
        InlineKeyboardButton("📊 Статистика канала", callback_data="admin_channel_stats"),
        InlineKeyboardButton("◀️ Назад", callback_data="admin")
    )
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'admin_add_channel')
async def admin_add_channel_start(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        "➕ <b>Добавление канала</b>\n\n"
        "Введите username канала (например @channel):",
        parse_mode='HTML'
    )
    await AdminAddChannel.waiting_for_username.set()

@dp.message_handler(state=AdminAddChannel.waiting_for_username)
async def admin_add_channel_username(message: types.Message, state: FSMContext):
    username = message.text.strip()
    if not username.startswith('@'):
        username = '@' + username
    await state.update_data(username=username)
    await message.answer(
        "Введите срок действия задания (в часах) или 0, если бессрочно:"
    )
    await AdminAddChannel.waiting_for_deadline.set()

@dp.message_handler(state=AdminAddChannel.waiting_for_deadline)
async def admin_add_channel_deadline(message: types.Message, state: FSMContext):
    try:
        hours = int(message.text.strip())
        if hours < 0:
            raise ValueError
    except:
        await message.answer("❌ Введите целое число часов (0 для бессрочно)")
        return
    deadline = None
    if hours > 0:
        deadline = datetime.now() + timedelta(hours=hours)
    await state.update_data(deadline=deadline)
    await message.answer(
        "Введите максимальное количество подписчиков (0 = без лимита):"
    )
    await AdminAddChannel.waiting_for_max_subscribers.set()

@dp.message_handler(state=AdminAddChannel.waiting_for_max_subscribers)
async def admin_add_channel_max_sub(message: types.Message, state: FSMContext):
    try:
        max_sub = int(message.text.strip())
        if max_sub < 0:
            raise ValueError
    except:
        await message.answer("❌ Введите целое число (0 = без лимита)")
        return
    data = await state.get_data()
    username = data['username']
    deadline = data['deadline']
    try:
        chat = await bot.get_chat(username)
        chat_member = await bot.get_chat_member(chat.id, bot.id)
        if chat_member.status not in ['administrator', 'creator']:
            await message.answer("❌ Бот не администратор в этом канале")
            await state.finish()
            return
        db.add_channel(
            channel_id=str(chat.id),
            channel_username=username,
            channel_type='public',
            channel_link=f"https://t.me/{chat.username}" if chat.username else None,
            is_required=False,
            deadline=deadline,
            max_subscribers=max_sub
        )
        db.log_admin_action(
            message.from_user.id,
            message.from_user.username,
            "add_channel",
            details=f"Канал {username}, срок {deadline}, лимит {max_sub}"
        )
        await message.answer(f"✅ Канал {username} добавлен!")
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")
    await state.finish()
    await admin_panel(message)

@dp.callback_query_handler(lambda c: c.data == 'admin_del_channel')
async def admin_del_channel_start(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        "🗑 <b>Удаление канала</b>\n\n"
        "Введите username канала для удаления:",
        parse_mode='HTML'
    )
    await AdminDeleteChannel.waiting_for_username.set()

@dp.message_handler(state=AdminDeleteChannel.waiting_for_username)
async def admin_del_channel_username(message: types.Message, state: FSMContext):
    username = message.text.strip()
    if not username.startswith('@'):
        username = '@' + username
    channel = db.get_channel_by_username(username)
    if not channel:
        await message.answer("❌ Канал не найден")
        await state.finish()
        return
    db.delete_channel(username)
    db.log_admin_action(message.from_user.id, message.from_user.username, "delete_channel", details=f"Канал {username}")
    await message.answer(f"✅ Канал {username} удалён")
    await state.finish()
    await admin_panel(message)

@dp.callback_query_handler(lambda c: c.data == 'admin_channel_stats')
async def admin_channel_stats(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    channels = db.get_channels()
    if not channels:
        await bot.answer_callback_query(callback_query.id, "Нет каналов", show_alert=True)
        return
    text = "📊 <b>Статистика по каналам</b>\n\n"
    for ch in channels:
        ch_id, channel_id, username, link, ctype, required, deadline, max_sub, cur_sub = ch
        if required:
            continue
        total_users = db.cursor.execute('SELECT COUNT(*) FROM user_channels WHERE channel_id = ? AND completed = 1 AND revoked = 0', (ch_id,)).fetchone()[0]
        text += f"• {username or channel_id}: выполнено {total_users} чел."
        if max_sub > 0:
            text += f" (лимит {cur_sub}/{max_sub})"
        if deadline:
            deadline_dt = datetime.strptime(deadline, '%Y-%m-%d %H:%M:%S')
            if deadline_dt < datetime.now():
                text += " (истек)"
            else:
                remain = deadline_dt - datetime.now()
                text += f" (осталось {remain.days} дн. {remain.seconds//3600} ч.)"
        text += "\n"
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=get_back_to_menu_keyboard())

# -------------------- ПРОМОКОДЫ --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_promos')
async def admin_promos_menu(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    promos = db.get_all_promos()
    text = "🎁 <b>Промокоды</b>\n\n"
    if not promos:
        text += "Список пуст."
    keyboard = get_admin_promos_keyboard(promos)
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'admin_promo_add')
async def admin_promo_add_start(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        "➕ <b>Добавление промокода</b>\n\n"
        "Введите код промокода:",
        parse_mode='HTML'
    )
    await AdminPromoAdd.waiting_for_code.set()

@dp.message_handler(state=AdminPromoAdd.waiting_for_code)
async def admin_promo_add_code(message: types.Message, state: FSMContext):
    await state.update_data(code=message.text.strip())
    await message.answer("Введите количество звёзд:")
    await AdminPromoAdd.waiting_for_stars.set()

@dp.message_handler(state=AdminPromoAdd.waiting_for_stars)
async def admin_promo_add_stars(message: types.Message, state: FSMContext):
    try:
        stars = int(message.text.strip())
    except:
        await message.answer("❌ Введите число")
        return
    await state.update_data(stars=stars)
    await message.answer("Введите максимальное количество активаций:")
    await AdminPromoAdd.waiting_for_activations.set()

@dp.message_handler(state=AdminPromoAdd.waiting_for_activations)
async def admin_promo_add_activations(message: types.Message, state: FSMContext):
    try:
        acts = int(message.text.strip())
    except:
        await message.answer("❌ Введите число")
        return
    data = await state.get_data()
    db.add_promo(data['code'], data['stars'], acts)
    db.log_admin_action(message.from_user.id, message.from_user.username, "add_promo", details=f"Код {data['code']}")
    await message.answer(f"✅ Промокод {data['code']} добавлен!")
    await state.finish()
    await admin_panel(message)

@dp.callback_query_handler(lambda c: c.data == 'admin_promo_delete')
async def admin_promo_delete_start(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        "🗑 <b>Удаление промокода</b>\n\n"
        "Введите код промокода для удаления:",
        parse_mode='HTML'
    )
    await AdminPromoDelete.waiting_for_code.set()

@dp.message_handler(state=AdminPromoDelete.waiting_for_code)
async def admin_promo_delete_code(message: types.Message, state: FSMContext):
    code = message.text.strip()
    db.delete_promo(code)
    db.log_admin_action(message.from_user.id, message.from_user.username, "delete_promo", details=f"Код {code}")
    await message.answer(f"✅ Промокод {code} удалён!")
    await state.finish()
    await admin_panel(message)

# -------------------- ЗАЯВКИ НА ВЫВОД --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_withdrawals')
async def admin_withdrawals_menu(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    await show_withdrawals_page(callback_query.message, 0)

async def show_withdrawals_page(message, page):
    limit = 5
    offset = page * limit
    withdrawals = db.get_all_withdrawals(limit, offset)
    if not withdrawals and page > 0:
        page = 0
        withdrawals = db.get_all_withdrawals(limit, offset)
    text = "💰 <b>Заявки на вывод</b>\n\n"
    if not withdrawals:
        text += "Нет заявок."
    else:
        for w in withdrawals:
            wid, uid, amount, username, status, created = w
            emoji = "⏳" if status == 'pending' else "✅" if status == 'paid' else "❌"
            text += f"{emoji} #{wid} | {amount}⭐ | @{username} | {created[:10]}\n"
    keyboard = get_admin_withdrawals_keyboard(withdrawals, page)
    await message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data.startswith('admin_withdrawals_page_'))
async def admin_withdrawals_page(callback_query: types.CallbackQuery):
    page = int(callback_query.data.split('_')[3])
    await show_withdrawals_page(callback_query.message, page)

@dp.callback_query_handler(lambda c: c.data.startswith('admin_withdrawal_'))
async def admin_withdrawal_detail(callback_query: types.CallbackQuery):
    wid = int(callback_query.data.split('_')[2])
    withdrawal = db.get_withdrawal(wid)
    if not withdrawal:
        await bot.answer_callback_query(callback_query.id, "Заявка не найдена", show_alert=True)
        return
    wid, uid, amount, username, status, created = withdrawal
    text = (
        f"💰 <b>Заявка #{wid}</b>\n\n"
        f"👤 Пользователь: @{username} (ID: {uid})\n"
        f"💵 Сумма: {amount} ⭐\n"
        f"📅 Создана: {created}\n"
        f"📊 Статус: {status}\n\n"
        f"Выберите действие:"
    )
    keyboard = InlineKeyboardMarkup(row_width=2)
    if status == 'pending':
        keyboard.add(
            InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_{wid}"),
            InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{wid}")
        )
    elif status == 'confirmed':
        keyboard.add(
            InlineKeyboardButton("💰 Оплатить", callback_data=f"pay_{wid}"),
            InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{wid}")
        )
    keyboard.add(InlineKeyboardButton("◀️ Назад", callback_data="admin_withdrawals"))
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

# -------------------- ИВЕНТЫ (ТОЛЬКО ВКЛ/ВЫКЛ) --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_events')
async def admin_events_menu(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    events = db.get_all_events()
    text = "🎉 <b>Ивенты</b>\n\n"
    if not events:
        text += "Нет ивентов."
    keyboard = get_admin_events_keyboard(events)
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data.startswith('admin_event_toggle_'))
async def admin_event_toggle(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    event_id = int(callback_query.data.split('_')[3])
    events = db.get_all_events()
    for e in events:
        if e[0] == event_id:
            new_status = not e[7]
            db.toggle_event(event_id, new_status)
            db.log_admin_action(callback_query.from_user.id, callback_query.from_user.username, "toggle_event", details=f"Event {event_id} -> {new_status}")
            await bot.answer_callback_query(callback_query.id, f"Статус изменён на {'активен' if new_status else 'неактивен'}")
            break
    await admin_events_menu(callback_query)

# -------------------- ЛОГИ --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_logs')
async def admin_logs(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    logs = db.get_admin_logs(20)
    text = "📜 <b>Логи действий администраторов</b>\n\n"
    if logs:
        for log in logs:
            admin_id, admin_username, action, target, details, created = log
            text += f"• {created} @{admin_username}: {action}"
            if target:
                text += f" (цель: {target})"
            if details:
                text += f" — {details}"
            text += "\n"
    else:
        text += "Логов пока нет."
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=get_back_to_menu_keyboard())

# -------------------- ЭКСПОРТ --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_export')
async def admin_export(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    users = db.get_all_users_full()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['user_id', 'username', 'balance', 'referrals', 'earned_from_refs', 'last_active', 'banned', 'casino_win', 'casino_loss', 'registered_at'])
    for u in users:
        writer.writerow(u)
    output.seek(0)
    document = InputFile(output, filename='users_export.csv')
    await bot.send_document(callback_query.from_user.id, document)
    await bot.answer_callback_query(callback_query.id, "✅ Экспорт выполнен")

# -------------------- БЭКАП --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_backup')
async def admin_backup(callback_query: types.CallbackQuery):
    if not is_tech_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Только тех.админ может создавать бэкапы", show_alert=True)
        return
    backup_filename = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    backup_path = os.path.join(BACKUP_PATH, backup_filename)
    os.makedirs(BACKUP_PATH, exist_ok=True)
    shutil.copy2(DB_NAME, backup_path)
    await bot.send_document(callback_query.from_user.id, InputFile(backup_path))
    await bot.answer_callback_query(callback_query.id, "✅ Резервная копия создана и отправлена")

# -------------------- ОХОТА ЗА 777 --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_hunt')
async def admin_hunt(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    global HUNT_777_BROADCAST
    status = "включена" if HUNT_777_BROADCAST else "выключена"
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("✅ Включить", callback_data="hunt_on"),
        InlineKeyboardButton("❌ Выключить", callback_data="hunt_off"),
        InlineKeyboardButton("◀️ Назад", callback_data="admin")
    )
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        f"🎯 <b>Охота за 777</b>\n\n"
        f"Текущий статус: {status}\n\n"
        f"При выпадении 777 сообщение будет отправляться всем.",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.callback_query_handler(lambda c: c.data in ['hunt_on', 'hunt_off'])
async def hunt_toggle(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    global HUNT_777_BROADCAST
    HUNT_777_BROADCAST = (callback_query.data == 'hunt_on')
    db.log_admin_action(
        callback_query.from_user.id,
        callback_query.from_user.username,
        "toggle_hunt",
        details=f"Охота за 777 теперь {'включена' if HUNT_777_BROADCAST else 'выключена'}"
    )
    await bot.answer_callback_query(callback_query.id, f"✅ Охота {'включена' if HUNT_777_BROADCAST else 'выключена'}")
    await admin_hunt(callback_query)

# -------------------- БАН / РАЗБАН --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_ban')
async def admin_ban_menu(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        "🚫 <b>Бан / Разбан</b>\n\n"
        "Введите ID или @username пользователя:",
        parse_mode='HTML'
    )
    await AdminBanState.waiting_for_user.set()

@dp.message_handler(state=AdminBanState.waiting_for_user)
async def admin_ban_user_input(message: types.Message, state: FSMContext):
    identifier = message.text.strip().replace('@', '')
    try:
        user_id = int(identifier)
        user = db.get_user(user_id)
    except:
        user = db.get_user_by_username(identifier)
        user_id = user[0] if user else None
    if not user:
        await message.answer("❌ Пользователь не найден")
        await state.finish()
        return
    await state.update_data(user_id=user_id)
    banned = db.is_banned(user_id)
    if banned:
        await message.answer(
            f"Пользователь {identifier} уже забанен. Хотите разбанить?\n"
            "Введите 'разбан' для разбана, или причину бана для повторного бана:"
        )
    else:
        await message.answer("Введите причину бана (или отправьте 'пропустить'):")
    await AdminBanState.waiting_for_reason.set()

@dp.message_handler(state=AdminBanState.waiting_for_reason)
async def admin_ban_reason(message: types.Message, state: FSMContext):
    data = await state.get_data()
    user_id = data['user_id']
    reason = message.text.strip()
    if reason.lower() == 'разбан':
        db.unban_user(user_id)
        await message.answer(f"✅ Пользователь {user_id} разбанен")
        db.log_admin_action(message.from_user.id, message.from_user.username, "unban", target_user_id=user_id)
    else:
        if reason.lower() == 'пропустить':
            reason = None
        db.ban_user(user_id, message.from_user.id, reason)
        await message.answer(f"✅ Пользователь {user_id} забанен")
        db.log_admin_action(message.from_user.id, message.from_user.username, "ban", target_user_id=user_id, details=reason)
    await state.finish()
    await admin_panel(message)

# -------------------- ПОИСК ПОЛЬЗОВАТЕЛЯ --------------------
@dp.callback_query_handler(lambda c: c.data == 'admin_search')
async def admin_search(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        "🔍 <b>Поиск пользователя</b>\n\n"
        "Введите ID или @username:",
        parse_mode='HTML'
    )
    await AdminSearchState.waiting_for_query.set()

@dp.message_handler(state=AdminSearchState.waiting_for_query)
async def admin_search_query(message: types.Message, state: FSMContext):
    identifier = message.text.strip().replace('@', '')
    try:
        user_id = int(identifier)
        user = db.get_user(user_id)
    except:
        user = db.get_user_by_username(identifier)
    if not user:
        await message.answer("❌ Пользователь не найден")
        await state.finish()
        return
    user_id = user[0]
    username = user[1] or "Нет username"
    balance = db.get_balance(user_id)
    banned = db.is_banned(user_id)
    text = (
        f"👤 <b>Информация о пользователе</b>\n\n"
        f"🆔 ID: <code>{user_id}</code>\n"
        f"👤 Username: @{username}\n"
        f"💰 Баланс: {balance} ⭐\n"
        f"🚫 Бан: {'Да' if banned else 'Нет'}\n"
    )
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("📜 История", callback_data=f"admin_history_{user_id}"),
        InlineKeyboardButton("💰 Начислить", callback_data=f"admin_give_{user_id}"),
        InlineKeyboardButton("💸 Списать", callback_data=f"admin_take_{user_id}"),
        InlineKeyboardButton("🚫 Забанить", callback_data=f"admin_ban_{user_id}"),
        InlineKeyboardButton("◀️ Назад", callback_data="admin")
    )
    await message.answer(text, parse_mode='HTML', reply_markup=keyboard)
    await state.finish()

@dp.callback_query_handler(lambda c: c.data.startswith('admin_history_'))
async def admin_user_history(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Доступ запрещен", show_alert=True)
        return
    user_id = int(callback_query.data.split('_')[2])
    history = db.get_user_full_history(user_id)
    text = f"📜 <b>История пользователя {user_id}</b>\n\n"
    text += f"💰 <b>Транзакции:</b>\n"
    for t in history['transactions'][:10]:
        amount, ttype, desc, date = t
        sign = "+" if amount > 0 else ""
        date_str = date.split()[0] if date else ""
        text += f"  {sign}{amount} ⭐ — {desc} ({date_str})\n"
    text += f"\n👥 <b>Рефералы:</b> {len(history['referrals'])}\n"
    text += f"🎰 <b>Казино:</b> {len(history['casino'])} игр\n"
    text += f"📋 <b>Задания:</b> {len(history['tasks'])}\n"
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=get_back_to_menu_keyboard())

# -------------------- СТАРЫЕ АДМИНСКИЕ КОМАНДЫ --------------------
@dp.message_handler(commands=['addkanal'])
async def cmd_add_channel(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.get_args()
    if args:
        await process_add_channel(message, args)
    else:
        await message.answer(
            "📝 <b>Добавление канала</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/addkanal @username_канала</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/addkanal @my_channel</code>\n\n"
            "⚠️ <b>Требования:</b>\n"
            "• Бот должен быть администратором канала",
            parse_mode='HTML'
        )

async def process_add_channel(message: types.Message, channel_username: str):
    if not channel_username.startswith('@'):
        channel_username = '@' + channel_username
    try:
        chat = await bot.get_chat(channel_username)
        chat_member = await bot.get_chat_member(chat.id, bot.id)
        if chat_member.status in ['administrator', 'creator']:
            existing = db.get_channel_by_username(channel_username)
            if existing:
                await message.answer(f"❌ Канал {channel_username} уже добавлен!")
                return
            db.add_channel(str(chat.id), channel_username, 'public', None, False)
            await message.answer(
                f"✅ <b>Канал добавлен!</b>\n\n"
                f"📢 <b>Название:</b> {channel_username}\n"
                f"🆔 <b>ID:</b> {chat.id}\n"
                f"👥 <b>Участники:</b> {chat.members_count if hasattr(chat, 'members_count') else 'Неизвестно'}\n\n"
                f"🎯 <b>Статус:</b> Активен\n"
                f"💰 <b>Награда:</b> {TASK_REWARD} звезды",
                parse_mode='HTML'
            )
        else:
            await message.answer(
                f"❌ <b>Ошибка доступа</b>\n\n"
                f"Бот не является администратором в канале {channel_username}!\n\n"
                f"💡 <b>Решение:</b>\n"
                f"1. Добавьте бота в канал\n"
                f"2. Назначьте права администратора\n"
                f"3. Попробуйте снова",
                parse_mode='HTML'
            )
    except Exception as e:
        await message.answer(
            f"❌ <b>Ошибка:</b> {str(e)}\n\n"
            f"💡 <b>Проверьте:</b>\n"
            "• Существует ли канал\n"
            "• Правильно ли указан username\n"
            "• Доступен ли канал",
            parse_mode='HTML'
        )

@dp.message_handler(commands=['addidkanal'])
async def cmd_add_channel_by_id(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.text.split()
    if len(args) < 3:
        await message.answer(
            "📝 <b>Добавление приватного канала</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/addidkanal [ID_канала] [ссылка]</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/addidkanal -1001234567890 https://t.me/private_channel</code>\n\n"
            "🔑 <b>Как получить ID:</b>\n"
            "1. Добавьте бота @getidsbot в канал\n"
            "2. Получите ID канала\n"
            "3. ID начинается с -100",
            parse_mode='HTML'
        )
        return
    channel_id = args[1]
    channel_link = args[2]
    if not channel_link.startswith(('https://t.me/', 'https://telegram.me/', '@')):
        await message.answer(
            "❌ <b>Неверная ссылка</b>\n\n"
            "Ссылка должна быть в формате:\n"
            "• https://t.me/username\n"
            "• https://telegram.me/username\n"
            "• @username",
            parse_mode='HTML'
        )
        return
    try:
        chat = await bot.get_chat(channel_id)
        chat_member = await bot.get_chat_member(chat.id, bot.id)
        if chat_member.status in ['administrator', 'creator']:
            existing = db.get_channel_by_id(channel_id)
            if existing:
                await message.answer(f"❌ Канал с ID {channel_id} уже добавлен!")
                return
            db.add_channel(channel_id, None, 'private', channel_link, False)
            await message.answer(
                f"✅ <b>Приватный канал добавлен!</b>\n\n"
                f"🔒 <b>Тип:</b> Приватный\n"
                f"🆔 <b>ID:</b> {channel_id}\n"
                f"🔗 <b>Ссылка:</b> {channel_link}\n"
                f"👥 <b>Участники:</b> {chat.members_count if hasattr(chat, 'members_count') else 'Неизвестно'}\n\n"
                f"🎯 <b>Статус:</b> Активен\n"
                f"💰 <b>Награда:</b> {TASK_REWARD} звезды",
                parse_mode='HTML'
            )
        else:
            await message.answer(
                f"❌ <b>Ошибка доступа</b>\n\n"
                f"Бот не является администратором в канале!\n\n"
                f"💡 <b>Решение:</b>\n"
                f"1. Добавьте бота в канал\n"
                f"2. Назначьте права администратора\n"
                f"3. Убедитесь, что бот видит участников",
                parse_mode='HTML'
            )
    except Exception as e:
        await message.answer(
            f"❌ <b>Ошибка:</b> {str(e)}\n\n"
            f"💡 <b>Убедитесь, что:</b>\n"
            f"1. Бот добавлен в канал как администратор\n"
            f"2. ID канала указан верно (начинается с -100)\n"
            f"3. Канал существует и активен",
            parse_mode='HTML'
        )

@dp.message_handler(commands=['addrequired'])
async def cmd_add_required_channel(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.text.split()
    if len(args) < 3:
        await message.answer(
            "📢 <b>Добавление обязательного канала</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/addrequired [ID_канала] [ссылка]</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/addrequired -1001234567890 https://t.me/required_channel</code>\n\n"
            "⚠️ <b>Внимание:</b>\n"
            "• Этот канал будет обязательным для всех пользователей\n"
            "• Без подписки на него бот не будет работать",
            parse_mode='HTML'
        )
        return
    channel_id = args[1]
    channel_link = args[2]
    if not channel_link.startswith(('https://t.me/', 'https://telegram.me/', '@')):
        await message.answer(
            "❌ <b>Неверная ссылка</b>\n\n"
            "Ссылка должна быть в формате:\n"
            "• https://t.me/username\n"
            "• https://telegram.me/username\n"
            "• @username",
            parse_mode='HTML'
        )
        return
    try:
        chat = await bot.get_chat(channel_id)
        chat_member = await bot.get_chat_member(chat.id, bot.id)
        if chat_member.status in ['administrator', 'creator']:
            existing = db.get_channel_by_id(channel_id)
            if existing:
                cursor = db.conn.cursor()
                cursor.execute('UPDATE channels SET is_required = 1 WHERE channel_id = ?', (channel_id,))
                db.conn.commit()
            else:
                db.add_channel(channel_id, None, 'private', channel_link, True)
            await message.answer(
                f"✅ <b>Обязательный канал добавлен!</b>\n\n"
                f"🔒 <b>Тип:</b> Обязательный для подписки\n"
                f"🆔 <b>ID:</b> {channel_id}\n"
                f"🔗 <b>Ссылка:</b> {channel_link}\n"
                f"👥 <b>Участники:</b> {chat.members_count if hasattr(chat, 'members_count') else 'Неизвестно'}\n\n"
                f"🎯 <b>Статус:</b> Обязательный\n"
                f"⚠️ <b>Все пользователи должны подписаться на этот канал!</b>",
                parse_mode='HTML'
            )
        else:
            await message.answer(
                f"❌ <b>Ошибка доступа</b>\n\n"
                f"Бот не является администратором в канале!\n\n"
                f"💡 <b>Решение:</b>\n"
                f"1. Добавьте бота в канал\n"
                f"2. Назначьте права администратора\n"
                f"3. Убедитесь, что бот видит участников",
                parse_mode='HTML'
            )
    except Exception as e:
        await message.answer(
            f"❌ <b>Ошибка:</b> {str(e)}\n\n"
            f"💡 <b>Убедитесь, что:</b>\n"
            f"1. Бот добавлен в канал как администратор\n"
            f"2. ID канала указан верно (начинается с -100)\n"
            f"3. Канал существует и активен",
            parse_mode='HTML'
        )

@dp.message_handler(commands=['listkanal'])
async def cmd_list_channels(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    channels = db.get_channels()
    if not channels:
        await message.answer("📭 Список каналов пуст")
        return
    response = "📋 <b>Список каналов:</b>\n\n"
    for idx, channel in enumerate(channels, 1):
        channel_id, channel_username, channel_link, channel_type, is_required = channel[:5]
        required_mark = " (обязательный)" if is_required else ""
        if channel_type == 'public':
            response += f"{idx}. {channel_username} (публичный){required_mark}\n"
        else:
            response += f"{idx}. ID: {channel_id} | Ссылка: {channel_link} (приватный){required_mark}\n"
    await message.answer(response, parse_mode='HTML')

@dp.message_handler(commands=['addpromo'])
async def cmd_add_promo(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.text.split()
    if len(args) < 4:
        await message.answer(
            "🎁 <b>Создание промокода</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/addpromo [код] [звезды] [активации]</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/addpromo SUMMER2024 50 100</code>\n\n"
            "✨ <b>Расшифровка:</b>\n"
            "• SUMMER2024 - код промокода\n"
            "• 50 - количество звезд\n"
            "• 100 - количество активаций",
            parse_mode='HTML'
        )
        return
    promo_code = args[1]
    try:
        stars = int(args[2])
        activations = int(args[3])
    except ValueError:
        await message.answer("❌ Звёзды и активации должны быть числами!")
        return
    if stars <= 0 or activations <= 0:
        await message.answer("❌ Звёзды и активации должны быть больше 0!")
        return
    db.add_promo(promo_code, stars, activations)
    await message.answer(
        f"✅ <b>Промокод создан!</b>\n\n"
        f"🎁 <b>Код:</b> <code>{promo_code.upper()}</code>\n"
        f"⭐ <b>Награда:</b> {stars} звезд\n"
        f"🔢 <b>Активаций:</b> {activations}\n"
        f"📅 <b>Создан:</b> {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
        f"🎯 <b>Статус:</b> Активен\n"
        f"👥 <b>Могут активировать:</b> {activations} пользователей",
        parse_mode='HTML'
    )

@dp.message_handler(commands=['delpromo'])
async def cmd_del_promo(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.get_args()
    if not args:
        await message.answer(
            "🗑️ <b>Удаление промокода</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/delpromo [код]</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/delpromo SUMMER2024</code>\n\n"
            "⚠️ <b>Внимание:</b>\n"
            "• Промокод будет удален\n"
            "• Активации прекратятся\n"
            "• Действие нельзя отменить",
            parse_mode='HTML'
        )
        return
    promo_code = args
    db.delete_promo(promo_code)
    await message.answer(
        f"✅ <b>Промокод удален!</b>\n\n"
        f"🎁 <b>Код:</b> <code>{promo_code.upper()}</code>\n"
        f"🗑️ <b>Статус:</b> Удален\n"
        f"⏰ <b>Время:</b> {datetime.now().strftime('%H:%M:%S')}\n\n"
        f"👥 <b>Пользователи больше не смогут его активировать</b>",
        parse_mode='HTML'
    )

@dp.message_handler(commands=['listpromo'])
async def cmd_list_promo(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    promos = db.get_all_promos()
    if not promos:
        await message.answer("📭 Список промокодов пуст")
        return
    response = "🎁 <b>Список промокодов:</b>\n\n"
    for promo in promos:
        promo_id, promo_code, stars, max_activations, used_activations = promo
        status = "🟢 Активен" if used_activations < max_activations else "🔴 Закончился"
        response += f"• <code>{promo_code}</code>: {stars}⭐ ({used_activations}/{max_activations}) {status}\n"
    await message.answer(response, parse_mode='HTML')

@dp.message_handler(commands=['stats'])
async def cmd_stats(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    stats = db.get_user_stats()
    text = get_stats_text(
        stats['total_users'],
        stats['total_stars'],
        stats['total_channels'],
        stats['total_referrals'],
        stats['total_earned_refs']
    )
    await message.answer(text, parse_mode='HTML')

@dp.message_handler(commands=['news'])
async def cmd_news(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    news_text = message.text.replace('/news', '').strip()
    if not news_text:
        await message.answer(
            "📢 <b>Рассылка новостей</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/news [текст новости]</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/news У нас новая акция! Получите 50 звезд по промокоду NEWYEAR</code>\n\n"
            "⚠️ <b>Внимание:</b>\n"
            "• Новость будет отправлена всем пользователям\n"
            "• Действие нельзя отменить",
            parse_mode='HTML'
        )
        return
    all_users = db.get_all_users()
    total_users = len(all_users)
    success_sent = 0
    failed_sent = 0
    status_message = await message.answer(
        f"📢 <b>Начинаю рассылку новостей...</b>\n\n"
        f"👥 <b>Всего пользователей:</b> {total_users}\n"
        f"📝 <b>Текст новости:</b>\n{news_text[:100]}...\n\n"
        f"⏳ <b>Статус:</b> В процессе",
        parse_mode='HTML'
    )
    for user in all_users:
        user_id = user[0]
        try:
            await bot.send_message(
                user_id,
                f"📢 <b>НОВОСТИ</b>\n\n"
                f"{news_text}\n\n"
                f"<i>С уважением, команда Star Up</i>",
                parse_mode='HTML'
            )
            success_sent += 1
            if success_sent % 50 == 0:
                await status_message.edit_text(
                    f"📢 <b>Рассылка новостей...</b>\n\n"
                    f"👥 <b>Всего пользователей:</b> {total_users}\n"
                    f"✅ <b>Отправлено успешно:</b> {success_sent}\n"
                    f"❌ <b>Не отправлено:</b> {failed_sent}\n"
                    f"📊 <b>Прогресс:</b> {int((success_sent + failed_sent) / total_users * 100)}%\n\n"
                    f"⏳ <b>Статус:</b> В процессе",
                    parse_mode='HTML'
                )
            await asyncio.sleep(0.05)
        except Exception as e:
            failed_sent += 1
            print(f"Не удалось отправить новость пользователю {user_id}: {e}")
    await status_message.edit_text(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"📊 <b>Итоги:</b>\n"
        f"• Всего пользователей: {total_users}\n"
        f"• Успешно отправлено: {success_sent}\n"
        f"• Не удалось отправить: {failed_sent}\n"
        f"• Процент успеха: {int(success_sent / total_users * 100 if total_users > 0 else 0)}%\n\n"
        f"📝 <b>Текст новости:</b>\n{news_text[:200]}...\n\n"
        f"⏰ <b>Время завершения:</b> {datetime.now().strftime('%H:%M:%S')}",
        parse_mode='HTML'
    )
    await message.answer(
        f"📢 <b>Рассылка новостей завершена!</b>\n\n"
        f"✅ <b>Успешно:</b> {success_sent} пользователей\n"
        f"❌ <b>Ошибки:</b> {failed_sent} пользователей\n"
        f"👤 <b>Отправил:</b> @{message.from_user.username}\n"
        f"⏰ <b>Время:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        parse_mode='HTML'
    )

@dp.message_handler(commands=['delstars'])
async def cmd_delstars(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.text.split()
    if len(args) < 3:
        await message.answer(
            "💰 <b>Списание звезд у пользователя</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/delstars @username количество</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/delstars @username 50</code>\n\n"
            "⚠️ <b>Внимание:</b>\n"
            "• Нельзя списать больше, чем есть на балансе\n"
            "• Баланс не может быть отрицательным",
            parse_mode='HTML'
        )
        return
    identifier = args[1].replace('@', '')
    try:
        amount = int(args[2])
        if amount <= 0:
            await message.answer("❌ Количество должно быть положительным числом!")
            return
    except ValueError:
        await message.answer("❌ Количество должно быть числом!")
        return
    try:
        user_id = int(identifier)
        user = db.get_user(user_id)
    except ValueError:
        user = db.get_user_by_username(identifier)
    if not user:
        await message.answer("❌ Пользователь не найден!")
        return
    user_id = user[0]
    username = user[1] if len(user) > 1 else identifier
    current_balance = db.get_balance(user_id)
    if amount > current_balance:
        amount = current_balance
    db.update_balance(user_id, -amount, f"Списание администратором @{message.from_user.username}")
    await message.answer(
        f"✅ <b>Списание выполнено!</b>\n\n"
        f"👤 <b>Пользователь:</b> @{username}\n"
        f"💰 <b>Списано:</b> {amount} звезд\n"
        f"💎 <b>Было:</b> {current_balance} звезд\n"
        f"🆕 <b>Стало:</b> {db.get_balance(user_id)} звезд\n\n"
        f"👨‍💼 <b>Администратор:</b> @{message.from_user.username}\n"
        f"⏰ <b>Время:</b> {datetime.now().strftime('%H:%M:%S')}",
        parse_mode='HTML'
    )

@dp.message_handler(commands=['givestars'])
async def cmd_givestars(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.text.split()
    if len(args) < 3:
        await message.answer(
            "🎁 <b>Выдача звезд пользователю</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/givestars @username количество</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/givestars @username 100</code>\n\n"
            "✨ <b>Максимум:</b> 1000000 звезд за раз",
            parse_mode='HTML'
        )
        return
    identifier = args[1].replace('@', '')
    try:
        amount = int(args[2])
        if amount <= 0:
            await message.answer("❌ Количество должно быть положительным числом!")
            return
        if amount > 1000000:
            await message.answer("❌ Слишком большое количество! Максимум 1,000,000 звезд.")
            return
    except ValueError:
        await message.answer("❌ Количество должно быть числом!")
        return
    try:
        user_id = int(identifier)
        user = db.get_user(user_id)
    except ValueError:
        user = db.get_user_by_username(identifier)
    if not user:
        await message.answer("❌ Пользователь не найден!")
        return
    user_id = user[0]
    username = user[1] if len(user) > 1 else identifier
    current_balance = db.get_balance(user_id)
    db.update_balance(user_id, amount, f"Выдача администратором @{message.from_user.username}")
    await message.answer(
        f"✅ <b>Выдача выполнена!</b>\n\n"
        f"👤 <b>Пользователь:</b> @{username}\n"
        f"💰 <b>Выдано:</b> {amount} звезд\n"
        f"💎 <b>Было:</b> {current_balance} звезд\n"
        f"🆕 <b>Стало:</b> {db.get_balance(user_id)} звезд\n\n"
        f"👨‍💼 <b>Администратор:</b> @{message.from_user.username}\n"
        f"⏰ <b>Время:</b> {datetime.now().strftime('%H:%M:%S')}",
        parse_mode='HTML'
    )

@dp.message_handler(commands=['checksub'])
async def cmd_checksub(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.text.split()
    if len(args) < 2:
        await message.answer(
            "🔍 <b>Принудительная проверка подписки</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/checksub @username</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/checksub @username</code>\n\n"
            "📊 <b>Можно также по ID:</b>\n"
            "<code>/checksub 1234567890</code>",
            parse_mode='HTML'
        )
        return
    identifier = args[1].replace('@', '')
    try:
        user_id = int(identifier)
        user = db.get_user(user_id)
    except ValueError:
        user = db.get_user_by_username(identifier)
    if not user:
        await message.answer("❌ Пользователь не найден!")
        return
    user_id = user[0]
    username = user[1] if len(user) > 1 else identifier
    is_subscribed = await check_required_channel_subscription(bot, user_id)
    if is_subscribed:
        status_text = "✅ Подписан на обязательный канал"
    else:
        status_text = "❌ НЕ подписан на обязательный канал"
    registration_completed = db.is_registration_completed(user_id)
    if registration_completed:
        reg_text = "✅ Регистрация завершена"
    else:
        reg_text = "❌ Регистрация не завершена"
    await message.answer(
        f"🔍 <b>Проверка подписки пользователя</b>\n\n"
        f"👤 <b>Пользователь:</b> @{username}\n"
        f"🆔 <b>ID:</b> {user_id}\n\n"
        f"📊 <b>Статус:</b>\n"
        f"• Подписка: {status_text}\n"
        f"• Регистрация: {reg_text}\n\n"
        f"⏰ <b>Время проверки:</b> {datetime.now().strftime('%H:%M:%S')}",
        parse_mode='HTML'
    )

@dp.message_handler(commands=['checkbalance'])
async def cmd_checkbalance(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Эта команда только для администратора!")
        return
    args = message.text.split()
    if len(args) < 2:
        await message.answer(
            "👤 <b>Проверка баланса пользователя</b>\n\n"
            "📌 <b>Использование:</b>\n"
            "<code>/checkbalance @username</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/checkbalance @username</code>\n\n"
            "📊 <b>Можно также по ID:</b>\n"
            "<code>/checkbalance 1234567890</code>",
            parse_mode='HTML'
        )
        return
    identifier = args[1].replace('@', '')
    try:
        user_id = int(identifier)
        user = db.get_user(user_id)
    except ValueError:
        user = db.get_user_by_username(identifier)
    if not user:
        await message.answer("❌ Пользователь не найден!")
        return
    user_id = user[0]
    username = user[1] if len(user) > 1 else identifier
    balance = user[2] if len(user) > 2 else db.get_balance(user_id)
    cursor = db.conn.cursor()
    cursor.execute('SELECT referrals, earned_from_refs FROM users WHERE user_id = ?', (user_id,))
    user_data = cursor.fetchone()
    referrals = user_data[0] if user_data else 0
    earned_refs = user_data[1] if user_data else 0
    keyboard = InlineKeyboardMarkup(row_width=1)
    if referrals > 0:
        keyboard.add(InlineKeyboardButton("👥 Посмотреть рефералов", callback_data=f"view_referrals_{user_id}"))
    await message.answer(
        f"👤 <b>Информация о пользователе</b>\n\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"👤 <b>Username:</b> @{username}\n"
        f"💰 <b>Баланс:</b> <code>{balance} звезд</code>\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"• Приглашено друзей: <code>{referrals}</code>\n"
        f"• Заработано с рефералов: <code>{earned_refs} звезд</code>\n\n"
        f"⏰ <b>Время проверки:</b> {datetime.now().strftime('%H:%M:%S')}",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.callback_query_handler(lambda c: c.data.startswith('view_referrals_'))
async def view_user_referrals(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Только администраторы могут просматривать эту информацию", show_alert=True)
        return
    user_id = int(callback_query.data.split('_')[2])
    user = db.get_user(user_id)
    if not user:
        await bot.answer_callback_query(callback_query.id, "❌ Пользователь не найден", show_alert=True)
        return
    username = user[1] if len(user) > 1 else f"ID: {user_id}"
    referrals = db.get_referrals_by_user(user_id)
    if not referrals:
        await bot.answer_callback_query(callback_query.id, "❌ У этого пользователя нет рефералов", show_alert=True)
        return
    text = f"👥 <b>Список рефералов пользователя @{username}</b>\n\n"
    for idx, (referred_id, referred_username, activated_at) in enumerate(referrals, 1):
        username_display = f"@{referred_username}" if referred_username else f"ID: {referred_id}"
        try:
            date_obj = datetime.strptime(activated_at, '%Y-%m-%d %H:%M:%S')
            date_str = date_obj.strftime('%d.%m.%Y %H:%M')
        except:
            date_str = str(activated_at)
        text += f"{idx}. {username_display}\n"
        text += f"   🆔 ID: <code>{referred_id}</code>\n"
        text += f"   📅 Зарегистрирован: {date_str}\n\n"
    text += f"\n📊 <b>Всего рефералов:</b> {len(referrals)}"
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("◀️ Назад к информации", callback_data=f"back_to_info_{user_id}"))
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.answer(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data.startswith('back_to_info_'))
async def back_to_user_info(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Только администраторы могут использовать эту функцию", show_alert=True)
        return
    user_id = int(callback_query.data.split('_')[3])
    user = db.get_user(user_id)
    if not user:
        await bot.answer_callback_query(callback_query.id, "❌ Пользователь не найден", show_alert=True)
        return
    username = user[1] if len(user) > 1 else f"ID: {user_id}"
    balance = db.get_balance(user_id)
    cursor = db.conn.cursor()
    cursor.execute('SELECT referrals, earned_from_refs FROM users WHERE user_id = ?', (user_id,))
    user_data = cursor.fetchone()
    referrals = user_data[0] if user_data else 0
    earned_refs = user_data[1] if user_data else 0
    keyboard = InlineKeyboardMarkup(row_width=1)
    if referrals > 0:
        keyboard.add(InlineKeyboardButton("👥 Посмотреть рефералов", callback_data=f"view_referrals_{user_id}"))
    try:
        await bot.edit_message_text(
            chat_id=callback_query.message.chat.id,
            message_id=callback_query.message.message_id,
            text=(
                f"👤 <b>Информация о пользователе</b>\n\n"
                f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
                f"👤 <b>Username:</b> @{username}\n"
                f"💰 <b>Баланс:</b> <code>{balance} звезд</code>\n\n"
                f"📊 <b>Статистика:</b>\n"
                f"• Приглашено друзей: <code>{referrals}</code>\n"
                f"• Заработано с рефералов: <code>{earned_refs} звезд</code>\n\n"
                f"⏰ <b>Время проверки:</b> {datetime.now().strftime('%H:%M:%S')}"
            ),
            parse_mode='HTML',
            reply_markup=keyboard
        )
        await bot.answer_callback_query(callback_query.id)
    except Exception as e:
        await bot.answer_callback_query(callback_query.id, f"❌ Ошибка: {str(e)}", show_alert=True)

# -------------------- ОБРАБОТКА ЗАЯВОК НА ВЫВОД (ДЛЯ АДМИНОВ) --------------------
@dp.callback_query_handler(lambda c: c.data.startswith(('confirm_', 'pay_', 'reject_')))
async def process_withdrawal_action(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await bot.answer_callback_query(callback_query.id, "❌ Только администраторы могут обрабатывать заявки", show_alert=True)
        return
    action, withdrawal_id_str = callback_query.data.split('_')
    withdrawal_id = int(withdrawal_id_str)
    withdrawal = db.get_withdrawal(withdrawal_id)
    if not withdrawal:
        await bot.answer_callback_query(callback_query.id, "Заявка не найдена", show_alert=True)
        return
    withdrawal_id_db, user_id, amount, username, status, created_at = withdrawal
    admin_username = callback_query.from_user.username or "Админ"
    if action == 'confirm':
        if status == 'pending':
            db.update_withdrawal_status(withdrawal_id, 'confirmed')
            await bot.send_message(
                user_id,
                f"✅ <b>Заявка подтверждена!</b>\n\n"
                f"💰 <b>Сумма:</b> {amount} звезд\n"
                f"👤 <b>Получатель:</b> {username}\n"
                f"🆔 <b>Номер заявки:</b> {withdrawal_id}\n\n"
                f"📊 <b>Статус:</b> Ожидает оплаты\n"
                f"⏰ <b>Время подтверждения:</b> {datetime.now().strftime('%H:%M:%S')}\n\n"
                f"💸 <b>Оплата будет произведена в течение 24 часов</b>",
                parse_mode='HTML'
            )
            admin_keyboard = InlineKeyboardMarkup(row_width=3)
            admin_keyboard.add(
                InlineKeyboardButton("✅ Подтверждено", callback_data=f"noaction_{withdrawal_id}"),
                InlineKeyboardButton("💰 Оплатить", callback_data=f"pay_{withdrawal_id}"),
                InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{withdrawal_id}")
            )
            await bot.edit_message_text(
                f"📋 <b>ЗАЯВКА НА ВЫВОД #{withdrawal_id}</b>\n\n"
                f"💰 <b>Сумма:</b> {amount} звезд\n"
                f"👤 <b>Получатель:</b> {username}\n"
                f"👥 <b>User ID:</b> {user_id}\n"
                f"⏰ <b>Время создания:</b> {created_at}\n"
                f"✅ <b>Подтвердил:</b> @{admin_username}\n"
                f"🕐 <b>Время подтверждения:</b> {datetime.now().strftime('%H:%M:%S')}\n\n"
                f"📊 <b>Статус:</b> ✅ ПОДТВЕРЖДЕНО",
                chat_id=callback_query.message.chat.id,
                message_id=callback_query.message.message_id,
                parse_mode='HTML',
                reply_markup=admin_keyboard
            )
            await bot.answer_callback_query(callback_query.id, "✅ Заявка подтверждена")
        else:
            await bot.answer_callback_query(callback_query.id, f"⚠️ Заявка уже имеет статус: {status}", show_alert=True)
    elif action == 'pay':
        if status == 'confirmed' or status == 'pending':
            db.update_withdrawal_status(withdrawal_id, 'paid')
            await bot.send_message(
                user_id,
                f"🎉 <b>Заявка оплачена!</b>\n\n"
                f"✅ <b>Статус:</b> ВЫПЛАЧЕНО\n"
                f"💰 <b>Сумма:</b> {amount} звезд\n"
                f"👤 <b>Получатель:</b> {username}\n"
                f"🆔 <b>Номер заявки:</b> {withdrawal_id}\n"
                f"👨‍💼 <b>Оплатил:</b> @{admin_username}\n"
                f"⏰ <b>Время оплаты:</b> {datetime.now().strftime('%H:%M:%S')}\n\n"
                f"💸 <b>Средства отправлены!</b>\n"
                f"Спасибо, что пользуетесь нашим ботом! 🚀",
                parse_mode='HTML'
            )
            admin_keyboard = InlineKeyboardMarkup(row_width=3)
            admin_keyboard.add(
                InlineKeyboardButton("✅ Подтверждено", callback_data=f"noaction_{withdrawal_id}"),
                InlineKeyboardButton("💰 Оплачено", callback_data=f"noaction_{withdrawal_id}"),
                InlineKeyboardButton("❌ Отклонить", callback_data=f"noaction_{withdrawal_id}")
            )
            await bot.edit_message_text(
                f"📋 <b>ЗАЯВКА НА ВЫВОД #{withdrawal_id} - ОПЛАЧЕНА</b>\n\n"
                f"💰 <b>Сумма:</b> {amount} звезд\n"
                f"👤 <b>Получатель:</b> {username}\n"
                f"👥 <b>User ID:</b> {user_id}\n"
                f"⏰ <b>Время создания:</b> {created_at}\n"
                f"👨‍💼 <b>Оплатил:</b> @{admin_username}\n"
                f"🕐 <b>Время оплаты:</b> {datetime.now().strftime('%H:%M:%S')}\n\n"
                f"📊 <b>Статус:</b> 💰 ОПЛАЧЕНО",
                chat_id=callback_query.message.chat.id,
                message_id=callback_query.message.message_id,
                parse_mode='HTML',
                reply_markup=admin_keyboard
            )
            await bot.answer_callback_query(callback_query.id, "💰 Заявка оплачена")
        elif status == 'paid':
            await bot.answer_callback_query(callback_query.id, "⚠️ Заявка уже оплачена", show_alert=True)
        else:
            await bot.answer_callback_query(callback_query.id, f"❌ Нельзя оплатить заявку со статусом: {status}", show_alert=True)
    elif action == 'reject':
        if status != 'rejected':
            db.update_withdrawal_status(withdrawal_id, 'rejected')
            db.update_balance(user_id, amount, f"Возврат средств по заявке #{withdrawal_id}")
            await bot.send_message(
                user_id,
                f"❌ <b>Заявка отклонена</b>\n\n"
                f"💰 <b>Сумма:</b> {amount} звезд\n"
                f"🆔 <b>Номер заявки:</b> {withdrawal_id}\n"
                f"👨‍💼 <b>Отклонил:</b> @{admin_username}\n\n"
                f"💡 <b>Причина:</b> Неверные данные\n"
                f"🔄 <b>Статус:</b> Звезды возвращены на баланс\n"
                f"💰 <b>Текущий баланс:</b> {db.get_balance(user_id)} звезд\n\n"
                f"📞 <b>По вопросам:</b> @{bot_username}",
                parse_mode='HTML'
            )
            admin_keyboard = InlineKeyboardMarkup(row_width=3)
            admin_keyboard.add(
                InlineKeyboardButton("✅ Подтвердить", callback_data=f"noaction_{withdrawal_id}"),
                InlineKeyboardButton("💰 Оплатить", callback_data=f"noaction_{withdrawal_id}"),
                InlineKeyboardButton("❌ Отклонено", callback_data=f"noaction_{withdrawal_id}")
            )
            await bot.edit_message_text(
                f"📋 <b>ЗАЯВКА НА ВЫВОД #{withdrawal_id} - ОТКЛОНЕНА</b>\n\n"
                f"💰 <b>Сумма:</b> {amount} звезд\n"
                f"👤 <b>Получатель:</b> {username}\n"
                f"👥 <b>User ID:</b> {user_id}\n"
                f"⏰ <b>Время создания:</b> {created_at}\n"
                f"👨‍💼 <b>Отклонил:</b> @{admin_username}\n"
                f"🕐 <b>Время отклонения:</b> {datetime.now().strftime('%H:%M:%S')}\n\n"
                f"📊 <b>Статус:</b> ❌ ОТКЛОНЕНО\n"
                f"💰 <b>Действие:</b> Звезды возвращены пользователю",
                chat_id=callback_query.message.chat.id,
                message_id=callback_query.message.message_id,
                parse_mode='HTML',
                reply_markup=admin_keyboard
            )
            await bot.answer_callback_query(callback_query.id, "❌ Заявка отклонена")
        else:
            await bot.answer_callback_query(callback_query.id, "⚠️ Заявка уже отклонена", show_alert=True)

@dp.callback_query_handler(lambda c: c.data.startswith('noaction_'))
async def no_action(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id, "Это действие уже выполнено", show_alert=True)