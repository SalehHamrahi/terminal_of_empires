"""Player-facing translations for Terminal of Empires.

Identifiers, bot names, action names, and the bot communication protocol stay
in English. Only messages intended for people are translated here.
"""

MESSAGES = {
    "en": {
        "bot_timeout": "timeout, did not return an action in {seconds} seconds",
        "bot_module_missing": "Could not import bot module named {bot_type}.",
        "bot_module_hint": "Are you sure there's a bots/{bot_type}.py file and it's a valid python module?",
        "bot_class_missing": "Could not find BotLogic class in bot module named {bot_type}.",
        "bot_class_hint": "Are you sure there's a BotLogic class defined in bots/{bot_type}.py?",
        "action_format_invalid": "{action} does not follow the action format, (action_type, position)",
        "unknown_action": "unknown action type {action_type}",
        "harvest_produced": "harvest produced {amount} resources",
        "position_outside_map": "can't conquer a position that isn't on the map {position}",
        "already_owned": "can't conquer terrain that is already yours",
        "not_adjacent": "can't conquer terrain that isn't adjacent to your empire",
        "not_enough_to_conquer": "not enough resources to conquer {target}, costs {cost}",
        "conquered": "conquered {target} from {enemy} spending {cost} resources",
        "not_enough_to_build": "not enough resources to build {structure}, costs {cost}",
        "position_outside_build": "can't conquer a position that isn't on the map {position}",
        "not_owned_for_build": "can't build structures on terrain that you don't own",
        "castle_limit": "can't build more castles, you need more tiles (you have {castles} castles and {tiles} tiles)",
        "built": "built {structure} spending {cost} resources",
        "playing_game": "Playing game {number} of {total}...",
        "invalid_player": "Invalid player info: {player}. Should be name:bot_type",
        "bot_banned": "Bot {bot_type} is banned for being dangerous. You can override this with --ignore-bans.",
        "game_ended": "Game {number} ended in {turns} turns!",
        "winners": "Winners:",
        "final_scoreboard": "Final scoreboard of {total} games:",
        "score": "{player}: {score}",
    },
    "fa": {
        "bot_timeout": "ربات در مهلت {seconds} ثانیه‌ای هیچ عملیاتی برنگرداند.",
        "bot_module_missing": "ماژول ربات با نام {bot_type} بارگذاری نشد.",
        "bot_module_hint": "بررسی کنید فایل bots/{bot_type}.py وجود داشته باشد و یک ماژول معتبر پایتون باشد.",
        "bot_class_missing": "کلاس BotLogic در ماژول ربات {bot_type} پیدا نشد.",
        "bot_class_hint": "بررسی کنید کلاس BotLogic در فایل bots/{bot_type}.py تعریف شده باشد.",
        "action_format_invalid": "قالب عملیات {action} معتبر نیست؛ قالب موردنیاز (action_type, position) است.",
        "unknown_action": "نوع عملیات ناشناخته است: {action_type}",
        "harvest_produced": "عملیات برداشت، {amount} واحد منابع تولید کرد.",
        "position_outside_map": "موقعیت {position} خارج از نقشه است و قابل تصرف نیست.",
        "already_owned": "این زمین از قبل در مالکیت شماست.",
        "not_adjacent": "این زمین به قلمرو شما مجاور نیست و نمی‌توانید آن را تصرف کنید.",
        "not_enough_to_conquer": "برای تصرف {target} منابع کافی ندارید؛ هزینه: {cost}.",
        "conquered": "{target} از {enemy} با پرداخت {cost} واحد منابع تصرف شد.",
        "not_enough_to_build": "برای ساخت {structure} منابع کافی ندارید؛ هزینه: {cost}.",
        "position_outside_build": "موقعیت {position} خارج از نقشه است.",
        "not_owned_for_build": "ساخت‌وساز فقط روی زمین‌های تحت مالکیت خودتان امکان‌پذیر است.",
        "castle_limit": "برای ساخت قلعهٔ بیشتر به زمین بیشتری نیاز دارید (قلعه‌ها: {castles}، زمین‌ها: {tiles}).",
        "built": "ساختمان {structure} با پرداخت {cost} واحد منابع ساخته شد.",
        "playing_game": "در حال اجرای مسابقهٔ {number} از {total}...",
        "invalid_player": "مشخصات بازیکن نامعتبر است: {player}؛ قالب صحیح name:bot_type است.",
        "bot_banned": "ربات {bot_type} به دلیل کد خطرناک مسدود شده است. برای نادیده‌گرفتن محدودیت از --ignore-bans استفاده کنید.",
        "game_ended": "مسابقهٔ {number} پس از {turns} نوبت پایان یافت!",
        "winners": "برندگان:",
        "final_scoreboard": "جدول امتیازات نهایی پس از {total} مسابقه:",
        "score": "{player}: {score}",
    },
}

STRUCTURE_NAMES = {
    "en": {"land": "land", "farm": "farm", "fort": "fort", "castle": "castle", "neutral": "neutral"},
    "fa": {"land": "زمین", "farm": "مزرعه", "fort": "دژ", "castle": "قلعه", "neutral": "بی‌طرف"},
}


def tr(language: str, key: str, **values) -> str:
    """Translate a player-facing message; fall back to English for unknown keys."""
    language = language if language in MESSAGES else "en"
    template = MESSAGES[language].get(key, MESSAGES["en"].get(key, key))
    return template.format(**values)


def structure_name(language: str, value: str) -> str:
    language = language if language in STRUCTURE_NAMES else "en"
    return STRUCTURE_NAMES[language].get(value, value)


def conquer_target(language: str, structure: str, protection: str | None = None) -> str:
    """Format the target descriptor while retaining the original English wording."""
    name = structure_name(language, structure)
    if language != "fa":
        return f"{protection} {name}" if protection else name
    if protection == "defended":
        return f"{name} دارای دفاع"
    if protection == "unprotected":
        return f"{name} بدون دفاع"
    return name
