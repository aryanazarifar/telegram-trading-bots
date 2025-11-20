import logging
import random
import string
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telegram import InputMediaPhoto
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from telegram.error import TimedOut, BadRequest
import io
import mysql.connector
from PIL import Image, ImageDraw, ImageFont
import pandas as pd
import time
import os
import re
from num2fawords import words
import jdatetime
import arabic_reshaper
from bidi.algorithm import get_display
from mysql.connector import IntegrityError
import speech_recognition as sr
from pydub import AudioSegment
import os  # Added for env vars

# Lock
message_lock = asyncio.Lock()
# Log setting
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)
# تنظیمات
PRICE_DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", "your_password_here"),  # Secured
    "database": os.getenv("DB_NAME_PRICE", "price_db")
}
ORDERS_DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", "your_password_here"),  # Secured
    "database": os.getenv("DB_NAME_ORDERS", "orders_db")
}
UPDATE_INTERVAL = int(os.getenv("UPDATE_INTERVAL", 300))
FONT_PATH = os.getenv("FONT_PATH", r"C:\Users\ERTEBAAT\AppData\Local\Microsoft\Windows\Fonts\Vazirmatn-RD-Regular.ttf")
LIMIT_FIXED_IMAGE_FILE_ID = "AgACAgQAAxkBAAId3Wjbp7eyb9SFck-j65S2RfSZsKO6AAIsyDEbiATgUp4xu3Zu7SLDAQADAgADeQADNgQ"
SPOT_FIXED_IMAGE_FILE_ID = "AgACAgQAAxkBAAIjMmjg5DEf1CwJ-eNWHakltE6WI8e8AAJdzTEbAZYIU60RINFnTS7bAQADAgADdwADNgQ"
CHANNEL_ID = os.getenv("CHANNEL_ID", "your_channel_id_here")
DISCUSSION_GROUP_ID = os.getenv("DISCUSSION_GROUP_ID", "your_group_id_here")
SAVED_MESSAGES_ID = os.getenv("SAVED_MESSAGES_ID", "your_saved_id_here")
TOKEN = os.getenv("BOT1_TOKEN")  # Secured
SECOND_BOT_USERNAME = "kadoos_Limit_managment_bot"
ASSETS = ["ربع سکه", "نیم سکه", "سکه امامی", "سکه بهار آزادی", "طلای 18 عیار", "دلار", "یورو", "تتر"]
REGULAR_ASSETS = ["ربع سکه", "نیم سکه", "سکه امامی", "سکه بهار آزادی", "طلای 18 عیار"]
VIP_ASSETS = ASSETS
COMMISSION_RATE = float(os.getenv("COMMISSION_RATE", 0.0025))
SPOT_GENERAL_VOICE_ID = "AwACAgQAAxkBAAIaNGjUewWsmY9mYhiXVfQIIgeb0ypaAAKwGAAC38SpUuvoEQft_tZ3NgQ"
SPOT_VIP_VOICE_ID = "AwACAgQAAxkBAAIaNWjUexbI_3NMn1hbbRjGdQjfvN88AAL0GAAC38SpUmnmnAYlgjhBNgQ"
LIMIT_GENERAL_VOICE_ID = "AwACAgQAAxkBAAIcDWjYUApaf5VnTPdXC1vCAtxCPMpZAAJxGwACwtnBUvy3OT2u3rRCNgQ"
LIMIT_VIP_VOICE_ID = "AwACAgQAAxkBAAIcD2jYUBW4_WdUORRHvf5djOvg8iXyAAJyGwACwtnBUtkH-pIrzIilNgQ"
SECOND_HAND_VOICE_ID = "AwACAgQAAxkBAAIclGjZph6-ZAFZOrf781FfGsxb4UHfAAKoGwACwtnJUqiu76ndluTINgQ"
# ذخیره اطلاعات کاربر و سفارشات
user_data = {}
order_data = {}
# تابع برای تبدیل اعداد متنی به رقمی
def words_to_number(text):
    number_map = {
        "صفر": 0, "یک": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5,
        "شش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10,
        "یازده": 11, "دوازده": 12, "سیزده": 13, "چهارده": 14, "پانزده": 15,
        "شانزده": 16, "هفده": 17, "هجده": 18, "نوزده": 19, "بیست": 20,
        "سی": 30, "چهل": 40, "پنجاه": 50, "شصت": 60, "هفتاد": 70,
        "هشتاد": 80, "نود": 90, "صد": 100
    }
    if text in number_map:
        return number_map[text]
    # برای اعداد مرکب (مثل "بیست و سه")
    if " و " in text:
        parts = text.split(" و ")
        result = 0
        for part in parts:
            result += number_map.get(part.strip(), 0)
        return result
    return None
def acquire_lock():
    while True:
        try:
            db = mysql.connector.connect(**ORDERS_DB_CONFIG)
            cursor = db.cursor()
            # چک وجود جدول و ایجاد اگر نبود
            cursor.execute("SHOW TABLES LIKE 'channel_lock'")
            if cursor.fetchone() is None:
                cursor.execute("""
                    CREATE TABLE channel_lock (
                        id INT PRIMARY KEY,
                        is_locked TINYINT DEFAULT 0
                    )
                """)
                cursor.execute("INSERT INTO channel_lock (id, is_locked) VALUES (1, 0)")
                db.commit()
                logger.info("Created channel_lock table")
            cursor.execute("SELECT is_locked FROM channel_lock WHERE id=1 FOR UPDATE")
            locked = cursor.fetchone()[0]
            if locked == 0:
                cursor.execute("UPDATE channel_lock SET is_locked=1 WHERE id=1")
                db.commit()
                db.close()
                return True
            db.rollback()
            db.close()
        except mysql.connector.Error as e:
            logger.error(f"Error acquiring lock: {e}")
        time.sleep(0.1) # صبر و retry
def release_lock():
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute("UPDATE channel_lock SET is_locked=0 WHERE id=1")
        db.commit()
        db.close()
    except mysql.connector.Error as e:
        logger.error(f"Error releasing lock: {e}")
def normalize_digits(text):
    persian_digits = '۰۱۲۳۴۵۶۷۸۹'
    english_digits = '0123456789'
    trans = str.maketrans(persian_digits, english_digits)
    return text.translate(trans)
def normalize_quantity(text):
    text = normalize_digits(text.strip().lower())
    number_map = {
        "صفر": 0, "یک": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5,
        "شش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10,
        "یازده": 11, "دوازده": 12, "سیزده": 13, "چهارده": 14, "پانزده": 15,
        "شانزده": 16, "هفده": 17, "هجده": 18, "نوزده": 19, "بیست": 20,
        "سی": 30, "چهل": 40, "پنجاه": 50, "شصت": 60, "هفتاد": 70,
        "هشتاد": 80, "نود": 90, "صد": 100, "دویست": 200, "سیصد": 300,
        "چهارصد": 400, "پانصد": 500, "ششصد": 600, "هفتصد": 700,
        "هشتصد": 800, "نهصد": 900, "هزار": 1000, "میلیون": 1000000, "میلیارد": 1000000000
    }
   
    # حذف کلمات غیرعددی
    noise_words = ["صدم", "هزارم", "تا", "عدد", "گرم", "مقدار", "تعداد"]
    for noise in noise_words:
        text = text.replace(noise, "").strip()
   
    # اضافه کردن فاصله اگر وجود نداشته باشد برای واحدهای عددی
    text = re.sub(r"(\d+)(هزار|میلیون|میلیارد)", r"\1 \2", text)
   
    # اگر عدد رقمی است
    if re.match(r"^\d+\.?\d*$", text):
        try:
            return float(text)
        except ValueError:
            logger.error(f"Invalid numeric quantity: '{text}'")
            return None
   
    # مدیریت اعداد متنی اعشاری (مثل "هجده ممیز بیست و سه")
    if "ممیز" in text:
        parts = text.split(" ممیز ")
        integer_part = parts[0].strip()
        decimal_part = parts[1].strip() if len(parts) > 1 else "صفر"
       
        integer_value = normalize_integer_part(integer_part, number_map)
        if integer_value is None:
            return None
       
        decimal_value = normalize_integer_part(decimal_part, number_map)
        if decimal_value is None:
            return None
        decimal_value /= 100
       
        return integer_value + decimal_value
   
    # برای اعداد متنی بدون ممیز
    return normalize_integer_part(text, number_map)
   
def normalize_integer_part(text, number_map):
    parts = text.replace(" و ", " ").split()
    result = 0
    current = 0
    multiplier = 1
    for part in parts:
        try:
            num = int(part) # برای اعداد عددی مثل "110"
            current = num * multiplier
        except ValueError:
            if part in number_map:
                if part in ["هزار", "میلیون", "میلیارد"]:
                    if current == 0:
                        current = 1
                    result += current * number_map[part]
                    current = 0
                    multiplier = 1
                else:
                    current += number_map[part] * multiplier
            else:
                logger.error(f"Invalid integer part: '{part}'")
                return None
    result += current
    return result if result > 0 else None
def normalize_price(text):
    try:
        text = normalize_digits(text.strip().lower())
        # حذف کلمات غیرعددی
        noise_words = ["تومان", "ریال", "هر", "واحد", "قیمت", "به", "گرم", "عدد"]
        for noise in noise_words:
            text = text.replace(noise, "").strip()
        import re
        text = re.sub(r"(\d+)(هزار|میلیون|میلیارد)", r"\1 \2", text)
# اگر عدد رقمیه (مثل "10293000")
        if re.match(r"^\d+$", text):
            return int(text)
        # تبدیل اعداد متنی به عدد
        number_map = {
            "صفر": 0, "یک": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5,
            "شش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10,
            "یازده": 11, "دوازده": 12, "سیزده": 13, "چهارده": 14, "پانزده": 15,
            "شانزده": 16, "هفده": 17, "هجده": 18, "نوزده": 19, "بیست": 20,
            "سی": 30, "چهل": 40, "پنجاه": 50, "شصت": 60, "هفتاد": 70,
            "هشتاد": 80, "نود": 90, "صد": 100, "دویست": 200, "سیصد": 300,
            "چهارصد": 400, "پانصد": 500, "ششصد": 600, "هفتصد": 700,
            "هشتصد": 800, "نهصد": 900, "هزار": 1000, "میلیون": 1000000, "میلیارد": 1000000000
        }
        # مدیریت اعداد متنی
        parts = text.replace(" و ", " ").split()
        total = 0
        current = 0
        multiplier = 1
        for part in parts:
            if part == "و": # نادیده گرفتن "و"
                continue
            if part in number_map:
                if part in ["هزار", "میلیون", "میلیارد"]:
                    if current == 0:
                        current = 1
                    total += current * number_map[part]
                    current = 0
                    multiplier = 1
                else:
                    current += number_map[part] * multiplier
            else:
                try:
                    num = int(part)
                    current += num * multiplier
                except ValueError:
                    logger.error(f"Invalid price part: '{part}'")
                    return None
        total += current
        return int(total) if total > 0 else None
    except Exception as e:
        logger.error(f"Error normalizing price '{text}': {e}")
        return None
                   
async def process_spot_voice_text(user_id, voice_text, update, context):
    voice_text = voice_text.strip().replace(" ", " ").lower()
    logger.info(f"Spot text received: '{voice_text}'")
    transaction_types = ["خرید", "فروش"]
    noise_words = ["صدم", "هزارم", "تا", "عدد", "گرم", "مقدار", "تعداد"]
    transaction_type = None
    for t_type in transaction_types:
        if t_type in voice_text:
            transaction_type = t_type
            voice_text = voice_text.replace(t_type, "").strip()
            break
    if not transaction_type:
        logger.error(f"No transaction type found in text: '{voice_text}'")
        await send_error_message(user_id, "خطا در نوع معامله\nنوع معامله (خرید/فروش) مشخص نشده است.", context)
        return False
    for noise in noise_words:
        voice_text = voice_text.replace(noise, "").strip()
    # استخراج مقدار با حلقه برای جلوگیری از بیش‌ازحد گرفتن
    words = voice_text.split()
    quantity_parts = []
    quantity_idx = 0
    while quantity_idx < len(words):
        temp_parts = quantity_parts + [words[quantity_idx]]
        temp_text = " ".join(temp_parts)
        if normalize_quantity(temp_text) is not None:
            quantity_parts = temp_parts
            quantity_idx += 1
        else:
            break
    quantity_text = " ".join(quantity_parts)
    quantity = normalize_quantity(quantity_text)
    if quantity is None:
        logger.error(f"Invalid quantity extracted: '{quantity_text}'")
        await send_error_message(user_id, f"خطا در مقدار\nمقدار نادرست: '{quantity_text}'.", context)
        return False
    # باقی متن برای دارایی
    voice_text = " ".join(words[quantity_idx:]).strip()
    asset_map = {
        "طلای هجده عیار": "طلای 18 عیار",
        "نیمه سکه": "نیم سکه",
        "سکه بهار": "سکه بهار آزادی",
        "سکه تمام": "سکه امامی",
        "تتر": "تتر",
        "دلار آمریکا": "دلار",
        "یورو اروپا": "یورو"
    }
    asset_list = VIP_ASSETS if get_user_from_db(user_id).get("is_vip") == "yes" else REGULAR_ASSETS
    asset = None
    voice_words = voice_text.split()
    for possible_asset in asset_list:
        if possible_asset in voice_text or asset_map.get(voice_text.strip(), voice_text.strip()) == possible_asset:
            asset = possible_asset
            break
        for word in voice_words:
            if word in asset_map and asset_map[word] == possible_asset:
                asset = possible_asset
                break
            if possible_asset in word or word in possible_asset:
                asset = possible_asset
                break
    if not asset:
        logger.error(f"No valid asset found in text: '{voice_text}'")
        await send_error_message(user_id, "خطا در انتخاب دارایی\nلطفا از بین دارایی های قابل معامله انتخاب کنید.", context)
        return False
    if re.search(r"به قیمت|قیمت", voice_text):
        await send_error_message(user_id, "خطا در تعیین قیمت\nبرای سفارش فوری، قیمت تعیین نکنید.", context)
        return False
    user_data[user_id]["transaction_type"] = transaction_type
    user_data[user_id]["quantity"] = quantity
    user_data[user_id]["asset"] = asset
    user_data[user_id]["unit"] = "گرم" if asset == "طلای 18 عیار" else "عدد"
    df = get_prices_from_db("spot_prices")
    asset_for_price = "دلار تتر" if asset == "تتر" else asset
    if df is None or asset_for_price not in df["asset"].values:
        logger.error(f"Price not found for asset: '{asset_for_price}'")
        await context.bot.send_message(
            chat_id=user_id,
            text="🚫 قیمت برای این دارایی یافت نشد. لطفاً با پشتیبانی تماس بگیرید.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 تلاش دوباره", callback_data="retry_voice")],
                [InlineKeyboardButton("لغو سفارش ❌", callback_data="cancel_order")]
            ])
        )
        user_data[user_id]["step"] = "wait_for_voice"
        return False
    price = df[df["asset"] == asset_for_price][
        "buy_price" if transaction_type == "خرید" else "sell_price"
    ].iloc[0]
    user_data[user_id]["price"] = price
    amount = quantity * price
    payment_label = "پرداختی" if transaction_type == "خرید" else "دریافتی"
    full_name = f"{user_data[user_id].get('name', 'نام')} {user_data[user_id].get('last_name', 'نام خانوادگی')}"
    confirmation_text = (
        f"👤 خانم/آقای {full_name}\n"
        f"💰 دارایی: {asset}\n"
        f"🔢 {user_data[user_id]['unit']}: {str(quantity)} ({words_float(quantity)})\n"
        f"💵 مقدار {payment_label}: {format_number(amount)} تومان\n"
        f"❓ آیا از ثبت سفارش مطمئن هستید؟"
    )
    await context.bot.send_message(
        chat_id=user_id,
        text=confirmation_text,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("بله، تأیید می‌کنم 👍", callback_data="confirm_order_spot_final")],
            [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
             InlineKeyboardButton("لغو سفارش ❌", callback_data="cancel_order")]
        ])
    )
    user_data[user_id]["step"] = "confirm_order_spot"
    return True
