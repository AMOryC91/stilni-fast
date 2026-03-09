# keyboards.py
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from datetime import datetime  # для проверки срока в задачах (используется в get_tasks_keyboard)

# -------------------- ОСНОВНЫЕ КЛАВИАТУРЫ --------------------

def get_main_menu_keyboard():
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("💎 Заработать", callback_data="earn"),
        InlineKeyboardButton("📋 Задания", callback_data="tasks"),
        InlineKeyboardButton("💸 Вывести", callback_data="withdraw"),
        InlineKeyboardButton("👤 Профиль", callback_data="profile"),
        InlineKeyboardButton("🏆 Топ рефералов", callback_data="top_ref"),
        InlineKeyboardButton("📊 Статистика", callback_data="stats_user"),
        InlineKeyboardButton("👥 Рефералка", callback_data="referral_system"),
        InlineKeyboardButton("🎰 Казино", callback_data="casino"),
        InlineKeyboardButton("🏆 Рейтинг", callback_data="rating_menu")
    )
    return keyboard

def get_back_to_menu_keyboard():
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("◀️ Назад", callback_data="back_menu"))
    return keyboard

# -------------------- КЛАВИАТУРА ДЛЯ ЗАДАНИЙ (НОВАЯ) --------------------
def get_single_task_keyboard(channel, task_id):
    """
    channel: кортеж с данными канала (id, channel_id, username, link, type, required, deadline, max_sub, cur_sub)
    task_id: id канала в БД
    """
    keyboard = InlineKeyboardMarkup(row_width=2)
    # Кнопка перехода
    if channel[4] == 'public' and channel[2]:
        url = f"https://t.me/{channel[2].replace('@', '')}"
        keyboard.add(InlineKeyboardButton("🔗 Перейти", url=url))
    elif channel[5] and channel[3]:  # private со ссылкой
        keyboard.add(InlineKeyboardButton("🔗 Перейти", url=channel[3]))
    keyboard.add(
        InlineKeyboardButton("✅ Подтвердить", callback_data=f"task_confirm_{task_id}"),
        InlineKeyboardButton("⏭ Пропустить", callback_data=f"task_skip_{task_id}"),
        InlineKeyboardButton("◀️ Назад", callback_data="back_menu")
    )
    return keyboard

# -------------------- КЛАВИАТУРА ДЛЯ ВЫВОДА --------------------
def get_withdrawal_keyboard():
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("15 звёзд", callback_data="withdraw_15"),
        InlineKeyboardButton("25 звёзд", callback_data="withdraw_25"),
        InlineKeyboardButton("50 звёзд", callback_data="withdraw_50"),
        InlineKeyboardButton("100 звёзд", callback_data="withdraw_100"),
        InlineKeyboardButton("🏦 Другая сумма", callback_data="custom_withdraw"),
        InlineKeyboardButton("◀️ Назад", callback_data="back_menu")
    )
    return keyboard

def get_admin_withdrawal_keyboard(withdrawal_id):
    keyboard = InlineKeyboardMarkup(row_width=3)
    keyboard.add(
        InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_{withdrawal_id}"),
        InlineKeyboardButton("💰 Оплатить", callback_data=f"pay_{withdrawal_id}"),
        InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{withdrawal_id}")
    )
    return keyboard

# -------------------- КЛАВИАТУРА ПРОФИЛЯ --------------------
def get_profile_keyboard():
    keyboard = InlineKeyboardMarkup(row_width=1)
    keyboard.add(
        InlineKeyboardButton("🎁 Активировать промокод", callback_data="activate_promo"),
        InlineKeyboardButton("📊 Моя статистика", callback_data="my_stats"),
        InlineKeyboardButton("📜 История", callback_data="user_history"),
        InlineKeyboardButton("◀️ Назад", callback_data="back_menu")
    )
    return keyboard

# -------------------- КЛАВИАТУРЫ ДЛЯ РЕГИСТРАЦИИ --------------------
def get_captcha_keyboard():
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("❌ Пропустить", callback_data="skip_captcha"))
    return keyboard

def get_required_channel_keyboard(channel_link):
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("📢 Подписаться на канал", url=channel_link))
    keyboard.add(InlineKeyboardButton("✅ Я подписался", callback_data="check_required_channel"))
    return keyboard

def get_registration_complete_keyboard():
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("🚀 Начать зарабатывать", callback_data="start_earning"))
    return keyboard

# -------------------- НОВЫЕ КЛАВИАТУРЫ ДЛЯ ДОП. РАЗДЕЛОВ --------------------
def get_referral_system_keyboard():
    keyboard = InlineKeyboardMarkup(row_width=1)
    keyboard.add(
        InlineKeyboardButton("🔗 Получить ссылку", callback_data="get_ref_link"),
        InlineKeyboardButton("👥 Мои рефералы", callback_data="my_referrals"),
        InlineKeyboardButton("◀️ Назад", callback_data="back_menu")
    )
    return keyboard

def get_casino_keyboard():
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("🎰 1 ⭐", callback_data="casino_1"),
        InlineKeyboardButton("🎰 5 ⭐", callback_data="casino_5"),
        InlineKeyboardButton("🎰 10 ⭐", callback_data="casino_10"),
        InlineKeyboardButton("🎰 25 ⭐", callback_data="casino_25"),
        InlineKeyboardButton("🎰 50 ⭐", callback_data="casino_50"),
        InlineKeyboardButton("🎰 100 ⭐", callback_data="casino_100"),
        InlineKeyboardButton("◀️ Назад", callback_data="back_menu")
    )
    return keyboard

