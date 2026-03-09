# subscription_checker.py
import asyncio
from datetime import datetime
from aiogram import Bot
import database as db
from utils import check_required_channel_subscription, process_unsubscription
from config import CHECK_SUBSCRIPTION_INTERVAL, REQUIRED_CHANNEL_LINK, TASK_REWARD

class SubscriptionChecker:
    def __init__(self, bot: Bot, check_interval: int = CHECK_SUBSCRIPTION_INTERVAL):
        self.bot = bot
        self.check_interval = check_interval
        self.is_running = False
    
    async def start(self):
        self.is_running = True
        print(f"✅ Запущена проверка подписок (интервал: {self.check_interval} сек)")
        while self.is_running:
            try:
                await self.check_all_users_subscriptions()
                await asyncio.sleep(self.check_interval)
            except Exception as e:
                print(f"❌ Ошибка в проверке подписок: {e}")
                await asyncio.sleep(60)
    
    async def stop(self):
        self.is_running = False
        print("⏹️ Проверка подписок остановлена")
    
    async def check_all_users_subscriptions(self):
        try:
            all_users = db.get_all_users()
            print(f"🔍 Проверяю подписки {len(all_users)} пользователей...")
            for user in all_users:
                user_id = user[0]
                if db.is_banned(user_id):
                    continue
                await self.check_user_subscription(user_id)
                await asyncio.sleep(0.1)
        except Exception as e:
            print(f"❌ Ошибка при проверке подписок: {e}")
    
    async def check_user_subscription(self, user_id: int):
        try:
            # 1. Проверка обязательного канала
            is_subscribed = await check_required_channel_subscription(self.bot, user_id)
            if not is_subscribed:
                if db.is_required_channel_subscribed(user_id):
                    print(f"⚠️ Пользователь {user_id} отписался от обязательного канала")
                    await process_unsubscription(self.bot, user_id)
                    try:
                        from keyboards import get_required_channel_keyboard
                        keyboard = get_required_channel_keyboard(REQUIRED_CHANNEL_LINK)
                        await self.bot.send_message(
                            user_id,
                            f"⚠️ <b>Внимание!</b>\n\n"
                            f"Вы отписались от обязательного канала.\n"
                            f"Для продолжения работы с ботом необходимо снова подписаться.\n\n"
                            f"📢 <b>Обязательный канал:</b>\n"
                            f"{REQUIRED_CHANNEL_LINK}",
                            parse_mode='HTML',
                            reply_markup=keyboard
                        )
                    except:
                        pass
            else:
                if not db.is_required_channel_subscribed(user_id):
                    db.set_required_channel_subscribed(user_id, True)
                    if not db.is_registration_completed(user_id):
                        from utils import complete_user_registration
                        if await complete_user_registration(self.bot, user_id):
                            try:
                                await self.bot.send_message(
                                    user_id,
                                    f"🎉 <b>Регистрация завершена!</b>\n\n"
                                    f"✅ Вы успешно подписались на обязательный канал.\n"
                                    f"💰 На ваш баланс зачислено {REFERRAL_REWARD} звезды!\n"
                                    f"👥 Ваш пригласитель также получил награду.\n\n"
                                    f"🚀 <b>Теперь вы можете начать зарабатывать!</b>",
                                    parse_mode='HTML'
                                )
                            except:
                                pass

            # 2. Проверка выполненных заданий (каналов)
            completed_tasks = db.get_user_completed_tasks(user_id)
            for task in completed_tasks:
                channel_db_id, channel_username, channel_link, channel_type, stars_awarded = task
                channel = db.get_channel_by_id(channel_db_id)  # нужно реализовать функцию
                if not channel:
                    continue
                chat_identifier = channel[1] if channel[4] == 'private' else channel[2]
                try:
                    chat_member = await self.bot.get_chat_member(chat_id=chat_identifier, user_id=user_id)
                    is_sub = chat_member.status in ['member', 'administrator', 'creator']
                except:
                    is_sub = False
                if not is_sub:
                    deducted = db.revoke_task_completion(user_id, channel_db_id)
                    if deducted > 0:
                        db.update_balance(user_id, -deducted, f"Списание за отписку от {channel_username}")
                        print(f"💰 С пользователя {user_id} списано {deducted}⭐ за отписку от {channel_username}")
                        try:
                            await self.bot.send_message(
                                user_id,
                                f"⚠️ <b>Внимание!</b>\n\n"
                                f"Вы отписались от канала {channel_username}, за который получали награду.\n"
                                f"С вашего баланса списано {deducted} ⭐.\n\n"
                                f"💡 Баланс может стать отрицательным.",
                                parse_mode='HTML'
                            )
                        except:
                            pass
        except Exception as e:
            print(f"❌ Ошибка при проверке подписки пользователя {user_id}: {e}")