async def process_limit_voice_text(user_id, voice_text, update, context):
    voice_text = normalize_digits(voice_text.strip().lower().replace(" ", " "))
    logger.info(f"Normalized limit text: '{voice_text}'")
    transaction_types = ["خرید", "فروش"]
    asset_map = {
        "طلای 18 عیار": "طلای 18 عیار", "طلای هجده عیار": "طلای 18 عیار",
        "ربع سکه": "ربع سکه",
        "نیم سکه": "نیم سکه", "نیمه سکه": "نیم سکه",
        "سکه امامی": "سکه امامی", "سکه تمام": "سکه امامی",
        "سکه بهار آزادی": "سکه بهار آزادی", "سکه بهار": "سکه بهار آزادی",
        "دلار": "دلار", "دلار آمریکا": "دلار",
        "یورو": "یورو", "یورو اروپا": "یورو",
        "تتر": "تتر"
    }
    user_info = get_user_from_db(user_id)
    is_vip = user_info.get("is_vip") == "yes"
    asset_list = VIP_ASSETS if is_vip else REGULAR_ASSETS
    transaction_type = None
    for t_type in transaction_types:
        if voice_text.startswith(t_type):
            transaction_type = t_type
            voice_text = voice_text.replace(t_type, "", 1).strip()
            break
    if not transaction_type:
        await send_error_message(user_id, "خطا در نوع معامله\nنوع معامله (خرید/فروش) مشخص نیست یا اول نیامده.", context)
        return False
    noise_words = ["عدد", "گرم", "صدم", "ممیز صدم", "تا", "مقدار", "تعداد", "به قیمت"]
    for noise in noise_words:
        voice_text = voice_text.replace(noise, "").strip()
    # استخراج مقدار با حلقه
    words = voice_text.split()
    quantity_parts = []
    quantity_idx = 0
    while quantity_idx < len(words):
        temp_parts = quantity_parts + [words[quantity_idx]]
        temp_text = " ".join(temp_parts)
        if normalize_quantity(temp_text) is not None:
            quantity_parts = temp_parts
            quantity_idx += 1
        else:
            break
    quantity_text = " ".join(quantity_parts)
    quantity = normalize_quantity(quantity_text)
    if quantity is None:
        await send_error_message(user_id, f"خطا در مقدار\nمقدار نادرست یا نامشخص: '{quantity_text}'", context)
        return False
    # باقی متن
    voice_text = " ".join(words[quantity_idx:]).strip()
    for noise in noise_words:
        voice_text = voice_text.replace(noise, "").strip()
    asset = None
    for possible_asset in asset_list:
        if possible_asset in voice_text:
            asset = possible_asset
            voice_text = voice_text.replace(possible_asset, "", 1).strip()
            break
    if not asset:
        await send_error_message(user_id, f"خطا در انتخاب دارایی\nدارایی نادرست یا نامشخص در متن: '{voice_text}'.", context)
        return False
    for noise in noise_words:
        voice_text = voice_text.replace(noise, "").strip()
    # استخراج قیمت با حلقه مشابه
    price_words = voice_text.split()
    price_parts = []
    price_idx = 0
    while price_idx < len(price_words):
        temp_parts = price_parts + [price_words[price_idx]]
        temp_text = " ".join(temp_parts)
        if normalize_price(temp_text) is not None:
            price_parts = temp_parts
            price_idx += 1
        else:
            break
    price_text = " ".join(price_parts)
    price = normalize_price(price_text)
    if price is None:
        await send_error_message(user_id, f"خطا در تعیین قیمت هر واحد\nقیمت نادرست یا نامشخص: '{price_text}'", context)
        return False
    if re.search(r"[/\\,]", price_text):
        invalid_char = re.search(r"[/\\,]", price_text).group(0)
        await send_error_message(user_id, f"خطا در تعیین قیمت هر واحد\nلطفا از کاراکتر '{invalid_char}' در تعیین قیمت استفاده نکنید\nلطفا مطابق الگو راهنما قیمت هر واحد را تعیین کنید", context)
        return False
    user_data[user_id]["transaction_type"] = transaction_type
    user_data[user_id]["quantity"] = quantity
    user_data[user_id]["asset"] = asset
    user_data[user_id]["unit"] = "گرم" if asset == "طلای 18 عیار" else "عدد"
    user_data[user_id]["price"] = price
    user_data[user_id]["expiry_time"] = int(time.time()) + 604800
    gross_amount = quantity * price
    commission = gross_amount * COMMISSION_RATE
    payment_label = "پرداختی" if transaction_type == "خرید" else "دریافتی"
    net_amount = gross_amount + commission if transaction_type == "خرید" else gross_amount - commission
    full_name = f"{user_data[user_id]['name']} {user_data[user_id]['last_name']}"
    confirmation_text = (
        f"👤 خانم/آقای {full_name}\n"
        f"💰 دارایی: {asset}\n"
        f"🔢 {user_data[user_id]['unit']}: {str(quantity)} ({words_float(quantity)})\n"
        f"💸 مقدار ناخالص {payment_label}: {format_number(gross_amount)} تومان\n"
        f"🧾 هزینه کارمزد: {format_number(commission)} تومان\n"
        f"💰 مقدار خالص {payment_label} (پس از اعمال کارمزد): {format_number(net_amount)} تومان\n"
        f"❓ آیا از ثبت سفارش مطمئن هستید؟"
    )
    await context.bot.send_message(
        chat_id=user_id,
        text=confirmation_text,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("بله، تایید میکنم 👍", callback_data="confirm_order_final")],
            [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
             InlineKeyboardButton("لغو سفارش ❌", callback_data="cancel_order")]
        ])
    )
    user_data[user_id]["step"] = "confirm_order"
    return True
async def process_second_hand_voice_text(user_id, voice_text, update, context):
    voice_text = normalize_digits(voice_text.strip().lower().replace(" ", " "))
    logger.info(f"Second-hand text: '{voice_text}'")
    transaction_types = ["خرید", "فروش"]
    transaction_type = None
    for t_type in transaction_types:
        if voice_text.startswith(t_type):
            transaction_type = t_type
            voice_text = voice_text.replace(t_type, "", 1).strip()
            break
    if not transaction_type:
        await send_voice_error(user_id, "خطا در نوع معامله\nنوع معامله (خرید/فروش) مشخص نیست یا اول نیامده.", context)
        return False
    noise_words = ["عدد", "گرم", "صدم", "ممیز صدم", "تا", "مقدار", "تعداد"]
    for noise in noise_words:
        voice_text = voice_text.replace(noise, "").strip()
    # استخراج مقدار با حلقه
    words = voice_text.split()
    quantity_parts = []
    quantity_idx = 0
    while quantity_idx < len(words):
        temp_parts = quantity_parts + [words[quantity_idx]]
        temp_text = " ".join(temp_parts)
        if normalize_quantity(temp_text) is not None:
            quantity_parts = temp_parts
            quantity_idx += 1
        else:
            break
    quantity_text = " ".join(quantity_parts)
    quantity = normalize_quantity(quantity_text)
    if quantity is None:
        await send_voice_error(user_id, f"خطا در مقدار\nمقدار نادرست یا نامشخص: '{quantity_text}'.", context)
        return False
    # باقی متن
    voice_text = " ".join(words[quantity_idx:]).strip()
    for noise in noise_words:
        voice_text = voice_text.replace(noise, "").strip()
        # استخراج قیمت از انتها با حلقه
    price_words = voice_text.split()
    price_parts = []
    price_idx = len(price_words) - 1
    while price_idx >= 0:
        temp_parts = [price_words[price_idx]] + price_parts
        temp_text = " ".join(temp_parts)
        if normalize_price(temp_text) is not None:
            price_parts = temp_parts
            price_idx -= 1
        else:
            break
    price_text = " ".join(price_parts)
    price = normalize_price(price_text)
    if price is None and price_text: # اگر قیمت وجود داشته اما نامعتبر
        await send_voice_error(user_id, f"خطا در تعیین قیمت هر واحد\nقیمت نادرست یا نامشخص: '{price_text}'.", context)
        return False
    if not price_text:
        await send_voice_error(user_id, "خطا در تعیین قیمت هر واحد\nقیمت مشخص نشده است.", context)
        return False
    if re.search(r"[/\\,]", price_text):
        invalid_char = re.search(r"[/\\,]", price_text).group(0)
        await send_voice_error(user_id, f"خطا در تعیین قیمت هر واحد\nلطفا از کاراکتر '{invalid_char}' در تعیین قیمت استفاده نکنید\nلطفا مطابق الگو راهنما قیمت هر واحد را تعیین کنید", context)
        return False
    # دارایی: بخشی قبل از قیمت، با حذف "به قیمت" و تمیز کردن
    asset_text = " ".join(price_words[:price_idx + 1]).strip() # +1 چون idx -=1
    asset_text = asset_text.replace("به قیمت", "").strip() # حذف "به قیمت"
    if not asset_text:
        await send_voice_error(user_id, "خطا در دارایی\nدارایی نادرست یا نامشخص.", context)
        return False
    user_data[user_id]["transaction_type"] = transaction_type
    user_data[user_id]["quantity"] = quantity
    user_data[user_id]["asset"] = asset_text
    user_data[user_id]["unit"] = "گرم"
    user_data[user_id]["price"] = price
    user_data[user_id]["expiry_time"] = int(time.time()) + 604800
    if transaction_type == "فروش":
        user_data[user_id]["step"] = "has_invoice"
        await context.bot.send_message(
            chat_id=user_id,
            text="آیا فاکتور خرید دارید؟",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("بله 👍", callback_data="has_invoice_yes"),
                 InlineKeyboardButton("خیر 👎", callback_data="has_invoice_no")],
                [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                 InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    else:
        user_data[user_id]["step"] = "has_description"
        await context.bot.send_message(
            chat_id=user_id,
            text="آیا توضیحات اضافی مایل هستید در اختیار اعضای گروه قرار دهید؟",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("بله 👍", callback_data="has_description_yes"),
                 InlineKeyboardButton("خیر 👎", callback_data="has_description_no")],
                [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                 InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    return True
async def send_voice_error(user_id, error_msg, context):
    await context.bot.send_message(
        chat_id=user_id,
        text=f"🚫 {error_msg}",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔄 تلاش دوباره", callback_data="retry_voice")],
            [InlineKeyboardButton("لغو سفارش ❌", callback_data="cancel_order")]
        ])
    )
    user_data[user_id]["step"] = "wait_for_voice_second_hand"
async def send_error_message(user_id, error_msg, context):
    await context.bot.send_message(
        chat_id=user_id,
        text=error_msg,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔄 تلاش دوباره", callback_data="retry_voice")],
            [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
        ])
    )
    if user_data[user_id]["order_type"] == "limit":
        user_data[user_id]["step"] = "wait_for_voice_limit"
    elif user_data[user_id]["order_type"] == "second_hand":
        user_data[user_id]["step"] = "wait_for_voice_second_hand"
    else:
        user_data[user_id]["step"] = "wait_for_voice"
def words_float(num):
    integer_part = int(num)
    decimal_part = int(round((num - integer_part) * 100))
    integer_words = words(integer_part)
    if decimal_part:
        decimal_words = words(decimal_part)
        return f"{integer_words} ممیز {decimal_words}"
    return integer_words
def compress_image(image_path):
    try:
        img = Image.open(image_path)
        if img.mode != 'RGB':
            img = img.convert('RGB')
        output = io.BytesIO()
        img.save(output, format='JPEG', quality=70) # کاهش کیفیت برای کم کردن حجم
        output.seek(0)
        return output
    except Exception as e:
        logger.error(f"Error compressing image {image_path}: {e}")
        raise
def save_user_to_db(first_name, last_name, phone, telegram_id=None, is_vip='no'):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute(
            "INSERT INTO users (first_name, last_name, phone, telegram_id, is_vip) VALUES (%s, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE first_name=%s, last_name=%s, phone=%s, is_vip=%s",
            (first_name, last_name, phone, telegram_id, is_vip, first_name, last_name, phone, is_vip)
        )
        db.commit()
        db.close()
        logger.info(f"User saved/updated to database with telegram_id: {telegram_id}")
        return True
    except mysql.connector.Error as e:
        logger.error(f"Error saving user to database: {e}")
        raise
   
def update_user_identity(telegram_id, first_name, last_name, phone):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute("UPDATE orders SET first_name=%s, last_name=%s, phone=%s WHERE telegram_id=%s", (first_name, last_name, phone, telegram_id))
        cursor.execute("UPDATE pending_orders SET first_name=%s, last_name=%s, phone=%s WHERE telegram_id=%s", (first_name, last_name, phone, telegram_id))
        db.commit()
        db.close()
        logger.info(f"Updated user identity in orders and pending_orders for telegram_id: {telegram_id}")
        return True
    except mysql.connector.Error as e:
        logger.error(f"Error updating user identity: {e}")
        raise
def get_user_from_db(telegram_id):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute("SELECT first_name, last_name, phone, is_vip FROM users WHERE telegram_id = %s", (telegram_id,))
        result = cursor.fetchone()
        db.close()
        if result:
            return {"first_name": result[0], "last_name": result[1], "phone": result[2], "is_vip": result[3]}
        return None
    except mysql.connector.Error as e:
        logger.error(f"Error fetching user from database: {e}")
        raise
def delete_user_data(telegram_id):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute("DELETE FROM users WHERE telegram_id = %s", (telegram_id,))
        db.commit()
        db.close()
        logger.info(f"Deleted user from users table for telegram_id: {telegram_id}")
        return True
    except mysql.connector.Error as e:
        logger.error(f"Error deleting user data: {e}")
        raise
def update_user_is_vip(telegram_id, is_vip='yes'):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute("UPDATE users SET is_vip = %s WHERE telegram_id = %s", (is_vip, telegram_id))
        db.commit()
        db.close()
        logger.info(f"Updated is_vip for telegram_id: {telegram_id}")
        return True
    except mysql.connector.Error as e:
        logger.error(f"Error updating is_vip: {e}")
        raise
def get_pending_order(order_id):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute(
            """
            SELECT id, telegram_id, first_name, last_name, phone, transaction_type, asset, quantity, unit, price, expiry_time,
                   order_type, asset_type, description, photo_ids, has_invoice, channel_message_id, saved_message_id, group_message_id
            FROM pending_orders WHERE id = %s
            """,
            (order_id,)
        )
        order = cursor.fetchone()
        db.close()
        if not order:
            logger.warning(f"No pending order found for order_id {order_id}")
            return None
        columns = [
            'id', 'telegram_id', 'first_name', 'last_name', 'phone', 'transaction_type', 'asset', 'quantity', 'unit',
            'price', 'expiry_time', 'order_type', 'asset_type', 'description', 'photo_ids', 'has_invoice',
            'channel_message_id', 'saved_message_id', 'group_message_id'
        ]
        pending_order = dict(zip(columns, order))
        logger.info(f"Retrieved pending order {order_id} for user {pending_order['telegram_id']}")
        return pending_order
    except mysql.connector.Error as e:
        logger.error(f"Error retrieving pending order {order_id}: {e}")
        return None
   
