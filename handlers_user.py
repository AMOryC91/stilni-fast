# handlers_user.py
import asyncio
from datetime import datetime, timedelta, date
from aiogram import types
from aiogram.dispatcher import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

import database as db
from states import *
from keyboards import *
from utils import *
from config import ADMIN_IDS, REQUIRED_CHANNEL_ID, REQUIRED_CHANNEL_LINK, TECH_ADMIN_IDS, HUNT_777_BROADCAST, BACKUP_PATH, TASK_REWARD, REFERRAL_REWARD, DAILY_TASK_LIMIT
from subscription_checker import SubscriptionChecker
from loader import bot, dp

# Глобальные переменные
bot_username = None
subscription_checker = None

# -------------------- СТАРТ И РЕГИСТРАЦИЯ --------------------
@dp.message_handler(commands=['start'])
async def cmd_start(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    username = message.from_user.username
    
    db.create_user(user_id, username)
    db.update_user_activity(user_id)
    
    args = message.get_args()
    if args:
        try:
            referrer_id = int(args)
            if referrer_id == user_id:
                await show_main_menu(message)
                return
            if db.check_referral_exists(referrer_id, user_id):
                await show_main_menu(message)
                return
            captcha_data = db.get_captcha(user_id)
            if captcha_data:
                await show_main_menu(message)
                return
            referrer = db.get_user(referrer_id)
            if not referrer:
                await show_main_menu(message)
                return
            await state.update_data(referrer_id=referrer_id)
        except Exception as e:
            print(f"Ошибка при обработке реферальной ссылки: {e}")
    
    if not await check_required_channel_subscription(bot, user_id):
        required_channels = db.get_required_channels()
        if required_channels:
            channel = required_channels[0]
            _, _, channel_username, channel_link, _ = channel
            keyboard = get_required_channel_keyboard(channel_link if channel_link else f"https://t.me/{channel_username.replace('@', '')}")
            await message.answer(
                f"👋 <b>Добро пожаловать в Star Up!</b>\n\n"
                f"📢 <b>Для использования бота необходимо подписаться на наш канал:</b>\n"
                f"🔗 {channel_username or channel_link}\n\n"
                f"После подписки нажмите кнопку <b>'✅ Я подписался'</b>\n\n"
                f"💡 <b>Важно:</b>\n"
                f"• Подписка обязательна для работы с ботом\n"
                f"• После подписки вы получите бонусные звезды\n"
                f"• Без подписки функционал бота недоступен",
                parse_mode='HTML',
                reply_markup=keyboard
            )
            await RequiredChannelState.waiting_for_subscription.set()
            return
        else:
            if REQUIRED_CHANNEL_ID:
                try:
                    chat = await bot.get_chat(REQUIRED_CHANNEL_ID)
                    db.add_channel(
                        channel_id=REQUIRED_CHANNEL_ID,
                        channel_username=f"@{chat.username}" if chat.username else None,
                        channel_type='private',
                        channel_link=REQUIRED_CHANNEL_LINK or f"https://t.me/{chat.username}" if chat.username else None,
                        is_required=True
                    )
                    keyboard = get_required_channel_keyboard(REQUIRED_CHANNEL_LINK or f"https://t.me/{chat.username}" if chat.username else None)
                    await message.answer(
                        f"👋 <b>Добро пожаловать в Star Up!</b>\n\n"
                        f"📢 <b>Для использования бота необходимо подписаться на наш канал:</b>\n"
                        f"🔗 {REQUIRED_CHANNEL_LINK or f'@{chat.username}' if chat.username else 'приватный канал'}\n\n"
                        f"После подписки нажмите кнопку <b>'✅ Я подписался'</b>",
                        parse_mode='HTML',
                        reply_markup=keyboard
                    )
                    await RequiredChannelState.waiting_for_subscription.set()
                    return
                except Exception as e:
                    print(f"Ошибка при добавлении обязательного канала: {e}")
    
    if await check_required_channel_subscription(bot, user_id):
        db.set_required_channel_subscribed(user_id, True)
        data = await state.get_data()
        referrer_id = data.get('referrer_id')
        if referrer_id:
            captcha_result = db.create_captcha(referrer_id, user_id)
            if captcha_result is None:
                db.set_registration_completed(user_id, True)
                await show_main_menu(message)
                return
            num1, num2, answer = captcha_result
            await state.update_data(referrer_id=referrer_id, captcha_answer=answer, captcha_id=db.cursor.lastrowid)
            await CaptchaState.waiting_for_captcha.set()
            keyboard = get_captcha_keyboard()
            await message.answer(
                f"🔐 <b>Капча для подтверждения реферала</b>\n\n"
                f"🎯 <b>Задание:</b> Решите простой пример\n"
                f"🧮 <b>Пример:</b> <code>{num1} + {num2} = ?</code>\n\n"
                f"📝 <b>Введите ответ:</b>\n\n"
                f"💡 <b>Информация:</b>\n"
                f"• После решения капчи вы получите {REFERRAL_REWARD} звезды на баланс\n"
                f"• Ваш пригласитель тоже получит {REFERRAL_REWARD} звезды\n"
                f"• У вас есть 3 попытки",
                parse_mode='HTML',
                reply_markup=keyboard
            )
        else:
            db.set_registration_completed(user_id, True)
            await show_main_menu(message)
    else:
        keyboard = get_required_channel_keyboard(REQUIRED_CHANNEL_LINK)
        await message.answer(
            f"👋 <b>Добро пожаловать в Star Up!</b>\n\n"
            f"📢 <b>Для использования бота необходимо подписаться на наш канал:</b>\n"
            f"🔗 {REQUIRED_CHANNEL_LINK}\n\n"
            f"После подписки нажмите кнопку <b>'✅ Я подписался'</b>",
            parse_mode='HTML',
            reply_markup=keyboard
        )
        await RequiredChannelState.waiting_for_subscription.set()

@dp.callback_query_handler(lambda c: c.data == 'check_required_channel', state=RequiredChannelState.waiting_for_subscription)
async def check_required_channel_subscription_callback(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    if await check_required_channel_subscription(bot, user_id):
        await bot.answer_callback_query(callback_query.id, "✅ Подписка подтверждена!")
        db.set_required_channel_subscribed(user_id, True)
        data = await state.get_data()
        referrer_id = data.get('referrer_id')
        if referrer_id:
            if db.check_referral_exists(referrer_id, user_id):
                db.set_registration_completed(user_id, True)
                await state.finish()
                await show_main_menu(callback_query)
                return
            captcha_result = db.create_captcha(referrer_id, user_id)
            if captcha_result is None:
                db.set_registration_completed(user_id, True)
                await state.finish()
                await show_main_menu(callback_query)
                return
            num1, num2, answer = captcha_result
            await state.update_data(referrer_id=referrer_id, captcha_answer=answer, captcha_id=db.cursor.lastrowid)
            await CaptchaState.waiting_for_captcha.set()
            keyboard = get_captcha_keyboard()
            await callback_query.message.edit_text(
                f"✅ <b>Подписка подтверждена!</b>\n\n"
                f"🔐 <b>Теперь решите капчу для получения бонуса:</b>\n"
                f"🧮 <b>Пример:</b> <code>{num1} + {num2} = ?</code>\n\n"
                f"📝 <b>Введите ответ:</b>",
                parse_mode='HTML',
                reply_markup=keyboard
            )
        else:
            db.set_registration_completed(user_id, True)
            await state.finish()
            keyboard = get_registration_complete_keyboard()
            await callback_query.message.edit_text(
                f"🎉 <b>Регистрация завершена!</b>\n\n"
                f"✅ Вы успешно подписались на обязательный канал.\n"
                f"🚀 <b>Теперь вы можете начать зарабатывать!</b>\n\n"
                f"💰 <b>Возможности:</b>\n"
                f"• Приглашайте друзей и получайте бонусы\n"
                f"• Выполняйте задания за звезды\n"
                f"• Выводите заработанные звезды",
                parse_mode='HTML',
                reply_markup=keyboard
            )
    else:
        await bot.answer_callback_query(callback_query.id, "❌ Вы не подписаны на канал!", show_alert=True)

@dp.message_handler(state=CaptchaState.waiting_for_captcha)
async def process_captcha(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    referrer_id = data.get('referrer_id')
    expected_answer = data.get('captcha_answer')
    captcha_id = data.get('captcha_id')
    try:
        user_answer = int(message.text.strip())
        if user_answer == expected_answer:
            if db.check_referral_exists(referrer_id, user_id):
                await message.answer(
                    f"❌ <b>Ошибка!</b>\n\n"
                    f"Вы уже зарегистрированы по реферальной ссылке.\n"
                    f"Нельзя активировать одну ссылку несколько раз.",
                    parse_mode='HTML'
                )
                await state.finish()
                await show_main_menu(message)
                return
            success = db.process_successful_captcha(referrer_id, user_id)
            if not success:
                await message.answer(
                    f"❌ <b>Ошибка!</b>\n\n"
                    f"Вы уже зарегистрированы по реферальной ссылке.",
                    parse_mode='HTML'
                )
                await state.finish()
                await show_main_menu(message)
                return
            if await check_required_channel_subscription(bot, user_id):
                db.set_required_channel_subscribed(user_id, True)
                db.give_referral_reward(referrer_id, user_id)
                try:
                    await bot.send_message(
                        referrer_id,
                        f"🎉 Новый реферал!\n"
                        f"По вашей ссылке зарегистрировался @{message.from_user.username if message.from_user.username else 'пользователь'}!\n"
                        f"📈 На ваш баланс зачислено {REFERRAL_REWARD} звезды!"
                    )
                except Exception as e:
                    print(f"Не удалось отправить уведомление рефереру: {e}")
                await message.answer(
                    f"✅ <b>Капча пройдена успешно!</b>\n\n"
                    f"🎉 <b>Поздравляем!</b>\n"
                    f"💰 <b>На ваш баланс зачислено {REFERRAL_REWARD} звезды!</b>\n"
                    f"👥 <b>Ваш пригласитель тоже получил {REFERRAL_REWARD} звезды</b>\n\n"
                    f"🚀 <b>Теперь вы можете начать зарабатывать!</b>",
                    parse_mode='HTML'
                )
                await state.finish()
                await show_main_menu(message)
            else:
                await message.answer(
                    f"✅ <b>Капча пройдена успешно!</b>\n\n"
                    f"⚠️ <b>Но вы не подписаны на обязательный канал!</b>\n"
                    f"📢 Пожалуйста, подпишитесь на канал для получения бонусов.",
                    parse_mode='HTML'
                )
                await state.finish()
                await show_main_menu(message)
        else:
            db.increment_captcha_attempts(captcha_id)
            captcha_data = db.get_captcha(user_id)
            if captcha_data:
                captcha_id_db, referrer_id_db, referred_id_db, num1, num2, operation, answer, attempts, created_at = captcha_data
                if attempts >= 3:
                    db.delete_captcha(captcha_id_db)
                    await message.answer(
                        f"❌ <b>Превышено количество попыток!</b>\n\n"
                        f"⚠️ <b>К сожалению, вы не прошли капчу</b>\n"
                        f"🔄 <b>Вы можете зарегистрироваться заново без реферальной ссылки</b>\n"
                        f"💡 <b>Или попросите пригласителя отправить новую ссылку</b>",
                        parse_mode='HTML'
                    )
                    await state.finish()
                    await show_main_menu(message)
                    return
                keyboard = get_captcha_keyboard()
                await message.answer(
                    f"❌ <b>Неправильный ответ!</b>\n\n"
                    f"🎯 <b>Попробуйте еще раз:</b>\n"
                    f"🧮 <b>Пример:</b> <code>{num1} + {num2} = ?</code>\n\n"
                    f"📊 <b>Попыток использовано:</b> {attempts}/3\n"
                    f"📝 <b>Введите ответ:</b>",
                    parse_mode='HTML',
                    reply_markup=keyboard
                )
    except ValueError:
        await message.answer(
            "❌ <b>Некорректный ввод!</b>\n\n"
            "📝 <b>Пожалуйста, введите число</b>\n"
            "💡 <b>Пример ответа:</b> <code>25</code>",
            parse_mode='HTML'
        )

@dp.callback_query_handler(lambda c: c.data == 'skip_captcha', state=CaptchaState.waiting_for_captcha)
async def skip_captcha(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    captcha_data = db.get_captcha(user_id)
    if captcha_data:
        captcha_id = captcha_data[0]
        db.delete_captcha(captcha_id)
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.answer(
        "⏭️ <b>Капча пропущена</b>\n\n"
        "🚀 <b>Вы можете начать пользоваться ботом</b>\n"
        "💡 <b>Но бонусы за реферала не будут начислены</b>",
        parse_mode='HTML'
    )
    await state.finish()
    db.set_registration_completed(user_id, True)
    await show_main_menu(callback_query.message)

@dp.callback_query_handler(lambda c: c.data == 'start_earning')
async def start_earning(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await show_main_menu(callback_query)

async def show_main_menu(message_or_call):
    if isinstance(message_or_call, types.Message):
        message = message_or_call
    else:
        message = message_or_call.message
    user_id = message.chat.id
    balance = db.get_balance(user_id)
    db.update_user_activity(user_id)
    keyboard = get_main_menu_keyboard()
    text = (
        f"✨ <b>Добро пожаловать в Star Up!</b> ✨\n\n"
        f"🪙 <b>Ваш баланс:</b> <code>{balance} звезд</code>\n\n"
        f"🚀 <b>Зарабатывай звезды:</b>\n"
        f"• Приглашай друзей - <b>{REFERRAL_REWARD} звезды</b> за каждого\n"
        f"• Выполняй задания - <b>{TASK_REWARD} звезды</b> за подписку\n"
        f"• Активируй промокоды\n\n"
        f"🎯 <b>Выбирай действие:</b>"
    )
    if isinstance(message_or_call, types.Message):
        await message.answer(text, parse_mode='HTML', reply_markup=keyboard)
    else:
        await message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

# -------------------- ЗАРАБОТОК (РЕФЕРАЛЫ) --------------------
@dp.callback_query_handler(lambda c: c.data == 'earn')
async def process_earn(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    global bot_username
    if not bot_username:
        bot_info = await bot.get_me()
        bot_username = bot_info.username
    ref_link = f"https://t.me/{bot_username}?start={user_id}"
    cursor = db.conn.cursor()
    cursor.execute('SELECT referrals, earned_from_refs FROM users WHERE user_id = ?', (user_id,))
    user_data = cursor.fetchone()
    referrals = user_data[0] if user_data else 0
    earned = user_data[1] if user_data else 0
    keyboard = get_back_to_menu_keyboard()
    text = (
        f"💰 <b>Заработок звезд</b>\n\n"
        f"📊 <b>Ваша реферальная статистика:</b>\n"
        f"• Приглашено друзей: <code>{referrals}</code>\n"
        f"• Заработано с рефералов: <code>{earned} звезд</code>\n\n"
        f"🔗 <b>Ваша реферальная ссылка:</b>\n"
        f"<code>{ref_link}</code>\n\n"
        f"💡 <b>Как работает:</b>\n"
        f"1. Отправь друзьям ссылку выше\n"
        f"2. За каждого друга получишь <b>{REFERRAL_REWARD} звезды</b>\n"
        f"3. Твой друг тоже получит бонус!"
    )
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

# -------------------- ЗАДАНИЯ (НОВАЯ СИСТЕМА) --------------------
@dp.callback_query_handler(lambda c: c.data == 'tasks')
async def process_tasks(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    if not db.is_registration_completed(user_id):
        await bot.answer_callback_query(callback_query.id, "❌ Сначала завершите регистрацию! Подпишитесь на обязательный канал.", show_alert=True)
        return
    await show_next_task(callback_query.message, user_id, state)

async def show_next_task(message, user_id, state: FSMContext):
    # Проверяем дневной лимит
    daily_count = db.get_daily_task_count(user_id)
    if daily_count >= DAILY_TASK_LIMIT:
        await message.edit_text(
            f"⚠️ <b>Вы достигли дневного лимита заданий ({DAILY_TASK_LIMIT}).</b>\n\nПопробуйте снова завтра.",
            parse_mode='HTML',
            reply_markup=get_back_to_menu_keyboard()
        )
        await state.finish()
        return

    next_task = db.get_next_task(user_id)
    if not next_task:
        await message.edit_text(
            "🎉 <b>Все задания выполнены!</b>\n\nЗагляните позже, появятся новые.",
            parse_mode='HTML',
            reply_markup=get_back_to_menu_keyboard()
        )
        await state.finish()
        return

    # Сохраняем текущее задание в состоянии
    await state.update_data(current_task=next_task)
    await TaskState.viewing.set()

    task_id, channel_id, username, link, ctype, required, deadline, max_sub, cur_sub = next_task
    text = (
        f"📋 <b>Задание</b>\n\n"
        f"📢 <b>Канал:</b> {username or 'приватный'}\n"
        f"👥 <b>Подписалось:</b> {cur_sub}/{max_sub if max_sub>0 else '∞'}\n"
        f"💰 <b>Награда:</b> {TASK_REWARD} ⭐\n\n"
        f"⬇️ <b>Действия:</b>"
    )
    keyboard = get_single_task_keyboard(next_task, task_id)
    await message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data.startswith('task_confirm_'), state=TaskState.viewing)
async def process_task_confirm(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    task_id = int(callback_query.data.split('_')[2])
    data = await state.get_data()
    current_task = data.get('current_task')
    if not current_task or current_task[0] != task_id:
        await bot.answer_callback_query(callback_query.id, "❌ Задание устарело. Попробуйте снова.", show_alert=True)
        await state.finish()
        await show_next_task(callback_query.message, user_id, state)
        return

    # Проверяем подписку
    channel = current_task
    chat_identifier = channel[1] if channel[4] == 'private' else channel[2]  # channel_id или username
    try:
        chat_member = await bot.get_chat_member(chat_id=chat_identifier, user_id=user_id)
        is_subscribed = chat_member.status in ['member', 'administrator', 'creator']
    except Exception as e:
        await bot.answer_callback_query(callback_query.id, "❌ Ошибка проверки подписки. Попробуйте позже.", show_alert=True)
        return

    if not is_subscribed:
        await bot.answer_callback_query(callback_query.id, "❌ Вы не подписались на этот канал!", show_alert=True)
        return

    # Проверяем дневной лимит (ещё раз)
    daily_count = db.get_daily_task_count(user_id)
    if daily_count >= DAILY_TASK_LIMIT:
        await callback_query.message.edit_text(
            f"⚠️ <b>Вы достигли дневного лимита заданий ({DAILY_TASK_LIMIT}).</b>\n\nПопробуйте завтра.",
            parse_mode='HTML',
            reply_markup=get_back_to_menu_keyboard()
        )
        await state.finish()
        return

    # Начисляем награду
    db.complete_task(user_id, task_id, TASK_REWARD)
    db.update_balance(user_id, TASK_REWARD, f"Награда за задание {channel[2] or channel[1]}")
    db.increment_daily_task_count(user_id)

    await bot.answer_callback_query(callback_query.id, f"✅ +{TASK_REWARD} ⭐")
    await callback_query.message.answer(
        f"✅ <b>Задание выполнено!</b>\n\n💰 Получено {TASK_REWARD} ⭐",
        parse_mode='HTML'
    )
    # Показываем следующее задание
    await show_next_task(callback_query.message, user_id, state)

@dp.callback_query_handler(lambda c: c.data.startswith('task_skip_'), state=TaskState.viewing)
async def process_task_skip(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    task_id = int(callback_query.data.split('_')[2])
    data = await state.get_data()
    current_task = data.get('current_task')
    if not current_task or current_task[0] != task_id:
        await bot.answer_callback_query(callback_query.id, "❌ Задание устарело. Попробуйте снова.", show_alert=True)
        await state.finish()
        await show_next_task(callback_query.message, user_id, state)
        return

    # Помечаем как пропущенное
    db.skip_task(user_id, task_id)
    await bot.answer_callback_query(callback_query.id, "⏭ Задание пропущено")
    await show_next_task(callback_query.message, user_id, state)

# -------------------- ВЫВОД --------------------
@dp.callback_query_handler(lambda c: c.data == 'withdraw')
async def process_withdraw(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    if not db.is_registration_completed(user_id):
        await bot.answer_callback_query(callback_query.id, "❌ Сначала завершите регистрацию! Подпишитесь на обязательный канал.", show_alert=True)
        return
    balance = db.get_balance(user_id)
    keyboard = get_withdrawal_keyboard()
    text = (
        f"💳 <b>Вывод звезд</b>\n\n"
        f"💰 <b>Доступно для вывода:</b> <code>{balance} звезд</code>\n\n"
        f"🎯 <b>Выбери сумму:</b>\n"
        f"• 15 звёзд - минимальный вывод\n"
        f"• 100 звёзд - максимальный за раз\n\n"
        f"📝 <b>Как это работает:</b>\n"
        f"1. Выбери сумму вывода\n"
        f"2. Укажи @username для получения\n"
        f"3. Ожидай обработки заявки\n"
        f"4. Получай выплату!\n\n"
        f"⏰ <b>Время обработки:</b> до 24 часов"
    )
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data.startswith('withdraw_'))
async def process_withdraw_amount(callback_query: types.CallbackQuery, state: FSMContext):
    amount = int(callback_query.data.split('_')[1])
    user_id = callback_query.from_user.id
    balance = db.get_balance(user_id)
    if balance < amount:
        await bot.answer_callback_query(callback_query.id, f"❌ Недостаточно звезд. Ваш баланс: {balance}", show_alert=True)
        return
    await bot.answer_callback_query(callback_query.id)
    await state.update_data(amount=amount)
    await WithdrawalState.waiting_for_username.set()
    keyboard = get_back_to_menu_keyboard()
    await callback_query.message.edit_text(
        f"💳 <b>Вывод {amount} звезд</b>\n\n"
        f"📝 <b>Введите ваш @username в Telegram:</b>\n\n"
        f"💡 <b>Важно:</b>\n"
        f"• Укажите действующий @username\n"
        f"• Убедитесь, что у вас открытый профиль\n"
        f"• Вывод осуществляется только на @username\n\n"
        f"❌ <b>Не принимаются:</b>\n"
        f"• Номера телефонов\n"
        f"• Ссылки на каналы\n"
        f"• Другие идентификаторы",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.callback_query_handler(lambda c: c.data == 'custom_withdraw')
async def custom_withdraw(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    balance = db.get_balance(user_id)
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("◀️ Назад", callback_data="withdraw"))
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        f"🏦 <b>Другая сумма</b>\n\n"
        f"💰 <b>Доступно:</b> <code>{balance} звезд</code>\n\n"
        f"📝 <b>Как вывести другую сумма:</b>\n"
        f"1. Отправьте сообщение в формате:\n"
        f"<code>/withdraw [сумма] [@username]</code>\n\n"
        f"💡 <b>Пример:</b>\n"
        f"<code>/withdraw 75 @ваш_username</code>\n\n"
        f"⚠️ <b>Условия:</b>\n"
        f"• Минимальная сумма: 15 звезд\n"
        f"• Максимальная сумма: ваш баланс\n"
        f"• Только действующий @username",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.message_handler(commands=['withdraw'])
async def cmd_withdraw(message: types.Message):
    user_id = message.from_user.id
    args = message.text.split()
    if not db.is_registration_completed(user_id):
        await message.answer(
            "❌ <b>Сначала завершите регистрацию!</b>\n\n"
            "📢 Для использования бота необходимо подписаться на обязательный канал.",
            parse_mode='HTML'
        )
        return
    if len(args) != 3:
        await message.answer(
            "❌ <b>Неверный формат</b>\n\n"
            "📝 <b>Используйте:</b>\n"
            "<code>/withdraw [сумма] [@username]</code>\n\n"
            "💡 <b>Пример:</b>\n"
            "<code>/withdraw 50 @username</code>",
            parse_mode='HTML'
        )
        return
    try:
        amount = int(args[1])
        username = args[2]
        if not username.startswith('@'):
            username = '@' + username
        balance = db.get_balance(user_id)
        if amount < 15:
            await message.answer("❌ Минимальная сумма вывода - 15 звезд")
            return
        if amount > balance:
            await message.answer(f"❌ Недостаточно звезд. Ваш баланс: {balance}")
            return
        db.update_balance(user_id, -amount, f"Вывод средств на {username}")
        withdrawal_id = db.add_withdrawal(user_id, amount, username)
        admin_keyboard = get_admin_withdrawal_keyboard(withdrawal_id)
        for admin_id in ADMIN_IDS:
            try:
                await bot.send_message(
                    admin_id,
                    f"📋 <b>НОВАЯ ЗАЯВКА НА ВЫВОД #{withdrawal_id}</b>\n\n"
                    f"💰 <b>Сумма:</b> {amount} звезд\n"
                    f"👤 <b>Получатель:</b> {username}\n"
                    f"👥 <b>User ID:</b> {user_id}\n"
                    f"⏰ <b>Время:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                    f"📊 <b>Статус:</b> ⏳ Ожидает подтверждения",
                    parse_mode='HTML',
                    reply_markup=admin_keyboard
                )
            except Exception as e:
                print(f"Не удалось отправить заявку администратору {admin_id}: {e}")
        await message.answer(
            f"✅ <b>Заявка создана!</b>\n\n"
            f"💰 <b>Сумма:</b> {amount} звезд\n"
            f"👤 <b>Получатель:</b> {username}\n"
            f"🆔 <b>Номер заявки:</b> {withdrawal_id}\n\n"
            f"⏳ <b>Статус:</b> Ожидает обработки\n"
            f"📞 <b>Связь:</b> @{bot_username}",
            parse_mode='HTML'
        )
    except ValueError:
        await message.answer("❌ Сумма должна быть числом")

@dp.message_handler(state=WithdrawalState.waiting_for_username)
async def process_username(message: types.Message, state: FSMContext):
    username = message.text.strip()
    user_id = message.from_user.id
    data = await state.get_data()
    amount = data['amount']
    if not username.startswith('@'):
        username = '@' + username
    balance = db.get_balance(user_id)
    if balance < amount:
        await message.answer(f"❌ Недостаточно звезд. Ваш баланс: {balance}")
        await state.finish()
        await show_main_menu(message)
        return
    db.update_balance(user_id, -amount, f"Вывод средств на {username}")
    withdrawal_id = db.add_withdrawal(user_id, amount, username)
    admin_keyboard = get_admin_withdrawal_keyboard(withdrawal_id)
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"📋 <b>НОВАЯ ЗАЯВКА НА ВЫВОД #{withdrawal_id}</b>\n\n"
                f"💰 <b>Сумма:</b> {amount} звезд\n"
                f"👤 <b>Получатель:</b> {username}\n"
                f"👥 <b>User ID:</b> {user_id}\n"
                f"⏰ <b>Время:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                f"📊 <b>Статус:</b> ⏳ Ожидает подтверждения",
                parse_mode='HTML',
                reply_markup=admin_keyboard
            )
        except Exception as e:
            print(f"Не удалось отправить заявку администратору {admin_id}: {e}")
    await message.answer(
        f"✅ <b>Заявка создана!</b>\n\n"
        f"💰 <b>Сумма:</b> {amount} звёзд\n"
        f"👤 <b>Получатель:</b> {username}\n"
        f"🆔 <b>Номер заявки:</b> {withdrawal_id}\n\n"
        f"⏳ <b>Статус:</b> Ожидает обработки\n"
        f"📞 <b>Связь:</b> @{bot_username}",
        parse_mode='HTML'
    )
    await state.finish()
    await show_main_menu(message)

# -------------------- ПРОФИЛЬ --------------------
@dp.callback_query_handler(lambda c: c.data == 'profile')
async def process_profile(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    balance = db.get_balance(user_id)
    cursor = db.conn.cursor()
    cursor.execute('SELECT referrals, earned_from_refs FROM users WHERE user_id = ?', (user_id,))
    user_data = cursor.fetchone()
    referrals = user_data[0] if user_data else 0
    earned_refs = user_data[1] if user_data else 0
    completed_tasks = len(db.get_user_completed_tasks(user_id))
    text = get_user_info_text(user_id, callback_query.from_user.username, balance, referrals, earned_refs, completed_tasks)
    keyboard = get_profile_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'my_stats')
async def my_stats(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    balance = db.get_balance(user_id)
    cursor = db.conn.cursor()
    cursor.execute('SELECT referrals, earned_from_refs FROM users WHERE user_id = ?', (user_id,))
    user_data = cursor.fetchone()
    referrals = user_data[0] if user_data else 0
    earned_refs = user_data[1] if user_data else 0
    completed_tasks = len(db.get_user_completed_tasks(user_id))
    cursor.execute('SELECT COUNT(*) FROM promo_activations WHERE user_id = ?', (user_id,))
    activated_promos = cursor.fetchone()[0]
    total_earned = earned_refs + (completed_tasks * TASK_REWARD) + balance
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("◀️ Назад", callback_data="profile"))
    text = (
        f"📊 <b>Моя статистика</b>\n\n"
        f"💰 <b>Финансы:</b>\n"
        f"• Текущий баланс: <code>{balance} звезд</code>\n"
        f"• Всего заработано: <code>{total_earned} звезд</code>\n"
        f"• Заработано с рефералов: <code>{earned_refs} звезд</code>\n\n"
        f"🎯 <b>Активность:</b>\n"
        f"• Приглашено друзей: <code>{referrals}</code>\n"
        f"• Выполнено заданий: <code>{completed_tasks}</code>\n"
        f"• Активировано промокодов: <code>{activated_promos}</code>\n\n"
        f"🏆 <b>Рейтинг:</b>\n"
        f"• Реферальный ранг: <code>#{referrals + 1}</code>\n"
        f"• Активность: <code>Высокая</code>\n\n"
        f"🚀 <b>Продолжай в том же духе!</b>"
    )
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'activate_promo')
async def activate_promo_callback(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await PromoState.waiting_for_promo.set()
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("◀️ Отмена", callback_data="profile"))
    await callback_query.message.edit_text(
        f"🎁 <b>Активация промокода</b>\n\n"
        f"✨ <b>Введите промокод:</b>\n\n"
        f"💡 <b>Как получить промокод:</b>\n"
        f"• Следите за новостями бота\n"
        f"• Участвуйте в конкурсах\n"
        f"• Специальные акции\n\n"
        f"🎯 <b>Пример промокода:</b> <code>WELCOME2024</code>\n\n"
        f"⚠️ <b>Внимание:</b>\n"
        f"• Промокод активируется один раз\n"
        f"• Учитывайте регистр букв\n"
        f"• Срок действия ограничен",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.message_handler(state=PromoState.waiting_for_promo)
async def process_promo(message: types.Message, state: FSMContext):
    promo_code = message.text.strip()
    user_id = message.from_user.id
    if not db.is_registration_completed(user_id):
        await message.answer(
            "❌ <b>Сначала завершите регистрацию!</b>\n\n"
            "📢 Для использования бота необходимо подписаться на обязательный канал.",
            parse_mode='HTML'
        )
        await state.finish()
        return
    promo = db.get_promo(promo_code)
    if not promo:
        await message.answer(
            "❌ <b>Промокод не найден</b>\n\n"
            "💡 <b>Возможные причины:</b>\n"
            "• Промокод введен неверно\n"
            "• Промокод закончился\n"
            "• Промокод еще не активирован\n\n"
            "🔄 <b>Попробуйте еще раз</b>",
            parse_mode='HTML'
        )
        await state.finish()
        await show_main_menu(message)
        return
    promo_id = promo[0]
    success, result_message = db.activate_promo(user_id, promo_id)
    if success:
        stars = promo[2]
        await message.answer(
            f"🎉 <b>Поздравляем!</b>\n\n"
            f"✅ <b>Промокод активирован</b>\n"
            f"🎁 <b>Получено:</b> {stars} звезд\n"
            f"💰 <b>Новый баланс:</b> {db.get_balance(user_id)} звезд\n\n"
            f"✨ <b>Спасибо за активность!</b>",
            parse_mode='HTML'
        )
    else:
        await message.answer(
            f"❌ <b>Не удалось активировать</b>\n\n"
            f"{result_message}\n\n"
            f"🔄 <b>Попробуйте другой промокод</b>",
            parse_mode='HTML'
        )
    await state.finish()
    await show_main_menu(message)

# -------------------- ТОПЫ И СТАТИСТИКА --------------------
@dp.callback_query_handler(lambda c: c.data == 'top_ref')
async def top_referrers(callback_query: types.CallbackQuery):
    top_users = db.get_top_referrers(15)
    if not top_users:
        text = "🏆 <b>Топ рефералов</b>\n\n😔 Пока никто не пригласил друзей...\n\n🚀 Стань первым в топе!"
    else:
        text = "🏆 <b>ТОП-15 Рефералов</b>\n\n"
        for idx, (user_id, username, referrals, earned) in enumerate(top_users, 1):
            username_display = f"@{username}" if username else f"ID: {user_id}"
            medal = "🥇" if idx == 1 else "🥈" if idx == 2 else "🥉" if idx == 3 else f"{idx}."
            text += f"{medal} {username_display}\n   👥 {referrals} друзей | 💰 {earned} звезд\n\n"
    keyboard = get_back_to_menu_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'stats_user')
async def user_stats(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    cursor = db.conn.cursor()
    cursor.execute('SELECT referrals, earned_from_refs FROM users WHERE user_id = ?', (user_id,))
    user_data = cursor.fetchone()
    referrals = user_data[0] if user_data else 0
    earned_refs = user_data[1] if user_data else 0
    stats = db.get_user_stats()
    cursor.execute('SELECT COUNT(*) + 1 FROM users WHERE referrals > (SELECT referrals FROM users WHERE user_id = ?)', (user_id,))
    top_position = cursor.fetchone()[0]
    text = (
        f"📊 <b>Общая статистика</b>\n\n"
        f"👥 <b>Пользователи:</b>\n"
        f"• Всего пользователей: <code>{stats['total_users']}</code>\n"
        f"• Ваша позиция в топе: <code>#{top_position}</code>\n\n"
        f"💰 <b>Экономика:</b>\n"
        f"• Всего звезд в системе: <code>{stats['total_stars']}</code>\n"
        f"• Всего каналов: <code>{stats['total_channels']}</code>\n\n"
        f"🎯 <b>Ваши показатели:</b>\n"
        f"• Приглашено друзей: <code>{referrals}</code>\n"
        f"• Заработано с рефералов: <code>{earned_refs} звезд</code>\n\n"
        f"🚀 <b>Цель:</b> Попасть в ТОП-3 рефералов!"
    )
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("🏆 Топ рефералов", callback_data="top_ref"))
    keyboard.add(InlineKeyboardButton("◀️ Назад", callback_data="back_menu"))
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'back_menu')
async def back_to_menu(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await show_main_menu(callback_query)

# -------------------- КАЗИНО --------------------
@dp.callback_query_handler(lambda c: c.data == 'casino')
async def casino_menu(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    if not db.is_registration_completed(user_id):
        await bot.answer_callback_query(callback_query.id, "❌ Сначала завершите регистрацию!", show_alert=True)
        return
    balance = db.get_balance(user_id)
    keyboard = get_casino_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        f"🎰 <b>Казино</b>\n\n"
        f"💰 Ваш баланс: <code>{balance} ⭐</code>\n\n"
        f"🎲 <b>Правила:</b>\n"
        f"• Выберите ставку\n"
        f"• Бот кинет игральный автомат (🎰)\n"
        f"• Выигрыш: три семерки (777) = x5\n"
        f"• Во время ивента множитель может быть x8!\n"
        f"• При проигрыше ставка сгорает\n\n"
        f"🎯 <b>Выберите ставку:</b>",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.callback_query_handler(lambda c: c.data.startswith('casino_'))
async def casino_play(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    bet = int(callback_query.data.split('_')[1])
    balance = db.get_balance(user_id)
    if balance < bet:
        await bot.answer_callback_query(callback_query.id, f"❌ Недостаточно средств. Ваш баланс: {balance} ⭐", show_alert=True)
        return

    # Определяем множитель: базовый 5, если есть активный ивент casino, используем его множитель (например, 8)
    event = db.get_active_event('casino')
    if event:
        multiplier = event[3]  # multiplier из ивента
        event_text = "🎉 ИВЕНТ x{}!".format(multiplier)
    else:
        multiplier = 5
        event_text = ""

    msg = await bot.send_dice(user_id, emoji='🎰')
    await asyncio.sleep(3)
    value = msg.dice.value
    win = 0
    result_text = ""
    if value == 64:
        win = bet * multiplier
        result_text = f"🎉 <b>ДЖЕКПОТ! 777!</b> x{multiplier}\n"
        result_text += f"💰 Вы выиграли <b>{win} ⭐</b>!\n"
        if event_text:
            result_text += event_text + "\n"
        if HUNT_777_BROADCAST and db.get_user(user_id):
            username = callback_query.from_user.username or f"id{user_id}"
            await bot.send_message(
                user_id,
                f"🎉 @{username} поймал 777 в казино! Поздравляем!"
            )
    else:
        if 60 <= value <= 63:
            result_text = f"😱 <b>Почти!</b> До 777 совсем немного... (выпало {value})\n"
        else:
            result_text = f"❌ Выпало {value}. Повезет в следующий раз!\n"
        win = 0

    db.update_balance(user_id, -bet, f"Ставка в казино")
    if win > 0:
        db.update_balance(user_id, win, f"Выигрыш в казино (x{multiplier})")
    db.add_casino_game(user_id, bet, value, win, multiplier)

    new_balance = db.get_balance(user_id)
    result_text += f"\n💰 Текущий баланс: <code>{new_balance} ⭐</code>"
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("🎰 Играть еще", callback_data="casino"),
        InlineKeyboardButton("◀️ Назад", callback_data="back_menu")
    )
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(result_text, parse_mode='HTML', reply_markup=keyboard)

# -------------------- РЕЙТИНГ --------------------
@dp.callback_query_handler(lambda c: c.data == 'rating_menu')
async def rating_menu(callback_query: types.CallbackQuery):
    keyboard = get_rating_menu_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        "🏆 <b>Рейтинги</b>\n\n"
        "Выберите категорию:",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.callback_query_handler(lambda c: c.data == 'rating_ref')
async def rating_ref(callback_query: types.CallbackQuery):
    top = db.get_top_by_referrals(15)
    text = "🏆 <b>Топ по рефералам</b>\n\n"
    if not top:
        text += "😔 Пока никого нет."
    else:
        for idx, (user_id, username, referrals) in enumerate(top, 1):
            medal = "🥇" if idx == 1 else "🥈" if idx == 2 else "🥉" if idx == 3 else f"{idx}."
            username_display = f"@{username}" if username else f"ID: {user_id}"
            text += f"{medal} {username_display} — {referrals} реф.\n"
    keyboard = get_back_to_menu_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'rating_balance')
async def rating_balance(callback_query: types.CallbackQuery):
    top = db.get_top_by_balance(15)
    text = "🏆 <b>Топ по балансу</b>\n\n"
    if not top:
        text += "😔 Пока никого нет."
    else:
        for idx, (user_id, username, balance) in enumerate(top, 1):
            medal = "🥇" if idx == 1 else "🥈" if idx == 2 else "🥉" if idx == 3 else f"{idx}."
            username_display = f"@{username}" if username else f"ID: {user_id}"
            text += f"{medal} {username_display} — {balance} ⭐\n"
    keyboard = get_back_to_menu_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'rating_casino')
async def rating_casino(callback_query: types.CallbackQuery):
    top = db.get_top_by_casino_wins(15)
    text = "🏆 <b>Топ по выигрышам в казино</b>\n\n"
    if not top:
        text += "😔 Пока никого нет."
    else:
        for idx, (user_id, username, wins) in enumerate(top, 1):
            medal = "🥇" if idx == 1 else "🥈" if idx == 2 else "🥉" if idx == 3 else f"{idx}."
            username_display = f"@{username}" if username else f"ID: {user_id}"
            text += f"{medal} {username_display} — {wins} ⭐\n"
    keyboard = get_back_to_menu_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data == 'user_history')
async def user_history(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    history = db.get_user_full_history(user_id)
    text = f"📜 <b>История пользователя @{callback_query.from_user.username or user_id}</b>\n\n"
    text += "💰 <b>Последние транзакции:</b>\n"
    if history['transactions']:
        for t in history['transactions'][:5]:
            amount, ttype, desc, date = t
            sign = "+" if amount > 0 else ""
            date_str = date.split()[0] if date else ""
            text += f"{sign}{amount} ⭐ — {desc} ({date_str})\n"
    else:
        text += "Нет транзакций\n"
    text += "\n👥 <b>Рефералы:</b>\n"
    if history['referrals']:
        text += f"Всего: {len(history['referrals'])}\n"
    else:
        text += "Нет рефералов\n"
    text += "\n🎰 <b>Казино:</b>\n"
    if history['casino']:
        total_bet = sum(g[0] for g in history['casino'])
        total_win = sum(g[2] for g in history['casino'])
        text += f"Игр: {len(history['casino'])}, ставок: {total_bet} ⭐, выигрыш: {total_win} ⭐\n"
    else:
        text += "Нет игр\n"
    text += "\n📋 <b>Выполненные задания:</b>\n"
    if history['tasks']:
        text += f"Всего: {len(history['tasks'])}\n"
    else:
        text += "Нет выполненных заданий\n"
    keyboard = get_back_to_menu_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)

# -------------------- РЕФЕРАЛЬНАЯ СИСТЕМА --------------------
@dp.callback_query_handler(lambda c: c.data == 'referral_system')
async def referral_system(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    if not db.is_registration_completed(user_id):
        await bot.answer_callback_query(callback_query.id, "❌ Сначала завершите регистрацию!", show_alert=True)
        return
    keyboard = get_referral_system_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(
        "👥 <b>Реферальная система</b>\n\n"
        "Приглашайте друзей и получайте бонусы!",
        parse_mode='HTML',
        reply_markup=keyboard
    )

@dp.callback_query_handler(lambda c: c.data == 'get_ref_link')
async def get_ref_link(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    global bot_username
    ref_link = f"https://t.me/{bot_username}?start={user_id}"
    await bot.send_message(
        user_id,
        f"🔗 <b>Ваша реферальная ссылка:</b>\n\n"
        f"<code>{ref_link}</code>\n\n"
        f"📋 Нажмите на ссылку выше, чтобы скопировать.",
        parse_mode='HTML'
    )
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data == 'my_referrals')
async def my_referrals(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    referrals = db.get_referrals_by_user(user_id)
    if not referrals:
        text = "👥 У вас пока нет рефералов. Пригласите друзей!"
    else:
        text = "👥 <b>Ваши рефералы:</b>\n\n"
        for idx, (ref_id, username, date) in enumerate(referrals, 1):
            username_display = f"@{username}" if username else f"ID: {ref_id}"
            date_str = date.split()[0] if date else "неизвестно"
            text += f"{idx}. {username_display} (с {date_str})\n"
    keyboard = get_back_to_menu_keyboard()
    await bot.answer_callback_query(callback_query.id)
    await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)