def get_rating_menu_keyboard():
    keyboard = InlineKeyboardMarkup(row_width=1)
    keyboard.add(
        InlineKeyboardButton("🏆 По рефералам", callback_data="rating_ref"),
        InlineKeyboardButton("💰 По балансу", callback_data="rating_balance"),
        InlineKeyboardButton("🎰 По выигрышам в казино", callback_data="rating_casino"),
        InlineKeyboardButton("◀️ Назад", callback_data="back_menu")
    )
    return keyboard

# -------------------- АДМИНСКИЕ КЛАВИАТУРЫ --------------------
def get_admin_panel_keyboard():
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("📊 Статистика", callback_data="admin_stats"),
        InlineKeyboardButton("📢 Управление каналами", callback_data="admin_channels"),
        InlineKeyboardButton("🎁 Промокоды", callback_data="admin_promos"),
        InlineKeyboardButton("💰 Заявки на вывод", callback_data="admin_withdrawals"),
        InlineKeyboardButton("👥 Поиск пользователя", callback_data="admin_search"),
        InlineKeyboardButton("🎉 Ивенты", callback_data="admin_events"),
        InlineKeyboardButton("📜 Логи админов", callback_data="admin_logs"),
        InlineKeyboardButton("📤 Экспорт пользователей", callback_data="admin_export"),
        InlineKeyboardButton("💾 Резервная копия", callback_data="admin_backup"),
        InlineKeyboardButton("🎯 Охота за 777", callback_data="admin_hunt"),
        InlineKeyboardButton("🚫 Бан / Разбан", callback_data="admin_ban"),
        InlineKeyboardButton("◀️ Назад", callback_data="back_menu")
    )
    return keyboard

# -------------------- АДМИНСКИЕ КЛАВИАТУРЫ ДЛЯ ПРОМОКОДОВ --------------------
def get_admin_promos_keyboard(promos):
    keyboard = InlineKeyboardMarkup(row_width=1)
    for pid, code, stars, max_act, used in promos:
        text = f"{code} — {stars}⭐ ({used}/{max_act})"
        keyboard.add(InlineKeyboardButton(text, callback_data=f"admin_promo_info_{pid}"))
    keyboard.add(
        InlineKeyboardButton("➕ Добавить", callback_data="admin_promo_add"),
        InlineKeyboardButton("🗑 Удалить", callback_data="admin_promo_delete"),
        InlineKeyboardButton("◀️ Назад", callback_data="admin")
    )
    return keyboard

# -------------------- АДМИНСКИЕ КЛАВИАТУРЫ ДЛЯ ЗАЯВОК НА ВЫВОД --------------------
def get_admin_withdrawals_keyboard(withdrawals, page=0):
    keyboard = InlineKeyboardMarkup(row_width=1)
    for w in withdrawals:
        wid, user_id, amount, username, status, created = w
        text = f"#{wid} | {amount}⭐ | @{username} | {created[:10]}"
        keyboard.add(InlineKeyboardButton(text, callback_data=f"admin_withdrawal_{wid}"))
    # Пагинация
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"admin_withdrawals_page_{page-1}"))
    nav.append(InlineKeyboardButton(f"📄 {page+1}", callback_data="noop"))
    nav.append(InlineKeyboardButton("➡️", callback_data=f"admin_withdrawals_page_{page+1}"))
    if nav:
        keyboard.row(*nav)
    keyboard.add(InlineKeyboardButton("◀️ Назад", callback_data="admin"))
    return keyboard

# -------------------- АДМИНСКИЕ КЛАВИАТУРЫ ДЛЯ ИВЕНТОВ --------------------
def get_admin_events_keyboard(events):
    keyboard = InlineKeyboardMarkup(row_width=1)
    for e in events:
        eid, name, etype, mult, bonus, start, end, active = e
        status = "✅" if active else "❌"
        btn_text = f"{status} {name} ({etype})"
        keyboard.add(InlineKeyboardButton(btn_text, callback_data=f"admin_event_toggle_{eid}"))
    keyboard.add(InlineKeyboardButton("◀️ Назад", callback_data="admin"))
    return keyboard

# -------------------- КЛАВИАТУРА ДЛЯ СТАРЫХ ЗАДАНИЙ (если оставлена) --------------------
def get_tasks_keyboard(user_id, channels, completed_channels):
    keyboard = InlineKeyboardMarkup(row_width=1)
    for channel in channels:
        channel_db_id, channel_id, channel_username, channel_link, channel_type, is_required, deadline, max_subscribers, current_subscribers = channel
        if is_required:
            continue
        expired = False
        if deadline and datetime.strptime(deadline, '%Y-%m-%d %H:%M:%S') < datetime.now():
            expired = True
        if max_subscribers > 0 and current_subscribers >= max_subscribers:
            expired = True
        if expired:
            continue
        if channel_type == 'public' and channel_username:
            button_text = f"📢 Подписаться на {channel_username}"
            if channel_db_id in completed_channels:
                button_text = f"✅ {channel_username} (выполнено)"
                keyboard.add(InlineKeyboardButton(button_text, callback_data="task_completed"))
            else:
                if max_subscribers > 0:
                    progress = f" ({current_subscribers}/{max_subscribers})"
                    button_text += progress
                url = f"https://t.me/{channel_username.replace('@', '')}"
                keyboard.add(InlineKeyboardButton(button_text, url=url))
        elif channel_type == 'private' and channel_link:
            button_text = "🔒 Подписаться на приватный канал"
            if max_subscribers > 0:
                progress = f" ({current_subscribers}/{max_subscribers})"
                button_text += progress
            keyboard.add(InlineKeyboardButton(button_text, url=channel_link))
    keyboard.add(InlineKeyboardButton("✅ Проверить подписки", callback_data="check_subs"))
    keyboard.add(InlineKeyboardButton("◀️ Назад", callback_data="back_menu"))
    return keyboard