def save_pending_order(user_id, order_type='limit'):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        photo_ids_str = ','.join(user_data[user_id].get("photo_ids", [])) if user_data[user_id].get("photo_ids") else None
        # برای جلوگیری از خطای truncation، اگر order_type == 'second_hand'، آن را به 'limit' تغییر دهید (چون second_hand مشابه limit است و asset_type تمایز می‌دهد)
        if order_type == 'second_hand':
            order_type = 'limit'
        cursor.execute(
            """
            INSERT INTO pending_orders (first_name, last_name, phone, transaction_type, asset, quantity, unit, price, expiry_time, order_type, telegram_id, asset_type, description, photo_ids, has_invoice)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                user_data[user_id]["name"],
                user_data[user_id]["last_name"],
                user_data[user_id]["phone"],
                user_data[user_id].get("transaction_type"),
                user_data[user_id].get("asset"),
                user_data[user_id].get("quantity"),
                user_data[user_id].get("unit"),
                user_data[user_id].get("price", 0),
                time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(user_data[user_id].get("expiry_time", int(time.time())))),
                order_type,
                user_id,
                user_data[user_id].get("asset_type", 'standard'),
                user_data[user_id].get("description"),
                photo_ids_str,
                user_data[user_id].get("has_invoice")
                )
        )
        order_id = cursor.lastrowid
        db.commit()
        db.close()
        logger.info(f"Pending order saved to database for user {user_id}, id: {order_id}")
        return order_id
    except mysql.connector.Error as e:
        logger.error(f"Error saving pending order to database: {e}")
        raise
def update_pending_order_message_ids(order_id, channel_message_id=None, saved_message_id=None, group_message_id=None, user_message_id=None, user_button_message_id=None, saved_button_message_id=None, photo_ids=None):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        query = """
            UPDATE pending_orders
            SET
                channel_message_id = COALESCE(%s, channel_message_id),
                saved_message_id = COALESCE(%s, saved_message_id),
                group_message_id = COALESCE(%s, group_message_id),
                user_message_id = COALESCE(%s, user_message_id),
                user_button_message_id = COALESCE(%s, user_button_message_id),
                saved_button_message_id = COALESCE(%s, saved_button_message_id),
                photo_ids = COALESCE(%s, photo_ids)
            WHERE id = %s
        """
        cursor.execute(query, (
            channel_message_id,
            saved_message_id,
            group_message_id,
            user_message_id,
            user_button_message_id,
            saved_button_message_id,
            photo_ids,
            order_id
        ))
        db.commit()
        db.close()
        logger.info(f"Updated message IDs for order {order_id}")
        return True
    except mysql.connector.Error as e:
        logger.error(f"Error updating message IDs for order {order_id}: {e}")
        return False
               
async def delete_pending_order_and_proposals(order_id):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute(
            "SELECT channel_message_id, saved_message_id, group_message_id, asset_type, telegram_id, user_message_id, user_button_message_id, saved_button_message_id, order_type, photo_ids FROM pending_orders WHERE id = %s",
            (order_id,)
        )
        order = cursor.fetchone()
        if not order:
            logger.error(f"No order found for order_id {order_id}")
            db.close()
            return None
       
        channel_message_id, saved_message_id, group_message_id, asset_type, telegram_id, user_message_id, user_button_message_id, saved_button_message_id, order_type, photo_ids = order
       
        # لاگ‌گیری برای بررسی مقادیر
        logger.info(f"Order {order_id} details: channel_message_id={channel_message_id}, user_message_id={user_message_id}, user_button_message_id={user_button_message_id}, telegram_id={telegram_id}, photo_ids={photo_ids}")
        # جمع‌آوری تمام comment_message_id از proposals برای حذف ریپلای‌ها (در گروه)
        cursor.execute("SELECT comment_message_id FROM proposals WHERE pending_order_id = %s", (order_id,))
        proposals = cursor.fetchall()
        comment_message_ids = [row[0] for row in proposals if row[0] is not None]
       
        # حذف از دیتابیس
        cursor.execute("DELETE FROM proposals WHERE pending_order_id = %s", (order_id,))
        cursor.execute("DELETE FROM pending_orders WHERE id = %s", (order_id,))
        db.commit()
        db.close()
       
        # تبدیل photo_ids به لیست (اگر وجود داشته باشد)
        user_message_ids = []
        if photo_ids and asset_type == "second_hand":
            user_message_ids = [int(pid) for pid in photo_ids.split(",") if pid] if photo_ids else []
       
        # تابع داخلی برای حذف پیام‌ها
        async def delete_messages(context):
            try:
                # حذف از کانال
                if channel_message_id:
                    try:
                        await context.bot.delete_message(chat_id=CHANNEL_ID, message_id=channel_message_id)
                        logger.info(f"Deleted channel message {channel_message_id} for order {order_id}")
                        if asset_type == "standard":
                            try:
                                await context.bot.delete_message(chat_id=CHANNEL_ID, message_id=channel_message_id + 1) # حذف پیام دکمه‌دار
                                logger.info(f"Deleted channel button message {channel_message_id + 1} for order {order_id}")
                            except Exception as e:
                                logger.error(f"Failed to delete channel button message {channel_message_id + 1}: {e}")
                        elif asset_type == "second_hand":
                            for msg_id in range(channel_message_id, channel_message_id + 3):
                                try:
                                    await context.bot.delete_message(chat_id=CHANNEL_ID, message_id=msg_id)
                                    logger.info(f"Deleted channel message {msg_id} for order {order_id}")
                                except Exception as e:
                                    logger.error(f"Failed to delete channel message {msg_id}: {e}")
                    except Exception as e:
                        logger.error(f"Failed to delete channel message {channel_message_id}: {e}")
               
                # حذف از Saved Messages
                if saved_message_id:
                    try:
                        await context.bot.delete_message(chat_id=SAVED_MESSAGES_ID, message_id=saved_message_id)
                        logger.info(f"Deleted saved message {saved_message_id} for order {order_id}")
                        if saved_button_message_id:
                            await context.bot.delete_message(chat_id=SAVED_MESSAGES_ID, message_id=saved_button_message_id)
                            logger.info(f"Deleted saved button message {saved_button_message_id} for order {order_id}")
                        if asset_type == "standard" and order_type != 'spot':
                            try:
                                await context.bot.delete_message(chat_id=SAVED_MESSAGES_ID, message_id=saved_message_id + 1)
                                logger.info(f"Deleted saved +1 message {saved_message_id + 1} for order {order_id}")
                            except Exception as e:
                                logger.error(f"Failed to delete saved +1 message: {e}")
                        elif asset_type == "second_hand":
                            for msg_id in range(saved_message_id, saved_message_id + 3):
                                try:
                                    await context.bot.delete_message(chat_id=SAVED_MESSAGES_ID, message_id=msg_id)
                                    logger.info(f"Deleted saved message {msg_id} for order {order_id}")
                                except Exception as e:
                                    logger.error(f"Failed to delete saved message {msg_id}: {e}")
                    except Exception as e:
                        logger.error(f"Failed to delete saved messages for order {order_id}: {e}")
               
                # حذف از گروه (شامل ریپلای‌ها)
                if group_message_id:
                    try:
                        if asset_type == "second_hand":
                            for msg_id in range(group_message_id - 2, group_message_id + 1):
                                try:
                                    await context.bot.delete_message(chat_id=DISCUSSION_GROUP_ID, message_id=msg_id)
                                    logger.info(f"Deleted group message {msg_id} for order {order_id}")
                                except Exception as e:
                                    logger.error(f"Failed to delete group message {msg_id}: {e}")
                        else:
                            await context.bot.delete_message(chat_id=DISCUSSION_GROUP_ID, message_id=group_message_id)
                            logger.info(f"Deleted group message {group_message_id} for order {order_id}")
                            await context.bot.delete_message(chat_id=DISCUSSION_GROUP_ID, message_id=group_message_id + 1)
                            logger.info(f"Deleted group button message {group_message_id + 1} for order {order_id}")
                       
                        # حذف تمام ریپلای‌ها (comment_message_id) از گروه
                        for comment_id in comment_message_ids:
                            try:
                                await context.bot.delete_message(chat_id=DISCUSSION_GROUP_ID, message_id=comment_id)
                                logger.info(f"Deleted comment message {comment_id} for order {order_id}")
                            except Exception as e:
                                logger.error(f"Failed to delete comment message {comment_id}: {e}")
                    except Exception as e:
                        logger.error(f"Failed to delete group messages for order {order_id}: {e}")
               
                # حذف از چت خصوصی کاربر
                if telegram_id and user_message_id:
                    try:
                        await context.bot.delete_message(chat_id=telegram_id, message_id=user_message_id)
                        logger.info(f"Deleted user message {user_message_id} in chat {telegram_id} for order {order_id}")
                    except Exception as e:
                        logger.error(f"Failed to delete user message {user_message_id} in chat {telegram_id}: {e}")
                if telegram_id and user_button_message_id:
                    try:
                        await context.bot.delete_message(chat_id=telegram_id, message_id=user_button_message_id)
                        logger.info(f"Deleted user button message {user_button_message_id} in chat {telegram_id} for order {order_id}")
                    except Exception as e:
                        logger.error(f"Failed to delete user button message {user_button_message_id} in chat {telegram_id}: {e}")
               
                # حذف تمام پیام‌های اضافی (عکس‌ها) در چت خصوصی برای طلای دسته دوم
                if asset_type == "second_hand" and user_message_ids:
                    for msg_id in user_message_ids:
                        try:
                            await context.bot.delete_message(chat_id=telegram_id, message_id=msg_id)
                            logger.info(f"Deleted additional user message {msg_id} in chat {telegram_id} for order {order_id}")
                        except Exception as e:
                            logger.error(f"Failed to delete additional user message {msg_id} in chat {telegram_id}: {e}")
               
                # لاگ‌گیری نهایی
                logger.info(f"All messages for order {order_id} processed for deletion")
           
            except Exception as e:
                logger.error(f"Error deleting messages for order_id {order_id}: {e}")
                logger.info(f"Deleted pending order {order_id} and related proposals from database")
        return delete_messages
   
    except mysql.connector.Error as e:
        logger.error(f"Error accessing database for order_id {order_id}: {e}")
        return None
                               
def delete_pending_order(order_id):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute("DELETE FROM pending_orders WHERE id = %s", (order_id,))
        db.commit()
        db.close()
        return True
    except mysql.connector.Error as e:
        logger.error(f"Error deleting pending order: {e}")
        return False
   
def save_order_to_db_from_pending(pending_order, agreed_price):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        photo_ids_str = ','.join(pending_order["photo_ids"]) if pending_order["photo_ids"] else None
        cursor.execute(
            """
            INSERT INTO orders (first_name, last_name, phone, transaction_type, asset, quantity, unit, price, expiry_time, order_type, telegram_id, asset_type, description, photo_ids, has_invoice)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                pending_order["first_name"],
                pending_order["last_name"],
                pending_order["phone"],
                pending_order["transaction_type"],
                pending_order["asset"],
                pending_order["quantity"],
                pending_order["unit"],
                agreed_price,
                pending_order["expiry_time"],
                pending_order["order_type"],
                pending_order["telegram_id"],
                pending_order.get("asset_type", 'standard'),
                pending_order.get("description"),
                photo_ids_str,
                pending_order.get("has_invoice")
            )
        )
        db.commit()
        db.close()
        logger.info(f"Order saved to database from pending_order {pending_order['id']}")
        return True
    except mysql.connector.Error as e:
        logger.error(f"Error saving order from pending: {e}")
        return False
       
def save_spot_order_to_db(telegram_id, pending_order):
    try:
        # بررسی وجود کاربر در دیتابیس
        user_info = get_user_from_db(telegram_id)
        if not user_info:
            logger.error(f"No user found for telegram_id {telegram_id} in users table")
            return False
        # گرفتن اطلاعات از pending_order
        first_name = pending_order.get("first_name", user_info.get("first_name", ""))
        last_name = pending_order.get("last_name", user_info.get("last_name", ""))
        phone = pending_order.get("phone", user_info.get("phone", ""))
        transaction_type = pending_order.get("transaction_type", "")
        asset = pending_order.get("asset", "")
        quantity = pending_order.get("quantity", 0)
        unit = pending_order.get("unit", "")
        price = pending_order.get("price", 0)
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute(
            """
            INSERT INTO orders (first_name, last_name, phone, transaction_type, asset, quantity, unit, price, expiry_time, order_type, telegram_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                first_name,
                last_name,
                phone,
                transaction_type,
                asset,
                quantity,
                unit,
                price,
                time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(int(time.time()))),
                'spot',
                telegram_id
            )
        )
        db.commit()
        db.close()
        logger.info(f"Spot order saved to database for telegram_id {telegram_id}")
        return True
    except mysql.connector.Error as e:
        logger.error(f"Database error saving spot order for telegram_id {telegram_id}: {e}", exc_info=True)
        return False
    except Exception as e:
        logger.error(f"Unexpected error saving spot order for telegram_id {telegram_id}: {e}", exc_info=True)
        return False
       
def get_prices_from_db(table_name="limit_prices"):
    try:
        db = mysql.connector.connect(**PRICE_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute(f"SELECT asset, buy_price, sell_price, updated_at FROM {table_name}")
        data = cursor.fetchall()
        db.close()
        if not data:
            logger.warning(f"No data found in '{table_name}' table!")
            return None
        df = pd.DataFrame(data, columns=["asset", "buy_price", "sell_price", "updated_at"])
        logger.info(f"Data retrieved from {table_name}:\n%s", df)
        return df
    except mysql.connector.Error as e:
        logger.error(f"Error in fetching data from {table_name}: {e}")
        return None
   
def create_price_table(df, title="📊 جدول قیمت تابلویی (تعدیل شده با کارمزد 0.25%)"):
    if df is None or df.empty:
        logger.warning("DataFrame خالی است یا وجود ندارد")
        return False
    try:
        if not os.path.exists(FONT_PATH):
            logger.error(f"فونت در مسیر {FONT_PATH} یافت نشد")
            return False
        image_width = 900
        image_height = 80 + 40 * len(df) + 100
        image = Image.new("RGB", (image_width, image_height), "#F5F5F5")
        draw = ImageDraw.Draw(image)
        header_font = ImageFont.truetype(FONT_PATH, 24)
        body_font = ImageFont.truetype(FONT_PATH, 24)
        draw.rectangle((10, 10, image_width-10, image_height-10), outline="#1E3A8A", width=2)
        header_text = arabic_reshaper.reshape(title)
        header_text = get_display(header_text)
        text_bbox = draw.textbbox((0, 0), header_text, font=header_font)
        text_width = text_bbox[2] - text_bbox[0]
        text_x = (image_width - text_width) // 2
        draw.text((text_x, 20), header_text, font=header_font, fill="#1E3A8A")
        draw.line((20, 60, image_width-20, 60), fill="#1E3A8A", width=2)
        draw.text((20, 70), get_display(arabic_reshaper.reshape("دارایی")), font=body_font, fill="black")
        draw.text((300, 70), get_display(arabic_reshaper.reshape("قیمت خرید")), font=body_font, fill="black")
        draw.text((600, 70), get_display(arabic_reshaper.reshape("قیمت فروش")), font=body_font, fill="black")
        draw.line((20, 100, image_width-20, 100), fill="#1E3A8A", width=2)
        y = 110
        for _, row in df.iterrows():
            asset_text = get_display(arabic_reshaper.reshape(str(row["asset"])))
            buy_price_text = f"{row['buy_price']:,.0f}"
            sell_price_text = f"{row['sell_price']:,.0f}"
            draw.text((20, y), asset_text, font=body_font, fill="black")
            draw.text((300, y), buy_price_text, font=body_font, fill="black")
            draw.text((600, y), sell_price_text, font=body_font, fill="black")
            y += 40
        last_update = df["updated_at"].iloc[0]
        next_update = int(time.mktime(last_update.timetuple()) + UPDATE_INTERVAL)
        seconds_left = next_update - int(time.time())
        minutes, seconds = divmod(seconds_left, 60)
        timer_text = f"⏳ آپدیت بعدی قیمت: {minutes} دقیقه {seconds} ثانیه"
        timer_text = get_display(arabic_reshaper.reshape(timer_text))
        draw.text((20, y), timer_text, font=body_font, fill="#B91C1C")
        output_path = f"{'spot' if 'سفارشات فوری' in title else 'limit'}_prices_table.png"
        image.save(output_path)
        logger.info(f"تصویر در مسیر {output_path} ذخیره شد")
        return True
    except Exception as e:
        logger.error(f"خطا در ساخت تصویر: {e}", exc_info=True)
        return False
def parse_duration(text):
    text = text.strip().lower()
    text = re.sub(r"\s+", " ", text)
    patterns = [
        (r"(\d+)\s*(دقیقه|دقيقه)", 60),
        (r"(\d+)\s*(ساعت)", 3600),
        (r"(\d+)\s*(روز)", 86400),
        (r"(\d+)\s*(هفته)", 604800),
        (r"(یک|يک)\s*(دقیقه|دقيقه)", 60),
        (r"(یک|يک)\s*(ساعت)", 3600),
        (r"(یک|يک)\s*(روز)", 86400),
        (r"(یک|يک)\s*(هفته)", 604800)
    ]
    for pattern, seconds in patterns:
        match = re.match(pattern, text)
        if match:
            value = 1 if match.group(1) in ["یک", "يک"] else int(match.group(1))
            return value * seconds, None
    return None, "🚫 لطفاً زمان را به‌صورت معتبر وارد کنید (مثل '2 ساعت' یا '1 روز')."
def format_number(number):
    try:
        return f"{int(number):,}"
    except ValueError:
        return number
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_type = update.effective_chat.type
    if chat_type != "private":
        logger.info(f"Command /start ordered by {user_id} in non-private chat {update.effective_chat.id}")
        return
    logger.info(f"Command /start ordered by {user_id} in private chat")
    welcome_message = (
            "خوش آمدید!!!☺️🌹\n"
            "برای استفاده از امکانات ربات لطفا از بین کشوی Menu یکی از گزینه ها را انتخاب کنید🙏"
    )
    await update.message.reply_text(welcome_message)
async def prices(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_type = update.effective_chat.type
    if chat_type != "private":
        logger.info(f"Command /prices ordered by {user_id} in non-private chat {update.effective_chat.id}")
        return
    logger.info(f"دکمه (دریافت قیمت لحظه‌ای) توسط کاربر {user_id} انتخاب شد")
    df = get_prices_from_db("limit_prices")
    if create_price_table(df):
        await context.bot.send_photo(
            chat_id=user_id,
            photo=open("limit_prices_table.png", "rb")
        )
        logger.info("تصویر جدول با موفقیت برای کاربر ارسال شد")
    else:
        await context.bot.send_message(
            chat_id=user_id,
            text="🚫 خطایی در ساخت جدول رخ داد. لطفاً بعداً دوباره امتحان کنید."
        )
        logger.warning("ارسال تصویر ناموفق بود!")
async def spot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_type = update.effective_chat.type
    if chat_type != "private":
        logger.info(f"Command /spot ordered by {user_id} in non-private chat {update.effective_chat.id}")
        return
    logger.info(f"دکمه (سفارش فوری) توسط کاربر {user_id} انتخاب شد")
    user_data[user_id] = {"step": "check_user", "order_type": "spot", "asset_type": "standard"}
    df = get_prices_from_db("spot_prices")
    if create_price_table(df, title="‼️ جدول قیمت سفارشات فوری"):
        await context.bot.send_photo(
            chat_id=user_id,
            photo=open("spot_prices_table.png", "rb"),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ تأیید و ادامه", callback_data="confirm_spot_order"),
                 InlineKeyboardButton("🚫 لغو سفارش", callback_data="cancel_order")]
            ])
        )
        logger.info("تصویر جدول سفارشات فوری با موفقیت برای کاربر ارسال شد")
    else:
        await context.bot.send_message(
            chat_id=user_id,
            text="🚫 خطایی در ساخت جدول رخ داد. لطفاً بعداً دوباره امتحان کنید."
        )
        logger.warning("ارسال تصویر سفارشات فوری ناموفق بود!")
async def limit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_type = update.effective_chat.type
    if chat_type != "private":
        logger.info(f"Command /limit ordered by {user_id} in non-private chat {update.effective_chat.id}")
        return
    logger.info(f"دکمه (سفارش‌گذاری) توسط کاربر {user_id} انتخاب شد")
    user_data[user_id] = {"step": "check_user", "order_type": "limit", "asset_type": "standard"}
    user_info = get_user_from_db(user_id)
    if user_info:
        user_data[user_id]["name"] = user_info["first_name"]
        user_data[user_id]["last_name"] = user_info["last_name"]
        user_data[user_id]["phone"] = user_info["phone"]
        user_data[user_id]["is_vip"] = user_info["is_vip"]
        await update.message.reply_text(
            f"👤 خانم/آقای {user_info['first_name']} {user_info['last_name']} با شماره تماس {user_info['phone']}، آیا تأیید می‌کنید؟",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("بله 👍", callback_data="confirm_user_info_yes"),
                 InlineKeyboardButton("خیر 👎", callback_data="confirm_user_info_no")],
                [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    else:
        user_data[user_id]["step"] = "name"
        user_data[user_id]["is_new_user"] = True
        await update.message.reply_text(
            "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
        )
async def secondhand(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_type = update.effective_chat.type
    if chat_type != "private":
        logger.info(f"Command /secondhand ordered by {user_id} in non-private chat {update.effective_chat.id}")
        return
    logger.info(f"دکمه (معامله طلای دسته دوم) توسط کاربر {user_id} انتخاب شد")
    user_data[user_id] = {"step": "check_user", "order_type": "second_hand", "transaction_type": None, "asset_type": "second_hand", "photo_ids": []}
    user_info = get_user_from_db(user_id)
    if user_info:
        user_data[user_id]["name"] = user_info["first_name"]
        user_data[user_id]["last_name"] = user_info["last_name"]
        user_data[user_id]["phone"] = user_info["phone"]
        user_data[user_id]["is_vip"] = user_info["is_vip"]
        await update.message.reply_text(
            f"👤 خانم/آقای {user_info['first_name']} {user_info['last_name']} با شماره تماس {user_info['phone']}، آیا تأیید می‌کنید؟",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("بله 👍", callback_data="confirm_user_info_yes"),
                 InlineKeyboardButton("خیر 👎", callback_data="confirm_user_info_no")],
                [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    else:
        user_data[user_id]["step"] = "name"
        user_data[user_id]["is_new_user"] = True
        await update.message.reply_text(
            "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
        )
async def addvip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_type = update.effective_chat.type
    if chat_type != "private":
        logger.info(f"Command /addvip ordered by {user_id} in non-private chat {update.effective_chat.id}")
        return
    if str(user_id) != SAVED_MESSAGES_ID:
        await update.message.reply_text("🚫 دسترسی غیرمجاز. این دستور فقط برای ادمین مجاز است.")
        logger.info(f"Unauthorized access to /addvip by user {user_id}")
        return
    logger.info(f"دکمه (افزودن مشتری VIP) توسط کاربر {user_id} انتخاب شد")
    user_data[user_id] = {"step": "enter_vip_telegram_id", "is_vip_registration": True}
    await update.message.reply_text(
        "لطفا telegram_id کاربر از جدول users را وارد کنید 🙏",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🚫 لغو", callback_data="cancel_vip_registration")]])
    )
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception_type(TimedOut))
async def send_media_with_cleanup(chat_id, photo_ids, text, is_saved=False, context=None, asset_type=None, complete_keyboard=None, order_type=None):
    try:
        logger.info(f"Sending media to chat {chat_id}, asset_type: {asset_type}, order_type: {order_type}")
        if photo_ids and asset_type == "second_hand":
            media = [InputMediaPhoto(media=photo_id, caption=text if i == 0 else "") for i, photo_id in enumerate(photo_ids)]
            media_group = await context.bot.send_media_group(chat_id=chat_id, media=media)
            message_ids = [msg.message_id for msg in media_group]
            logger.info(f"Sent media group to chat {chat_id}, message_ids: {message_ids}")
            return message_ids[0], message_ids
        elif asset_type == "standard":
            photo_file_id = SPOT_FIXED_IMAGE_FILE_ID if order_type == "spot" else LIMIT_FIXED_IMAGE_FILE_ID
            msg = await context.bot.send_photo(
                chat_id=chat_id,
                photo=photo_file_id,
                caption=text,
                reply_markup=complete_keyboard if is_saved and chat_id != SAVED_MESSAGES_ID else None
            )
            logger.info(f"Sent photo to chat {chat_id}, message_id: {msg.message_id}")
            return msg.message_id, [msg.message_id]
        else:
            msg = await context.bot.send_message(
                chat_id=chat_id,
                text=text,
                reply_markup=complete_keyboard if is_saved and chat_id != SAVED_MESSAGES_ID else None
            )
            logger.info(f"Sent text message to chat {chat_id}, message_id: {msg.message_id}")
            return msg.message_id, [msg.message_id]
    except TimedOut as e:
        logger.error(f"Timeout sending message to chat {chat_id}: {e}")
        raise
    except Exception as e:
        logger.error(f"Failed to send message to chat {chat_id}: {e}")
        raise
async def handle_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    chat_type = query.message.chat.type
    await query.answer()
    logger.info(f"Callback received from user {user_id}: {query.data}")
    if chat_type != "private" and not query.data.startswith("cancel_") and query.data != "complete_order":
        logger.info(f"Button is touched by {user_id} in non-private chat {query.message.chat_id}")
        return
       
    if query.data == "cancel_order":
        await query.message.reply_text("درخواست شما با موفقیت لغو شد ✅")
        logger.info(f"Order cancelled by user {user_id}")
        if user_id in user_data:
            del user_data[user_id]
        return
    elif query.data.startswith("delete_order_"):
        try:
            order_id = int(query.data.split("_")[2])
        except ValueError:
            logger.warning(f"Invalid delete callback: {query.data}")
            return
        pending_order = get_pending_order(order_id)
        if not pending_order:
            await query.message.reply_text("🚫 سفارش تکمیل یا حذف شده است.")
            return
        if user_id != pending_order["telegram_id"]:
            await context.bot.send_message(user_id, "🚫 این سفارش متعلق به شما نیست.")
            return
        delete_coroutine = await delete_pending_order_and_proposals(order_id)
        if delete_coroutine:
            await delete_coroutine(context)
            if pending_order["order_type"] == "spot":
                await context.bot.send_message(user_id, "✅سفارش شما با موفقیت حذف شد✅")
            else:
                if pending_order["asset"] in ["دلار", "یورو", "تتر"]:
                    await context.bot.send_message(user_id, "✅سفارش شما با موفقیت حذف شد✅")
                else:
                    await context.bot.send_message(user_id, "✅سفارش شما با موفقیت از کانال حذف شد✅")
            logger.info(f"Order {order_id} deleted by user {user_id}")
        else:
            await context.bot.send_message(user_id, "🚫 خطا در حذف سفارش.")
            logger.error(f"Failed to delete order {order_id} for user {user_id}")
    elif query.data.startswith("complete_order"):
        if str(user_id) != SAVED_MESSAGES_ID:
            await query.message.reply_text("🚫 دسترسی غیرمجاز. فقط ادمین می‌تواند سفارش را تکمیل کند.")
            return
        try:
            order_id = int(query.data.split("_")[2]) if query.data.startswith("complete_order_") else None
            if not order_id:
                db = mysql.connector.connect(**ORDERS_DB_CONFIG)
                cursor = db.cursor()
                cursor.execute(
                    "SELECT id, channel_message_id, saved_message_id, group_message_id, asset_type, transaction_type, price, telegram_id, first_name, last_name, phone, asset, quantity, unit, expiry_time, order_type, description, photo_ids, has_invoice FROM pending_orders WHERE saved_message_id = %s",
                    (query.message.message_id,)
                )
                order = cursor.fetchone()
                db.close()
                if not order:
                    logger.error(f"No order found for saved_message_id {query.message.message_id}")
                    await query.message.reply_text("🚫 داده‌های سفارش یافت نشد.")
                    return
                columns = ['id', 'channel_message_id', 'saved_message_id', 'group_message_id', 'asset_type', 'transaction_type', 'price', 'telegram_id', 'first_name', 'last_name', 'phone', 'asset', 'quantity', 'unit', 'expiry_time', 'order_type', 'description', 'photo_ids', 'has_invoice']
                pending_order = dict(zip(columns, order))
            else:
                pending_order = get_pending_order(order_id)
                if not pending_order:
                    logger.error(f"No order found for order_id {order_id}")
                    await query.message.reply_text("🚫 داده‌های سفارش یافت نشد.")
                    return
            user_info = get_user_from_db(pending_order["telegram_id"])
            if not user_info:
                logger.error(f"No user found in database for telegram_id {pending_order['telegram_id']}")
                await query.message.reply_text("🚫 اطلاعات کاربر در دیتابیس یافت نشد.")
                return
            is_vip = user_info.get("is_vip") == "yes"
            if pending_order["order_type"] == "spot":
                df = get_prices_from_db("spot_prices")
                asset_for_price = "دلار تتر" if pending_order["asset"] == "تتر" else pending_order["asset"]
                if df is None or asset_for_price not in df["asset"].values:
                    logger.error(f"Price not found for asset: '{asset_for_price}' in spot_prices")
                    await query.message.reply_text("🚫 قیمت برای این دارایی یافت نشد.")
                    return
                agreed_price = df[df["asset"] == asset_for_price][
                    "buy_price" if pending_order["transaction_type"] == "خرید" else "sell_price"
                ].iloc[0]
            else:
                agreed_price = pending_order["price"]
                logger.info(f"Saving order {pending_order['id']} to orders table with agreed_price {agreed_price}")
                if not save_order_to_db_from_pending(pending_order, agreed_price):
                    logger.error(f"Failed to save order {pending_order['id']} to orders table")
                    await query.message.reply_text("🚫 خطا در ذخیره سفارش در جدول نهایی.")
                    return
            logger.info(f"Deleting messages for order {pending_order['id']}")
            delete_func = await delete_pending_order_and_proposals(pending_order["id"])
            if delete_func:
                await delete_func(context)
                if pending_order["order_type"] == "spot":
                    logger.info(f"Saving spot order for telegram_id {pending_order['telegram_id']}")
                    if not save_spot_order_to_db(pending_order["telegram_id"], pending_order):
                        logger.error(f"Failed to save spot order for telegram_id {pending_order['telegram_id']}")
                        await query.message.reply_text("🚫 خطا در ذخیره سفارش فوری.")
                        return
                await query.message.reply_text("✅سفارش با موفقیت ثبت شد✅")
                logger.info(f"Order {pending_order['id']} completed and deleted by user {user_id}")
                if user_id in user_data:
                    logger.info(f"Removing user_data for user {user_id}")
                    del user_data[user_id]
            else:
                logger.error(f"Failed to delete order {pending_order['id']} from database")
                await query.message.reply_text("🚫 خطا در حذف سفارش از دیتابیس.")
                return
        except Exception as e:
            logger.error(f"Error completing order for user {user_id}: {str(e)}", exc_info=True)
            await query.message.reply_text(f"🚫 خطایی در تکمیل سفارش رخ داد: {str(e)}")
    elif query.data == "show_prices":
        logger.info(f"دکمه (دریافت قیمت لحظه‌ای) توسط کاربر {user_id} انتخاب شد")
        df = get_prices_from_db("limit_prices")
        if create_price_table(df):
            await context.bot.send_photo(
                chat_id=user_id,
                photo=open("limit_prices_table.png", "rb")
            )
            logger.info("تصویر جدول با موفقیت برای کاربر ارسال شد")
        else:
            await context.bot.send_message(
                chat_id=user_id,
                text="🚫 خطایی در ساخت جدول رخ داد. لطفاً بعداً دوباره امتحان کنید."
                )
            logger.warning("ارسال تصویر ناموفق بود!")
    elif query.data == "limit_order":
        logger.info(f"دکمه (سفارش‌گذاری) توسط کاربر {user_id} انتخاب شد")
        user_data[user_id] = {"step": "check_user", "order_type": "limit", "asset_type": "standard"}
        user_info = get_user_from_db(user_id)
        if user_info:
            user_data[user_id]["name"] = user_info["first_name"]
            user_data[user_id]["last_name"] = user_info["last_name"]
            user_data[user_id]["phone"] = user_info["phone"]
            user_data[user_id]["is_vip"] = user_info["is_vip"]
            await query.message.reply_text(
                f"👤 خانم/آقای {user_info['first_name']} {user_info['last_name']} با شماره تماس {user_info['phone']}، آیا تأیید می‌کنید؟",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="confirm_user_info_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="confirm_user_info_no")],
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        else:
            user_data[user_id]["step"] = "name"
            user_data[user_id]["is_new_user"] = True
            await query.message.reply_text(
                "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
            )
    elif query.data == "spot_order":
        logger.info(f"دکمه (سفارش فوری) توسط کاربر {user_id} انتخاب شد")
        user_data[user_id] = {"step": "check_user", "order_type": "spot", "asset_type": "standard"}
        df = get_prices_from_db("spot_prices")
        if create_price_table(df, title="‼️ جدول قیمت سفارشات فوری"):
            await context.bot.send_photo(
                chat_id=user_id,
                photo=open("spot_prices_table.png", "rb"),
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("✅ تأیید و ادامه", callback_data="confirm_spot_order"),
                     InlineKeyboardButton("🚫 لغو سفارش", callback_data="cancel_order")]
                ])
            )
            logger.info("تصویر جدول سفارشات فوری با موفقیت برای کاربر ارسال شد")
        else:
            await context.bot.send_message(
                chat_id=user_id,
                text="🚫 خطایی در ساخت جدول رخ داد. لطفاً بعداً دوباره امتحان کنید."
            )
            logger.warning("ارسال تصویر سفارشات فوری ناموفق بود!")
    elif query.data == "confirm_spot_order":
        user_data[user_id]["step"] = "check_user"
        user_info = get_user_from_db(user_id)
        if user_info:
            user_data[user_id]["name"] = user_info["first_name"]
            user_data[user_id]["last_name"] = user_info["last_name"]
            user_data[user_id]["phone"] = user_info["phone"]
            user_data[user_id]["is_vip"] = user_info["is_vip"]
            await query.message.reply_text(
                f"👤 خانم/آقای {user_info['first_name']} {user_info['last_name']} با شماره تماس {user_info['phone']}، آیا تأیید می‌کنید؟",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="confirm_user_info_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="confirm_user_info_no")],
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        else:
            user_data[user_id]["step"] = "name"
            user_data[user_id]["is_new_user"] = True
            await query.message.reply_text(
                "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
                )
    elif query.data == "second_hand_order":
        logger.info(f"دکمه (معامله طلای دسته دوم) توسط کاربر {user_id} انتخاب شد")
        user_data[user_id] = {"step": "check_user", "order_type": "second_hand", "transaction_type": None, "asset_type": "second_hand", "photo_ids": []}
        user_info = get_user_from_db(user_id)
        if user_info:
            user_data[user_id]["name"] = user_info["first_name"]
            user_data[user_id]["last_name"] = user_info["last_name"]
            user_data[user_id]["phone"] = user_info["phone"]
            user_data[user_id]["is_vip"] = user_info["is_vip"]
            await query.message.reply_text(
                f"👤 خانم/آقای {user_info['first_name']} {user_info['last_name']} با شماره تماس {user_info['phone']}، آیا تأیید می‌کنید؟",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="confirm_user_info_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="confirm_user_info_no")],
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        else:
            user_data[user_id]["step"] = "name"
            user_data[user_id]["is_new_user"] = True
            await query.message.reply_text(
                "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
            )
    elif query.data == "add_vip_customer" and str(user_id) == SAVED_MESSAGES_ID:
        logger.info(f"دکمه (افزودن مشتری VIP) توسط کاربر {user_id} انتخاب شد")
        user_data[user_id] = {"step": "enter_vip_telegram_id", "is_vip_registration": True}
        await query.message.reply_text(
            "لطفا telegram_id کاربر از جدول users را وارد کنید 🙏",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🚫 لغو", callback_data="cancel_vip_registration")]])
        )
    elif query.data == "confirm_user_info_yes":
        if user_data[user_id].get("is_update", False):
            if not save_user_to_db(user_data[user_id]["name"], user_data[user_id]["last_name"], user_data[user_id]["phone"], user_id):
                await query.message.reply_text("🚫 خطا در ذخیره اطلاعات جدید کاربر.")
                return
            if not update_user_identity(user_id, user_data[user_id]["name"], user_data[user_id]["last_name"], user_data[user_id]["phone"]):
                await query.message.reply_text("🚫 خطا در بروزرسانی اطلاعات کاربر.")
                return
            del user_data[user_id]["is_update"]
        elif user_data[user_id].get("is_new_user", False):
            if not save_user_to_db(user_data[user_id]["name"], user_data[user_id]["last_name"], user_data[user_id]["phone"], user_id):
                await query.message.reply_text("🚫 خطا در ذخیره اطلاعات کاربر. لطفاً دوباره امتحان کنید.")
                return
        is_vip = user_data[user_id].get("is_vip") == "yes"
        if user_data[user_id]["order_type"] == "limit":
            user_data[user_id]["step"] = "send_voice_guide_limit"
            voice_id = LIMIT_VIP_VOICE_ID if is_vip else LIMIT_GENERAL_VOICE_ID
            await context.bot.send_voice(chat_id=user_id, voice=voice_id)
            if is_vip:
                guide_text = """راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (تعداد مورد نظر شما) (دارایی مورد نظر شما) (قیمت هر واحد از دارایی مدنظر شما)\n\nمثال سکه:\n1) خرید 2 عدد نیم سکه به قیمت 60 میلیون\n2) فروش 3 عدد سکه امامی به قیمت 113000000 \n3) فروش 2 ربع سکه 40 میلیون \n\nمثال طلای 18 عیار:\n1) خرید 20 گرم طلای 18 عیار به قیمت 11 میلیون و 500 هزار\n2) فروش 20.56 طلای 18 عیار به قیمت 11500000\n3)خرید 65.01 طلای 18
                عیار 11 میلیون و 500 هزار\n\nمثال ارزهای فیات:\n1) خرید 1000 عدد دلار به قیمت 114 هزار\n2) فروش 1500 یورو به قیمت 123000\n3) خرید 2000 تتر 113500\n\nدارایی های قابل معامله:\nطلای 18 عیار\nربع سکه\nنیم سکه\nسکه امامی\nسکه بهار آزادی\nدلار\nتتر\nیورو"""
            else:
                guide_text = "راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (تعداد مورد نظر شما) (دارایی مورد نظر شما) (قیمت هر واحد از دارایی مدنظر شما)\n\nمثال سکه:\n1) خرید 2 عدد نیم سکه به قیمت 60 میلیون\n2) فروش 3 عدد سکه امامی به قیمت 113000000 \n3) فروش 2 ربع سکه 40 میلیون \n\nمثال طلای 18 عیار:\n1) خرید 20 گرم طلای 18 عیار به قیمت 11 میلیون و 500 هزار\n2) فروش 20.56 طلای 18 عیار به قیمت 11500000\n3)خرید 65.01 طلای 18 عیار 11 میلیون و 500 هزار\n\nدارایی های قابل معامله:\nطلای 18 عیار\nربع سکه\nنیم سکه\nسکه امامی\nسکه بهار آزادی"
            await query.message.reply_text(guide_text)
            await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
            user_data[user_id]["step"] = "wait_for_voice_limit"
        elif user_data[user_id]["order_type"] == "second_hand":
            user_data[user_id]["step"] = "send_voice_guide_second_hand"
            await context.bot.send_voice(chat_id=user_id, voice=SECOND_HAND_VOICE_ID)
            guide_text = "راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (مقدار مورد نظر شما) (دارایی مورد نظر شما) (قیمت هر واحد از دارایی مورد نظر شما)\nمثال:\n1) خرید 13 گوشواره طلا به قیمت 10 میلیون و 900 هزار\n2) فروش 20.56 گرم دستبند طلا همراه نگین به قیمت 10900000"
            await query.message.reply_text(guide_text)
            await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
            user_data[user_id]["step"] = "wait_for_voice_second_hand"
        elif user_data[user_id]["order_type"] == "spot":
            user_data[user_id]["step"] = "send_voice_guide"
            voice_id = SPOT_VIP_VOICE_ID if is_vip else SPOT_GENERAL_VOICE_ID
            await context.bot.send_voice(chat_id=user_id, voice=voice_id)
            if is_vip:
                guide_text = "راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (تعداد مورد نظر شما) (دارایی مورد نظر شما)\n\nمثال سکه:\n1) خرید 2 عدد نیم سکه\n2) فروش 3 سکه امامی\n\nمثال طلای 18 عیار:\n1) خرید 20 گرم طلای 18 عیار\n2) فروش 20.56 طلای 18 عیار\n\nمثال ارزهای فیات:\n1) خرید 1000 عدد دلار\n2) فروش 1500 عدد یورو\n\nدارایی های قابل معامله:\nطلای 18 عیار\nربع سکه\nنیم سکه\nسکه امامی\nسکه بهار آزادی\nدلار\nتتر\nیورو"
            else:
                guide_text = "راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (تعداد مورد نظر شما) (دارایی مورد نظر شما)\n\nمثال سکه:\n1) خرید 2 عدد نیم سکه\n2) فروش 3 سکه امامی\n\nمثال طلای 18 عیار:\n1) خرید 20 گرم طلای 18 عیار\n2) فروش 20.56 طلای 18 عیار\n\nدارایی های قابل معامله:\nطلای 18 عیار\nربع سکه\nنیم سکه\nسکه امامی\nسکه بهار آزادی"
            await query.message.reply_text(guide_text)
            await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
            user_data[user_id]["step"] = "wait_for_voice"
    elif query.data == "has_invoice_yes":
        user_data[user_id]["has_invoice"] = "yes"
        user_data[user_id]["step"] = "upload_first_photo"
        await query.message.reply_text(
            "لطفا اولین عکس از دارایی خود را ارسال کنید (این عکس توسط اعضای گروه قابل مشاهده است.)",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                 InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    elif query.data == "has_invoice_no":
        user_data[user_id]["has_invoice"] = "no"
        await query.message.reply_text("لطفا منتظر تماس ادمین باشید ☺️")
        saved_text = (
            f"🛍 درخواست فروش طلای دست دوم\n"
            f"👤 نام: {user_data[user_id]['name']}\n"
            f"👤 نام خانوادگی: {user_data[user_id]['last_name']}\n"
            f"📞 شماره تماس: {user_data[user_id]['phone']}"
        )
        await context.bot.send_message(
            chat_id=SAVED_MESSAGES_ID,
            text=saved_text
        )
        if user_id in user_data:
            del user_data[user_id]
    elif query.data == "confirm_user_info_no":
        delete_user_data(user_id)
        user_data[user_id]["step"] = "name"
        user_data[user_id]["is_update"] = True
        user_data[user_id]["is_new_user"] = False
        await query.message.reply_text(
            "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
        )
    elif query.data == "cancel_vip_registration" and str(user_id) == SAVED_MESSAGES_ID:
        await query.message.reply_text("🚫 ثبت مشتری VIP لغو شد.")
        logger.info(f"VIP registration cancelled by user {user_id}")
        if user_id in user_data:
            del user_data[user_id]
    elif query.data == "previous_question":
        current_step = user_data[user_id]["step"]
        logger.info(f"Previous question requested by {user_id} in step {current_step}")
        if not current_step:
            logger.warning(f"No step found for user {user_id}")
            await query.message.reply_text("🚫 خطایی رخ داد. لطفاً یکی از دستورات منو را انتخاب کنید.")
            return
        if current_step == "check_user":
            await query.message.reply_text("🚫 این اولین مرحله است. لطفاً ادامه دهید یا دستور دیگری از منو انتخاب کنید.")
            return
        elif current_step == "name":
            user_data[user_id]["step"] = "check_user"
            await query.message.reply_text("👋 خوش آمدید!")
            await query.message.reply_text(
                "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
            )
        elif current_step == "last_name":
            user_data[user_id]["step"] = "name"
            await query.message.reply_text(
                "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order"),
                     InlineKeyboardButton("⬅️ سوال قبلی", callback_data="previous_question")]
                ])
            )
        elif current_step == "phone":
            user_data[user_id]["step"] = "last_name"
            await query.message.reply_text(
                "لطفاً نام خانوادگی خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order"),
                     InlineKeyboardButton("⬅️ سوال قبلی", callback_data="previous_question")]
                ])
            )
        elif current_step == "confirm_user_info":
            user_data[user_id]["step"] = "phone"
            await query.message.reply_text(
                "لطفاً شماره تماس خود را وارد کنید (لطفاً اعداد را فقط به انگلیسی وارد کنید):",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order"),
                     InlineKeyboardButton("⬅️ سوال قبلی", callback_data="previous_question")]
                ])
            )
        elif current_step == "has_invoice":
            user_data[user_id]["step"] = "wait_for_voice_second_hand"
            await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
        elif current_step == "upload_first_photo":
            user_data[user_id]["step"] = "has_invoice"
            await query.message.reply_text(
                "آیا فاکتور خرید دارید؟",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="has_invoice_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="has_invoice_no")],
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        elif current_step == "confirm_first_photo":
            user_data[user_id]["step"] = "upload_first_photo"
            user_data[user_id]["photo_ids"] = []
            await query.message.reply_text(
                "لطفا اولین عکس از دارایی خود را ارسال کنید (این عکس توسط اعضای گروه قابل مشاهده است.)",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        elif current_step == "upload_second_photo":
            user_data[user_id]["step"] = "confirm_first_photo"
            user_data[user_id]["photo_ids"] = user_data[user_id]["photo_ids"][:1]
            await query.message.reply_text(
                "آیا از عکس ارسالی خود مطمئن هستید؟",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="confirm_photo_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="confirm_photo_no")],
                     [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        elif current_step == "confirm_second_photo":
            user_data[user_id]["step"] = "upload_second_photo"
            user_data[user_id]["photo_ids"] = user_data[user_id]["photo_ids"][:1]
            await query.message.reply_text(
                "لطفا عکس دوم از دارایی خود را از زاویه دیگر ارسال کنید (این عکس توسط اعضای گروه قابل مشاهده است.)",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        elif current_step == "has_description":
            if user_data[user_id]["transaction_type"] == "فروش":
                user_data[user_id]["step"] = "confirm_second_photo"
                await query.message.reply_text(
                    "آیا از عکس ارسالی دوم خود مطمئن هستید؟",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("بله 👍", callback_data="confirm_photo_yes"),
                         InlineKeyboardButton("خیر 👎", callback_data="confirm_photo_no")],
                        [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                    ])
                )
            else:
                user_data[user_id]["step"] = "wait_for_voice_second_hand"
                await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
        elif current_step == "description_input":
            user_data[user_id]["step"] = "has_description"
            await query.message.reply_text(
                "آیا توضیحات اضافی مایل هستید در اختیار اعضای گروه قرار دهید؟",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="has_description_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="has_description_no")],
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        elif current_step == "description_voice":
            user_data[user_id]["step"] = "description_input"
            await query.message.reply_text(
                "لطفا توضیحات خود در قالب ویس یا متن بیان کنید 🙏 (لطفا توضیحتان کوتاه و حداکثر 200 کاراکتر باشد)",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        elif current_step == "confirm_description":
            user_data[user_id]["step"] = "description_input"
            await query.message.reply_text(
                "لطفا توضیحات خود در قالب ویس یا متن بیان کنید 🙏 (لطفا توضیحتان کوتاه و حداکثر 200 کاراکتر باشد)",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        elif current_step == "confirm_order" and user_data[user_id]["order_type"] == "second_hand":
            user_data[user_id]["step"] = "has_description"
            await query.message.reply_text(
                "آیا توضیحات اضافی مایل هستید در اختیار اعضای گروه قرار دهید؟",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="has_description_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="has_description_no")],
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        elif current_step in ["wait_for_voice_limit", "confirm_order"]:
            user_data[user_id]["step"] = "send_voice_guide_limit"
            is_vip = user_data[user_id].get("is_vip") == "yes"
            voice_id = LIMIT_VIP_VOICE_ID if is_vip else LIMIT_GENERAL_VOICE_ID
            await context.bot.send_voice(chat_id=user_id, voice=voice_id)
            if is_vip:
                guide_text = "راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (تعداد مورد نظر شما) (دارایی مورد نظر شما) (قیمت هر واحد از دارایی مدنظر شما)\n\nمثال سکه:\n1) خرید 2 عدد نیم سکه به قیمت 60 میلیون\n2) فروش 3 عدد سکه امامی به قیمت 113000000 \n3) فروش 2 ربع سکه 40 میلیون \n\nمثال طلای 18 عیار:\n1) خرید 20 گرم طلای 18 عیار به قیمت 11 میلیون و 500 هزار\n2) فروش 20.56 طلای 18 عیار به قیمت 11500000\n3)خرید 65.01 طلای 18 عیار 11 میلیون و 500 هزار\n\nمثال ارزهای فیات:\n1) خرید 1000 عدد دلار به قیمت 114 هزار\n2) فروش 1500 یورو به قیمت 123000\n3) خرید 2000 تتر 113500\n\nدارایی های قابل معامله:\nطلای 18 عیار\nربع سکه\nنیم سکه\nسکه امامی\nسکه بهار آزادی\nدلار\nتتر\nیورو"
            else:
                guide_text = """راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (تعداد مورد نظر شما) (دارایی مورد نظر شما) (قیمت هر واحد از دارایی مدنظر شما)\n\nمثال سکه:\n1) خرید 2 عدد نیم سکه به قیمت 60 میلیون\n2) فروش 3 عدد سکه امامی به قیمت 113000000 \n3) فروش 2 ربع سکه 40 میلیون \n\nمثال طلای 18 عیار:\n1) خرید 20 گرم طلای 18 عیار به قیمت 11 میلیون و 500 هزار\n2) فروش 20.56 طلای 18 عیار به قیمت 11500000\n3)خرید 65.01 طلای 18 عیار 11 میلیون و 500 هزار\n\nدارایی های قابل معامله:\nطلای 18 عیار\nربع سکه\nنیم سکه\nسکه امامی\nسکه بهار آزادی"""
            await query.message.reply_text(guide_text)
            await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
            user_data[user_id]["step"] = "wait_for_voice_limit"
        elif current_step in ["wait_for_voice_second_hand", "confirm_order"] and user_data[user_id]["order_type"] == "second_hand":
            user_data[user_id]["step"] = "send_voice_guide_second_hand"
            await context.bot.send_voice(chat_id=user_id, voice=SECOND_HAND_VOICE_ID)
            guide_text = "راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (مقدار مورد نظر شما) (دارایی مورد نظر شما) (قیمت هر واحد از دارایی مورد نظر شما)\nمثال:\n1) خرید 13 گوشواره طلا به قیمت 10 میلیون و 900 هزار\n2) فروش 20.56 گرم دستبند طلا همراه نگین به قیمت 10900000"
            await query.message.reply_text(guide_text)
            await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
            user_data[user_id]["step"] = "wait_for_voice_second_hand"
        elif current_step in ["wait_for_voice", "confirm_order_spot"]:
            user_data[user_id]["step"] = "send_voice_guide"
            is_vip = user_data[user_id].get("is_vip") == "yes"
            voice_id = SPOT_VIP_VOICE_ID if is_vip else SPOT_GENERAL_VOICE_ID
            await context.bot.send_voice(chat_id=user_id, voice=voice_id)
            if is_vip:
                guide_text = """راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (تعداد مورد نظر شما) (دارایی مورد نظر شما)\n\nمثال سکه:\n1) خرید 2 عدد نیم سکه\n2) فروش 3 سکه امامی\n\nمثال طلای 18 عیار:\n1) خرید 20 گرم طلای 18 عیار\n2) فروش 20.56 طلای 18 عیار\n\nمثال ارزهای فیات:\n1) خرید 1000
                عدد دلار\n2) فروش 1500 عدد یورو\n\nدارایی های قابل معامله:\nطلای 18 عیار\nربع سکه\nنیم سکه\nسکه امامی\nسکه بهار آزادی\nدلار\nتتر\nیورو"""
            else:
                guide_text = "راهنمای ثبت سفارش به صورت متنی؛ لطفا طبق الگو زیر سفارش خود را بنویسید (برای دیدن راهنمای ثبت سفارش به صورت ویس فایل صوتی فوق را گوش دهید):\n\n(خرید/فروش) (تعداد مورد نظر شما) (دارایی مورد نظر شما)\n\nمثال سکه:\n1) خرید 2 عدد نیم سکه\n2) فروش 3 سکه امامی\n\nمثال طلای 18 عیار:\n1) خرید 20 گرم طلای 18 عیار\n2) فروش 20.56 طلای 18 عیار\n\nدارایی های قابل معامله:\nطلای 18 عیار\nربع سکه\nنیم سکه\nسکه امامی\nسکه بهار آزادی"
            await query.message.reply_text(guide_text)
            await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
            user_data[user_id]["step"] = "wait_for_voice"
        elif current_step == "has_invoice":
            user_data[user_id]["step"] = "check_user"
            user_info = get_user_from_db(user_id)
            if user_info:
                await query.message.reply_text(
                    f"👤 خانم/آقای {user_info['first_name']} {user_info['last_name']} با شماره تماس {user_info['phone']}، آیا تأیید می‌کنید؟",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("بله 👍", callback_data="confirm_user_info_yes"),
                         InlineKeyboardButton("خیر 👎", callback_data="confirm_user_info_no")],
                         [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                    ])
                )
            else:
                await query.message.reply_text("👋 خوش آمدید!")
                user_data[user_id]["step"] = "name"
                user_data[user_id]["is_new_user"] = True
                await query.message.reply_text(
                    "لطفاً نام خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
                )
    elif query.data in ["confirm_photo_yes", "confirm_photo_no"]:
        current_step = user_data[user_id]["step"]
        logger.info(f"Processing confirm_photo for user {user_id}, step: {current_step}, callback: {query.data}")
        try:
            if query.data == "confirm_photo_yes":
                if current_step == "confirm_first_photo":
                    logger.info(f"User {user_id} confirmed first photo, setting step to 'upload_second_photo'")
                    await query.message.reply_text(
                        "عکس اول شما تایید شد ✅\nلطفا عکس دوم از دارایی خود را از زاویه دیگر ارسال کنید (این عکس توسط اعضای گروه قابل مشاهده است.)",
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                             InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                        ])
                    )
                    user_data[user_id]["step"] = "upload_second_photo"
                elif current_step == "confirm_second_photo":
                    logger.info(f"User {user_id} confirmed second photo, setting step to 'has_description'")
                    await query.message.reply_text("عکس دوم شما تایید شد ✅")
                    await asyncio.sleep(0.5) # وقفه کوچک
                    user_data[user_id]["step"] = "has_description"
                    await query.message.reply_text(
                        "آیا توضیحات اضافی مایل هستید در اختیار اعضای گروه قرار دهید؟",
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("بله 👍", callback_data="has_description_yes"),
                             InlineKeyboardButton("خیر 👎", callback_data="has_description_no")],
                             [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                             InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                        ])
                    )
                    logger.info(f"Sent has_description request for user {user_id}")
            elif query.data == "confirm_photo_no":
                if current_step == "confirm_first_photo":
                    user_data[user_id]["step"] = "upload_first_photo"
                    user_data[user_id]["photo_ids"] = []
                    await query.message.reply_text(
                        "لطفا اولین عکس از دارایی خود را ارسال کنید (این عکس توسط اعضای گروه قابل مشاهده است.)",
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                             InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                        ])
                    )
                elif current_step == "confirm_second_photo":
                    user_data[user_id]["step"] = "upload_second_photo"
                    user_data[user_id]["photo_ids"] = user_data[user_id]["photo_ids"][:1]
                    await query.message.reply_text(
                        "لطفا عکس دوم از دارایی خود را از زاویه دیگر ارسال کنید (این عکس توسط اعضای گروه قابل مشاهده است.)",
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                             InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                        ])
                    )
        except Exception as e:
            logger.error(f"Error processing confirm_photo for user {user_id}: {e}")
            await query.message.reply_text("🚫 خطایی رخ داد. لطفاً دوباره امتحان کنید.")
    elif query.data == "has_description_yes":
        user_data[user_id]["step"] = "description_input"
        await query.message.reply_text(
            "لطفا توضیحات خود در قالب ویس یا متن بیان کنید 🙏 (لطفا توضیحتان کوتاه و حداکثر 200 کاراکتر باشد)",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                 InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    elif query.data == "has_description_no":
        user_data[user_id]["step"] = "confirm_order"
        gross_amount = user_data[user_id]["quantity"] * user_data[user_id]["price"]
        commission = gross_amount * COMMISSION_RATE
        payment_label = "پرداختی" if user_data[user_id]["transaction_type"] == "خرید" else "دریافتی"
        net_amount = gross_amount + commission if user_data[user_id]["transaction_type"] == "خرید" else gross_amount - commission
        full_name = f"{user_data[user_id]['name']} {user_data[user_id]['last_name']}"
        confirmation_text = (
            f"👤 خانم/آقای {full_name}\n"
            f"🛍 دارایی: {user_data[user_id]['asset']}\n"
            f"⚖️ گرم: {user_data[user_id]['quantity']}\n"
            f"💸 مقدار ناخالص {payment_label}: {format_number(gross_amount)} تومان\n"
            f"🧾 هزینه کارمزد: {format_number(commission)} تومان\n"
            f"💰 مقدار خالص {payment_label} (پس از اعمال کارمزد): {format_number(net_amount)} تومان\n"
            f"❓ آیا از ثبت سفارش مطمئن هستید؟"
        )
        await query.message.reply_text(
            confirmation_text,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("بله، تایید می کنم 👍", callback_data="confirm_order_final")],
                [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                 InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    elif query.data == "confirm_description_yes":
        text = user_data[user_id]["description_text"]
        if len(text) > 200:
            await query.message.reply_text(
                "🚫 توضیحات شما خیلی طولانی است، لطفاً کمی خلاصه‌تر توضیح دهید 🙏 (حداکثر 200 کاراکتر)",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
            user_data[user_id]["step"] = "description_input"
            return
        user_data[user_id]["description"] = text
        user_data[user_id]["step"] = "confirm_order"
        gross_amount = user_data[user_id]["quantity"] * user_data[user_id]["price"]
        commission = gross_amount * COMMISSION_RATE
        payment_label = "پرداختی" if user_data[user_id]["transaction_type"] == "خرید" else "دریافتی"
        net_amount = gross_amount + commission if user_data[user_id]["transaction_type"] == "خرید" else gross_amount - commission
        full_name = f"{user_data[user_id]['name']} {user_data[user_id]['last_name']}"
        confirmation_text = (
            f"👤 خانم/آقای {full_name}\n"
            f"🛍 دارایی: {user_data[user_id]['asset']}\n"
            f"⚖️ گرم: {user_data[user_id]['quantity']}\n"
            f"💸 مقدار ناخالص {payment_label}: {format_number(gross_amount)} تومان\n"
            f"🧾 هزینه کارمزد: {format_number(commission)} تومان\n"
            f"💰 مقدار خالص {payment_label} (پس از اعمال کارمزد): {format_number(net_amount)} تومان\n"
            f"📝 توضیحات شما: {text}\n"
            f"❓ آیا از ثبت سفارش مطمئن هستید؟"
        )
        await query.message.reply_text(
            confirmation_text,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("بله، تایید می کنم 👍", callback_data="confirm_order_final")],
                [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                 InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    elif query.data == "confirm_description_no":
        user_data[user_id]["step"] = "description_input"
        await query.message.reply_text(
            "لطفا توضیحات خود در قالب ویس یا متن بیان کنید 🙏 (لطفا توضیحتان کوتاه و حداکثر 200 کاراکتر باشد)",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                 InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    elif user_data.get(user_id, {}).get("step") == "confirm_voice" and query.data == "confirm_voice":
        if user_data[user_id].get("order_type") == "second_hand":
            if user_data[user_id]["transaction_type"] == "فروش":
                user_data[user_id]["step"] = "has_invoice"
                await query.message.reply_text(
                    "آیا فاکتور خرید دارید؟",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("بله 👍", callback_data="has_invoice_yes"),
                         InlineKeyboardButton("خیر 👎", callback_data="has_invoice_no")],
                        [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                         InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                    ])
                )
            else:
                user_data[user_id]["step"] = "has_description"
                await query.message.reply_text(
                    "آیا توضیحات اضافی مایل هستید در اختیار اعضای گروه قرار دهید؟",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("بله 👍", callback_data="has_description_yes"),
                         InlineKeyboardButton("خیر 👎", callback_data="has_description_no")],
                        [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                         InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                    ])
                )
    elif user_data.get(user_id, {}).get("step") == "confirm_order" and query.data == "confirm_order_final":
        if user_data[user_id]["order_type"] == "limit":
            await send_limit_order_messages(query, context, user_id)
        elif user_data[user_id]["order_type"] == "second_hand":
            if "expiry_time" not in user_data[user_id]:
                user_data[user_id]["expiry_time"] = int(time.time()) + 604800
            await send_limit_order_messages(query, context, user_id)
    elif query.data == "confirm_order_spot_final":
        if user_data[user_id]["order_type"] == "spot":
            user_data[user_id]["order_type"] = "spot" # Ensure
            user_data[user_id]["expiry_time"] = int(time.time()) + 604800
            await send_limit_order_messages(query, context, user_id)
    elif query.data == "retry_description_voice":
        user_data[user_id]["step"] = "description_input"
        await query.message.reply_text(
            "لطفا توضیحات خود در قالب ویس یا متن بیان کنید 🙏 (لطفا توضیحتان کوتاه و حداکثر 200 کاراکتر باشد)",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                 InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
            ])
        )
    elif query.data == "retry_voice":
        await query.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
        if user_data[user_id]["order_type"] == "limit":
            user_data[user_id]["step"] = "wait_for_voice_limit"
        elif user_data[user_id]["order_type"] == "second_hand":
            user_data[user_id]["step"] = "wait_for_voice_second_hand"
        else:
            user_data[user_id]["step"] = "wait_for_voice"
    elif query.data == "confirm_voice":
        logger.info(f"Confirm voice selected by user {user_id}")
        if user_id in user_data and "voice_text" in user_data[user_id]:
            voice_text = user_data[user_id]["voice_text"]
            if user_data[user_id]["order_type"] == "limit":
                success = await process_limit_voice_text(user_id, voice_text, update, context)
            elif user_data[user_id]["order_type"] == "second_hand":
                success = await process_second_hand_voice_text(user_id, voice_text, update, context)
            else:
                success = await process_spot_voice_text(user_id, voice_text, update, context)
            if not success:
                logger.error(f"Failed to process text for user {user_id}: {voice_text}")
        else:
            logger.error(f"No text found for user {user_id}")
            await context.bot.send_message(
                chat_id=user_id,
                text="🚫 هیچ متنی یافت نشد. لطفاً دوباره ارسال کنید.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 تلاش دوباره", callback_data="retry_voice")],
                    [InlineKeyboardButton("لغو سفارش ❌", callback_data="cancel_order")]
                ])
            )
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10), retry=retry_if_exception_type(TimedOut))
async def send_limit_order_messages(query: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int):
    async with message_lock:
        logger.info(f"Starting send_limit_order_messages for user {user_id}")
        expiry_time = user_data[user_id]["expiry_time"]
        expiry_jalali = jdatetime.datetime.fromtimestamp(expiry_time).strftime('%Y/%m/%d %H:%M:%S')
        unit = user_data[user_id]["unit"]
        transaction_type = user_data[user_id]["transaction_type"]
        asset_type = user_data[user_id]["asset_type"]
        asset = user_data[user_id]["asset"]
        price = user_data[user_id]["price"]
        quantity = user_data[user_id]["quantity"]
        name = user_data[user_id]["name"]
        last_name = user_data[user_id]["last_name"]
        phone = user_data[user_id]["phone"]
        order_type = user_data[user_id]["order_type"]
        is_vip = user_data[user_id].get("is_vip") == "yes"
        is_special_asset = asset in ["دلار", "یورو", "تتر"]
        is_private_order = is_vip and is_special_asset or order_type == "spot"
        # آماده‌سازی متن پیام‌ها
        if asset_type == 'standard':
            if order_type == "spot":
                message_text = f"‼️ سفارش فوری {transaction_type} ثبت شد\n👤 نام: {name} {last_name}\n📞 شماره تماس: {phone}\n💰 دارایی: {asset}\n🔢 {unit}: {quantity} ({words_float(quantity)})\n💵 قیمت هر واحد: {format_number(price)} تومان"
                saved_message_text = message_text
                group_message_text = message_text
            else:
                message_text = (
                    f"📥 سفارش {transaction_type} ثبت شد\n"
                    f"💰 دارایی: {asset}\n"
                    f"🔢 {unit}: {quantity} ({words_float(quantity)})\n"
                    f"💵 قیمت هر واحد: {format_number(price)} تومان\n"
                    f"⏳ انقضا: تا {expiry_jalali}"
                )
                saved_message_text = (
                    f"📥 سفارش {transaction_type} ثبت شد\n"
                    f"👤 نام: {name} {last_name}\n"
                    f"📞 شماره تماس: {phone}\n"
                    f"💰 دارایی: {asset}\n"
                    f"🔢 {unit}: {quantity} ({words_float(quantity)})\n"
                    f"💵 قیمت هر واحد: {format_number(price)} تومان\n"
                    f"⏳ انقضا: تا {expiry_jalali}"
                )
                group_message_text = message_text
            respond_button_text = "فروشنده ام 🔴" if transaction_type == "خرید" else "خریدارم 🟢"
            respond_action = "sell" if transaction_type == "خرید" else "buy"
            message_id_increment = 2
        else:
            message_text = (
                f"🛍 سفارش {transaction_type} طلای دسته دوم ثبت شد\n"
                f"💰 {transaction_type} {asset}\n"
                f"⚖️ گرم: {quantity}\n"
                f"💵 قیمت هر واحد: {format_number(price)} تومان\n"
                f"⏳ انقضا: تا {expiry_jalali}"
            )
            if user_data[user_id].get("description"):
                message_text += f"\n📝 توضیحات سفارش گذار: {user_data[user_id]['description']}"
            saved_message_text = (
                f"🛍 سفارش {transaction_type} طلای دسته دوم ثبت شد\n"
                f"👤 نام: {name}\n"
                f"👤 نام خانوادگی: {last_name}\n"
                f"📞 شماره تماس: {phone}\n"
                f"💰 دارایی: {asset}\n"
                f"⚖️ گرم: {quantity}\n"
                f"💵 قیمت هر واحد: {format_number(price)} تومان\n"
                f"⏳ انقضا: تا {expiry_jalali}"
            )
            if user_data[user_id].get("description"):
                saved_message_text += f"\n📝 توضیحات سفارش گذار: {user_data[user_id]['description']}"
            group_message_text = message_text
            respond_button_text = "فروشنده ام 🔴" if transaction_type == "خرید" else "خریدارم 🟢"
            respond_action = "sell" if transaction_type == "خرید" else "buy"
            message_id_increment = 3 if transaction_type == "فروش" else 1  # برای خرید بدون عکس، 1
        try:
            # ذخیره اطلاعات کاربر و سفارش
            if user_data[user_id].get("is_new_user", False):
                if not save_user_to_db(name, last_name, phone, user_id):
                    await context.bot.send_message(chat_id=user_id, text="🚫 خطا در ذخیره اطلاعات کاربر. لطفاً دوباره امتحان کنید.")
                    logger.error(f"Failed to save user data for user {user_id}")
                    return
            order_id = save_pending_order(user_id, order_type=order_type)
            if not order_id:
                await context.bot.send_message(chat_id=user_id, text="🚫 خطا در ذخیره سفارش. لطفاً دوباره امتحان کنید.")
                logger.error(f"Failed to save pending order for user {user_id}")
                return
            # تعریف کیبورد برای دکمه‌ها
            respond_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(respond_button_text, url=f"https://t.me/{SECOND_BOT_USERNAME}?start={respond_action}_{order_id}")]])
            complete_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("✅ تکمیل سفارش", callback_data=f"complete_order_{order_id}")]])
            # ارسال به Saved Messages
            try:
                saved_message_id, saved_message_ids = await send_media_with_cleanup(
                    chat_id=SAVED_MESSAGES_ID,
                    photo_ids=user_data[user_id].get("photo_ids", []) if asset_type == "second_hand" and transaction_type == "فروش" else None,
                    text=saved_message_text,
                    is_saved=True,
                    context=context,
                    asset_type=asset_type,
                    complete_keyboard=complete_keyboard,
                    order_type=order_type
                )
                await asyncio.sleep(0.05)  # وقفه کوچک
                saved_button_message = await context.bot.send_message(
                    chat_id=SAVED_MESSAGES_ID,
                    text="برای تکمیل کلیک کنید 👇",
                    reply_to_message_id=saved_message_id,
                    reply_markup=complete_keyboard
                )
                saved_button_message_id = saved_button_message.message_id
            except Exception as e:
                logger.error(f"Failed to send to Saved Messages for user {user_id}: {e}")
                await context.bot.send_message(chat_id=user_id, text="🚫 خطا در ارسال به Saved Messages. لطفاً با پشتیبانی تماس بگیرید.")
                return
            if is_private_order:
                group_message_id = None
                channel_message_id = None
            else:
                # گرفتن لاک قبل از پست به گروه و کانال
                acquire_lock()
                try:
                    # ارسال به گروه
                    try:
                        group_message_id, group_message_ids = await send_media_with_cleanup(
                            chat_id=DISCUSSION_GROUP_ID,
                            photo_ids=user_data[user_id].get("photo_ids", []) if asset_type == "second_hand" and transaction_type == "فروش" else None,
                            text=group_message_text,
                            context=context,
                            asset_type=asset_type,
                            order_type=order_type
                        )
                        await asyncio.sleep(0.05)  # وقفه کوچک
                        group_button_message = await context.bot.send_message(
                            chat_id=DISCUSSION_GROUP_ID,
                            text="برای پاسخ به این سفارش کلیک کنید 👇" if asset_type == "second_hand" else "برای پاسخ به سفارش کلیک کنید:",
                            reply_to_message_id=group_message_id,
                            reply_markup=respond_keyboard
                        )
                        group_button_message_id = group_button_message.message_id
                    except Exception as e:
                        logger.error(f"Failed to send to group {DISCUSSION_GROUP_ID}: {e}")
                        await context.bot.send_message(chat_id=user_id, text="🚫 خطا در ارسال به گروه. لطفاً با پشتیبانی تماس بگیرید.")
                        return
                    # ارسال به کانال
                    try:  
                        await asyncio.sleep(0.05)  # وقفه کوچک
                        channel_message_id, channel_message_ids = await send_media_with_cleanup(
                            chat_id=CHANNEL_ID,
                            photo_ids=user_data[user_id].get("photo_ids", []) if asset_type == "second_hand" and transaction_type == "فروش" else None,
                            text=message_text,
                            context=context,
                            asset_type=asset_type,
                            order_type=order_type
                        )
                        await asyncio.sleep(0.05)  # وقفه کوچک
                        channel_button_message = await context.bot.send_message(
                            chat_id=CHANNEL_ID,
                            text="برای قیمت‌گذاری کلیک کنید 👇",
                            reply_to_message_id=channel_message_id,
                            reply_markup=respond_keyboard
                        )
                        channel_button_message_id = channel_button_message.message_id
                    except Exception as e:
                        logger.error(f"Failed to send to channel {CHANNEL_ID}: {e}")
                        await context.bot.send_message(chat_id=user_id, text="🚫 خطا در ارسال سفارش به کانال. لطفاً دوباره امتحان کنید.")
                        return
                    # افزایش آیدی پیام گروه
                    adjusted_group_message_id = group_message_id + message_id_increment
                    if asset_type == "second_hand" and transaction_type == "خرید":
                        adjusted_group_message_id += 1
                    update_pending_order_message_ids(order_id, group_message_id=adjusted_group_message_id)
                    # حذف پیام‌های ارسالی توسط ربات از گروه
                    try:
                        await asyncio.sleep(0.05)  # وقفه کوچک
                        if asset_type == "second_hand":
                            for msg_id in group_message_ids:
                                await context.bot.delete_message(chat_id=DISCUSSION_GROUP_ID, message_id=msg_id)
                            await context.bot.delete_message(chat_id=DISCUSSION_GROUP_ID, message_id=group_button_message_id)
                        else:
                            await context.bot.delete_message(chat_id=DISCUSSION_GROUP_ID, message_id=group_message_id)
                            await context.bot.delete_message(chat_id=DISCUSSION_GROUP_ID, message_id=group_button_message_id)
                        logger.info(f"Deleted group messages for order_id {order_id}: {group_message_ids}, button_message_id: {group_button_message_id}")
                    except Exception as e:
                        logger.error(f"Error deleting group messages for order_id {order_id}: {e}")
                finally:
                    release_lock()  # رها کردن لاک بعد از عملیات
                    # به‌روزرسانی دیتابیس با آیدی‌های کانال و Saved Messages
            update_pending_order_message_ids(
                order_id,
                channel_message_id=channel_message_id,
                saved_message_id=saved_message_id,
                saved_button_message_id=saved_button_message_id
            )
            # ارسال پیام به کاربر (چت خصوصی)
            try:
                await asyncio.sleep(0.05)  # وقفه کوچک
                user_message_id, user_message_ids = await send_media_with_cleanup(
                    chat_id=user_id,
                    photo_ids=user_data[user_id].get("photo_ids", []) if asset_type == "second_hand" and transaction_type == "فروش" else None,
                    text=message_text,
                    context=context,
                    asset_type=asset_type,
                    order_type=order_type
                )
                await asyncio.sleep(0.05)  # وقفه کوچک
                user_button_message = await context.bot.send_message(
                    chat_id=user_id,
                    text="برای حذف سفارش کلیک کنید 👇",
                    reply_to_message_id=user_message_id,
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("حذف سفارش ❌", callback_data=f"delete_order_{order_id}")]])
                )
                user_button_message_id = user_button_message.message_id
                # ذخیره user_message_ids به‌عنوان photo_ids برای سفارش‌های طلای دسته دوم
                photo_ids_str = ",".join(str(pid) for pid in user_message_ids) if asset_type == "second_hand" and transaction_type == "فروش" else None
                logger.info(f"Saving message IDs for order {order_id}: user_message_id={user_message_id}, user_button_message_id={user_button_message_id}, photo_ids={photo_ids_str}")
                update_pending_order_message_ids(
                    order_id,
                    user_message_id=user_message_id,
                    user_button_message_id=user_button_message_id,
                    photo_ids=photo_ids_str
                )
                if is_private_order:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text="✅ سفارش شما با موفقیت ثبت شد. لطفاً منتظر تماس ادمین باشید! ✅"
                    )
                else:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text="✅ سفارش شما با موفقیت ثبت شد و در کانال قرار گرفت! ✅"
                    )
            except Exception as e:
                logger.error(f"Error sending message to user {user_id}: {e}")
                await context.bot.send_message(
                    chat_id=user_id,
                    text="⚠️ سفارش شما ثبت شد اما خطایی در ارسال پیام تأیید به شما رخ داد. لطفاً با پشتیبانی تماس بگیرید."
                )                
            logger.info(f"Limit order placed by user {user_id}, order_id: {order_id}")
            if user_id in user_data:
                user_data[user_id]["step"] = None
        except Exception as e:
            logger.error(f"Error sending limit order for user {user_id}: {e}")
            await context.bot.send_message(chat_id=user_id, text=f"🚫 خطا در ارسال سفارش: {e}")
            
async def handle_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    logger.debug(f"Received message in chat_id={message.chat_id}, from_user={message.from_user.id if message.from_user else None}, forward_from_message_id={message.forward_from_message_id}, message_id={message.message_id}")
    
    # بررسی اینکه پیام در گروه درست باشد
    if message.chat_id != int(DISCUSSION_GROUP_ID):
        logger.debug(f"Ignoring message: chat_id={message.chat_id} does not match DISCUSSION_GROUP_ID={DISCUSSION_GROUP_ID}")
        return
    
    # بررسی اینکه پیام از تلگرام (777000) و فورواردشده باشد
    if not message.from_user or message.from_user.id != 777000 or not message.forward_from_message_id:
        logger.debug(f"Ignoring message: not from Telegram Notify (user={message.from_user.id if message.from_user else None}, forward_from_message_id={message.forward_from_message_id})")
        return
    
    channel_post_id = message.forward_from_message_id
    group_message_id = message.message_id
    logger.info(f"Detected Telegram Notify message: channel_post_id={channel_post_id}, group_message_id={group_message_id}")
    
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute("SELECT id, asset_type, transaction_type FROM pending_orders WHERE channel_message_id = %s", (channel_post_id,))
        order = cursor.fetchone()
        
        if order:
            order_id, asset_type, transaction_type = order
            cursor.execute(
                "UPDATE pending_orders SET group_message_id = %s WHERE id = %s",
                (group_message_id, order_id)
            )
            db.commit()
            logger.info(f"Updated group_message_id={group_message_id} for order_id={order_id}, channel_message_id={channel_post_id}")
            
            # افزودن دکمه «خریدارم 🟢» برای طلای دست‌دوم یا دکمه مناسب برای سفارشات معمولی
            respond_button_text = "خریدارم 🟢" if asset_type == "second_hand" else ("فروشنده ام 🔴" if transaction_type == "خرید" else "خریدارم 🟢")
            respond_action = "buy" if asset_type == "second_hand" else ("sell" if transaction_type == "خرید" else "buy")
            respond_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(respond_button_text, url=f"https://t.me/{SECOND_BOT_USERNAME}?start={respond_action}_{order_id}")]])
            await context.bot.send_message(
                chat_id=DISCUSSION_GROUP_ID,
                text="برای پاسخ به این سفارش کلیک کنید 👇" if asset_type == "second_hand" else "برای پاسخ به سفارش کلیک کنید:",
                reply_to_message_id=group_message_id,
                reply_markup=respond_keyboard
            )
        else:
            logger.warning(f"No pending order found for channel_message_id={channel_post_id}")
        db.close()
    except mysql.connector.Error as e:
        logger.error(f"Database error updating group_message_id: {e}")

async def delete_expired_orders(context: ContextTypes.DEFAULT_TYPE):
    try:
        db = mysql.connector.connect(**ORDERS_DB_CONFIG)
        cursor = db.cursor()
        cursor.execute("SELECT id, channel_message_id, saved_message_id, group_message_id, asset_type, telegram_id, user_message_id, user_button_message_id, photo_ids FROM pending_orders WHERE expiry_time <= NOW()")
        expired_orders = cursor.fetchall()
        db.close()
        for order in expired_orders:
            order_id, channel_message_id, saved_message_id, group_message_id, asset_type, telegram_id, user_message_id, user_button_message_id, photo_ids = order
            try:
                # حذف از کانال
                if channel_message_id:
                    await context.bot.delete_message(chat_id=CHANNEL_ID, message_id=channel_message_id)
                    if asset_type == "standard":
                        await context.bot.delete_message(chat_id=CHANNEL_ID, message_id=channel_message_id + 1)
                    elif asset_type == "second_hand":
                        for msg_id in range(channel_message_id, channel_message_id + 3):
                            try:
                                await context.bot.delete_message(chat_id=CHANNEL_ID, message_id=msg_id)
                            except Exception as e:
                                logger.error(f"Failed to delete channel message {msg_id}: {e}")

                # حذف از Saved Messages
                if saved_message_id:
                    await context.bot.delete_message(chat_id=SAVED_MESSAGES_ID, message_id=saved_message_id)
                    if asset_type == "standard":
                        await context.bot.delete_message(chat_id=SAVED_MESSAGES_ID, message_id=saved_message_id + 1)
                    elif asset_type == "second_hand":
                        for msg_id in range(saved_message_id, saved_message_id + 3):
                            try:
                                await context.bot.delete_message(chat_id=SAVED_MESSAGES_ID, message_id=msg_id)
                            except Exception as e:
                                logger.error(f"Failed to delete saved message {msg_id}: {e}")

                # حذف از چت خصوصی کاربر
                if telegram_id and user_message_id:
                    await context.bot.delete_message(chat_id=telegram_id, message_id=user_message_id)
                if telegram_id and user_button_message_id:
                    await context.bot.delete_message(chat_id=telegram_id, message_id=user_button_message_id)
                if asset_type == "second_hand" and photo_ids:
                    user_message_ids = [int(pid) for pid in photo_ids.split(",") if pid]
                    for msg_id in user_message_ids:
                        try:
                            await context.bot.delete_message(chat_id=telegram_id, message_id=msg_id)
                        except Exception as e:
                            logger.error(f"Failed to delete additional user message {msg_id}: {e}")
                            delete_pending_order(order_id)
                logger.info(f"Deleted expired order {order_id}")
            except Exception as e:
                logger.error(f"Error deleting expired order {order_id}: {e}")
    except mysql.connector.Error as e:
        logger.error(f"Error fetching expired orders: {e}")

async def process_description_voice(user_id, voice_text, update, context):
    logger.info(f"Processing description voice for user {user_id}: '{voice_text}'")
    reply_markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("تایید و ادامه ✅", callback_data="confirm_description_yes"),
         InlineKeyboardButton("تلاش دوباره 🔄", callback_data="retry_description_voice")],
        [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
    ])
    await context.bot.send_message(
        chat_id=user_id,
        text=voice_text,
        reply_to_message_id=update.message.message_id,
        reply_markup=reply_markup
    )
    user_data[user_id]["description_text"] = voice_text
    user_data[user_id]["step"] = "confirm_description"

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_type = update.effective_chat.type
    if chat_type != "private" or user_id not in user_data:
        logger.info(f"Ignoring message from user {user_id} in chat {chat_type}, user_data exists: {user_id in user_data}")
        return
    step = user_data[user_id]["step"]
    logger.info(f"Message received from user {user_id} in step {step}")
    if step == "wait_for_voice_second_hand":
        if update.message.voice:
            voice_file = await update.message.voice.get_file()
            voice_path = await voice_file.download_to_drive()
            ogg_path = str(voice_path)
            wav_path = ogg_path.replace(".ogg", ".wav")
            try:
                audio = AudioSegment.from_file(ogg_path, format="ogg")
                audio = audio.set_channels(1).set_frame_rate(16000).set_sample_width(2)
                audio.export(wav_path, format="wav", parameters=["-acodec", "pcm_s16le"])
                recognizer = sr.Recognizer()
                with sr.AudioFile(wav_path) as source:
                    audio = recognizer.record(source)
                    try:
                        voice_text = recognizer.recognize_google(audio, language="fa-IR")
                    except sr.UnknownValueError:
                        voice_text = "متاسفیم، ویس شما قابل تشخیص نبود."
                    except sr.RequestError as e:
                        voice_text = f"خطا در سرویس تشخیص صدا: {str(e)}"
                
                user_data[user_id]["voice_text"] = voice_text
                reply_markup = InlineKeyboardMarkup([
                    [InlineKeyboardButton("تلاش دوباره 🔄", callback_data="retry_voice"),
                     InlineKeyboardButton("تایید و ادامه ✅", callback_data="confirm_voice")],
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
                await context.bot.send_message(
                    chat_id=user_id,
                    text=voice_text,
                    reply_to_message_id=update.message.message_id,
                    reply_markup=reply_markup
                )
            except Exception as e:
                logger.error(f"Error processing voice for user {user_id}: {e}")
                await context.bot.send_message(
                    chat_id=user_id,
                    text="🚫 خطا در پردازش ویس. لطفاً ویس را دوباره ارسال کنید یا با پشتیبانی تماس بگیرید."
                )
            finally:
                for path in [ogg_path, wav_path]:
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except Exception as e:
                            logger.error(f"Failed to delete temporary file {path}: {e}")
        elif update.message.text:
            text = update.message.text
            await process_second_hand_voice_text(user_id, text, update, context)
        else:
            await update.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
    elif step == "description_input":
        if update.message.voice:
            voice_file = await update.message.voice.get_file()
            voice_path = await voice_file.download_to_drive()
            ogg_path = str(voice_path)
            wav_path = ogg_path.replace(".ogg", ".wav")
            try:
                audio = AudioSegment.from_file(ogg_path, format="ogg")
                audio = audio.set_channels(1).set_frame_rate(16000).set_sample_width(2)
                audio.export(wav_path, format="wav", parameters=["-acodec", "pcm_s16le"])
                recognizer = sr.Recognizer()
                with sr.AudioFile(wav_path) as source:
                    audio = recognizer.record(source)
                    try:
                        voice_text = recognizer.recognize_google(audio, language="fa-IR")
                    except sr.UnknownValueError:
                        voice_text = "متاسفیم، ویس شما قابل تشخیص نبود."
                    except sr.RequestError as e:
                        voice_text = f"خطا در سرویس تشخیص صدا: {str(e)}"
                
                await process_description_voice(user_id, voice_text, update, context)
            except Exception as e:
                logger.error(f"Error processing description voice for user {user_id}: {e}")
                await context.bot.send_message(
                    chat_id=user_id,
                    text="🚫 خطا در پردازش ویس توضیحات. لطفاً ویس را دوباره ارسال کنید یا با پشتیبانی تماس بگیرید."
                )
            finally:
                for path in [ogg_path, wav_path]:
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except Exception as e:
                            logger.error(f"Failed to delete temporary file {path}: {e}")
        elif update.message.text:
            text = update.message.text
            if len(text) > 200:
                await update.message.reply_text(
                    "🚫 توضیحات شما خیلی طولانی است، لطفاً کمی خلاصه‌تر توضیح دهید 🙏 (حداکثر 200 کاراکتر)",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                         InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                    ])
                )
                return
            user_data[user_id]["description"] = text
            user_data[user_id]["step"] = "confirm_order"
            gross_amount = user_data[user_id]["quantity"] * user_data[user_id]["price"]
            commission = gross_amount * COMMISSION_RATE
            payment_label = "پرداختی" if user_data[user_id]["transaction_type"] == "خرید" else "دریافتی"
            net_amount = gross_amount + commission if user_data[user_id]["transaction_type"] == "خرید" else gross_amount - commission
            full_name = f"{user_data[user_id]['name']} {user_data[user_id]['last_name']}"
            confirmation_text = (
                f"👤 خانم/آقای {full_name}\n"
                f"🛍 دارایی: {user_data[user_id]['asset']}\n"
                f"⚖️ گرم: {user_data[user_id]['quantity']}\n"
                f"💸 مقدار ناخالص {payment_label}: {format_number(gross_amount)} تومان\n"
                f"🧾 هزینه کارمزد: {format_number(commission)} تومان\n"
                f"💰 مقدار خالص {payment_label} (پس از اعمال کارمزد): {format_number(net_amount)} تومان\n"
            )
            if "description" in user_data[user_id]:
                confirmation_text += f"📝 توضیحات شما: {user_data[user_id]['description']}\n"
            confirmation_text += f"❓ آیا از ثبت سفارش مطمئن هستید؟"
            await context.bot.send_message(
                chat_id=user_id,
                text=confirmation_text,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله، تایید می کنم 👍", callback_data="confirm_order_final")],
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        else:
            await update.message.reply_text("لطفا توضیحات خود در قالب ویس یا متن بیان کنید 🙏 (لطفا توضیحتان کوتاه و حداکثر 200 کاراکتر باشد)")
    if step == "wait_for_voice_limit":
        if update.message.voice:
            voice_file = await update.message.voice.get_file()
            voice_path = await voice_file.download_to_drive()
            ogg_path = str(voice_path)
            wav_path = ogg_path.replace(".ogg", ".wav")
            try:
                audio = AudioSegment.from_file(ogg_path, format="ogg")
                audio = audio.set_channels(1).set_frame_rate(16000).set_sample_width(2)
                audio.export(wav_path, format="wav", parameters=["-acodec", "pcm_s16le"])
                recognizer = sr.Recognizer()
                with sr.AudioFile(wav_path) as source:
                    audio = recognizer.record(source)
                    try:
                        voice_text = recognizer.recognize_google(audio, language="fa-IR")
                    except sr.UnknownValueError:
                        voice_text = "متاسفیم، ویس شما قابل تشخیص نبود."
                    except sr.RequestError as e:
                        voice_text = f"خطا در سرویس تشخیص صدا: {str(e)}"
                
                user_data[user_id]["voice_text"] = voice_text
                reply_markup = InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 تلاش دوباره", callback_data="retry_voice"),
                     InlineKeyboardButton("تایید و ادامه ✅", callback_data="confirm_voice")],
                    [InlineKeyboardButton("لغو سفارش ❌", callback_data="cancel_order")]
                ])
                await context.bot.send_message(
                    chat_id=user_id,
                    text=voice_text,
                    reply_to_message_id=update.message.message_id,
                    reply_markup=reply_markup
                )
            except Exception as e:
                logger.error(f"Error processing voice for user {user_id}: {e}")
                await context.bot.send_message(
                    chat_id=user_id,
                    text="🚫 خطا در پردازش ویس. لطفاً ویس را دوباره ارسال کنید یا با پشتیبانی تماس بگیرید."
                )
            finally:
                for path in [ogg_path, wav_path]:
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except Exception as e:
                            logger.error(f"Failed to delete temporary file {path}: {e}")
        elif update.message.text:
            text = update.message.text
            await process_limit_voice_text(user_id, text, update, context)
        else:
            await update.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
    elif step == "wait_for_voice":
        if update.message.voice:
            voice_file = await update.message.voice.get_file()
            voice_path = await voice_file.download_to_drive()
            ogg_path = str(voice_path)
            wav_path = ogg_path.replace(".ogg", ".wav")
            try:
                audio = AudioSegment.from_file(ogg_path, format="ogg")
                audio = audio.set_channels(1).set_frame_rate(16000).set_sample_width(2)
                audio.export(wav_path, format="wav", parameters=["-acodec", "pcm_s16le"])
                recognizer = sr.Recognizer()
                with sr.AudioFile(wav_path) as source:
                    audio = recognizer.record(source)
                    try:
                        voice_text = recognizer.recognize_google(audio, language="fa-IR")
                    except sr.UnknownValueError:
                        voice_text = "متاسفیم، ویس شما قابل تشخیص نبود."
                    except sr.RequestError as e:
                        voice_text = f"خطا در سرویس تشخیص صدا: {str(e)}"
                
                user_data[user_id]["voice_text"] = voice_text
                reply_markup = InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 تلاش دوباره", callback_data="retry_voice"),
                     InlineKeyboardButton("تایید و ادامه ✅", callback_data="confirm_voice")],
                    [InlineKeyboardButton("لغو سفارش ❌", callback_data="cancel_order")]
                ])
                await context.bot.send_message(
                    chat_id=user_id,
                    text=voice_text,
                    reply_to_message_id=update.message.message_id,
                    reply_markup=reply_markup
                )
            except Exception as e:
                logger.error(f"Error processing voice for user {user_id}: {e}")
                await context.bot.send_message(
                    chat_id=user_id,
                    text="🚫 خطا در پردازش ویس. لطفاً ویس را دوباره ارسال کنید یا با پشتیبانی تماس بگیرید."
                )
            finally:
                for path in [ogg_path, wav_path]:
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except Exception as e:
                            logger.error(f"Failed to delete temporary file {path}: {e}")
        elif update.message.text:
            text = update.message.text
            await process_spot_voice_text(user_id, text, update, context)
        else:
            await update.message.reply_text("لطفا مشخصات سفارش خود را متناسب با فرمت آموزشی از طریق ویس یا تایپ کردن ارسال کنید: 🙏")
    elif step == "name":
        text = update.message.text
        if not re.match(r"^[\u0600-\u06FF\s]+$", text):
            await update.message.reply_text(
                "🚫 لطفاً نام را به زبان فارسی وارد کنید:",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]])
            )
            return
        user_data[user_id]["name"] = text
        user_data[user_id]["step"] = "last_name"
        await update.message.reply_text(
            "لطفاً نام خانوادگی خود را وارد کنید (لطفاً به زبان فارسی بنویسید):",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order"),
                 InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question")]
            ])
        )
    elif step == "last_name":
        text = update.message.text
        if not re.match(r"^[\u0600-\u06FF\s]+$", text):
            await update.message.reply_text(
                "🚫 لطفاً نام خانوادگی را به زبان فارسی وارد کنید:",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order"),
                     InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question")]
                ])
            )
            return
        user_data[user_id]["last_name"] = text
        user_data[user_id]["step"] = "phone"
        await update.message.reply_text(
            "لطفاً شماره تماس خود را وارد کنید (لطفاً اعداد را فقط به انگلیسی وارد کنید):",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order"),
                 InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question")]
            ])
        )
    elif step == "phone":
        text = update.message.text
        if not re.match(r"^\+?\d{10,12}$", text):
            await update.message.reply_text(
                "🚫 شماره تماس معتبر نیست. لطفاً دوباره وارد کنید (لطفاً اعداد را فقط به انگلیسی وارد کنید):",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order"),
                     InlineKeyboardButton("⬅️ سوال قبلی", callback_data="previous_question")]
                ])
            )
            return
        user_data[user_id]["phone"] = text
        user_data[user_id]["step"] = "confirm_user_info"
        await update.message.reply_text(
            f"👤 خانم/آقای {user_data[user_id]['name']} {user_data[user_id]['last_name']} با شماره تماس {text}، آیا تأیید می‌کنید؟",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("بله 👍", callback_data="confirm_user_info_yes"),
                 InlineKeyboardButton("خیر 👎", callback_data="confirm_user_info_no")],
                [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order"),
                 InlineKeyboardButton("⬅️ سوال قبلی", callback_data="previous_question")]
            ])
        )
    elif step == "upload_first_photo":
        if update.message.photo:
            photos = update.message.photo
            logger.info(f"Received photo for user {user_id} in upload_first_photo, file_id: {photos[-1].file_id}")
            user_data[user_id]["photo_ids"] = [photos[-1].file_id]
            user_data[user_id]["step"] = "confirm_first_photo"
            await context.bot.send_message(
                chat_id=user_id,
                text="آیا از عکس ارسالی خود مطمئن هستید؟",
                reply_to_message_id=update.message.message_id,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="confirm_photo_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="confirm_photo_no")],
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        else:
            logger.info(f"No photo received for user {user_id} in upload_first_photo")
            await update.message.reply_text(
                "لطفا اولین عکس از دارایی خود را ارسال کنید (این عکس توسط اعضای گروه قابل مشاهده است.)",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"),
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
    elif step == "upload_second_photo":
        if update.message.photo:
            photos = update.message.photo
            logger.info(f"Received photo for user {user_id} in upload_second_photo, file_id: {photos[-1].file_id}")
            user_data[user_id]["photo_ids"].append(photos[-1].file_id)
            user_data[user_id]["step"] = "confirm_second_photo"
            await context.bot.send_message(
                chat_id=user_id,
                text="آیا از عکس ارسالی دوم خود مطمئن هستید؟",
                reply_to_message_id=update.message.message_id,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("بله 👍", callback_data="confirm_photo_yes"),
                     InlineKeyboardButton("خیر 👎", callback_data="confirm_photo_no")],
                    [InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
        else:
            logger.info(f"No photo received for user {user_id} in upload_second_photo")
            await update.message.reply_text(
                "لطفا عکس دوم از دارایی خود را از زاویه دیگر ارسال کنید (این عکس توسط اعضای گروه قابل مشاهده است.)",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("سوال قبلی ⬅️", callback_data="previous_question"), 
                     InlineKeyboardButton("لغو سفارش 🚫", callback_data="cancel_order")]
                ])
            )
    elif step == "enter_vip_telegram_id":
        text = update.message.text.strip()
        if not re.match(r"^\d+$", text):
            await update.message.reply_text(
                "🚫 لطفاً یک telegram_id معتبر (فقط عدد) وارد کنید:",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🚫 لغو", callback_data="cancel_vip_registration")]])
            )
            return
        vip_telegram_id = text
        user_info = get_user_from_db(vip_telegram_id)
        if not user_info:
            await update.message.reply_text(f"🚫 کاربری با telegram_id {vip_telegram_id} در جدول users یافت نشد.")
            return
        if update_user_is_vip(vip_telegram_id, 'yes'):
            await update.message.reply_text(f"✅ کاربر با telegram_id {vip_telegram_id} به VIP ارتقا یافت.")
        else:
            await update.message.reply_text(f"🚫 خطا در ارتقا کاربر با telegram_id {vip_telegram_id}.")
        if user_id in user_data:
            del user_data[user_id]
            
def main():
    try:
        logger.info("Bot is running...")
        app = Application.builder().token(TOKEN).build()
        app.add_handler(CommandHandler("start", start))  # اضافه کردن handler برای /start
        app.add_handler(CommandHandler("prices", prices))
        app.add_handler(CommandHandler("spot", spot))
        app.add_handler(CommandHandler("limit", limit))
        app.add_handler(CommandHandler("secondhand", secondhand))
        app.add_handler(CommandHandler("addvip", addvip))
        app.add_handler(CallbackQueryHandler(handle_button))
        app.job_queue.run_repeating(delete_expired_orders, interval=60, first=10)
        app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, handle_message))
        logger.info("Bot is launched successfully. Start polling...")
        app.run_polling(timeout=120)
    except Exception as e:
        logger.error(f"Error in launching bot: {e}", exc_info=True)        
if __name__ == "__main__":
    main()