import sys
from collections import defaultdict

import click

from i18n import tr
from game import ToE
from ui import ToEUI

PERSIAN_HELP = """راهنمای Terminal of Empires

نحوهٔ اجرا:
  python toe.py --lang fa --players "saleh:aggressive,enemy:defensive"

گزینه‌ها:
  --width INTEGER        پهنای نقشه (پیش‌فرض: ۴۰)
  --height INTEGER       ارتفاع نقشه (پیش‌فرض: ۲۰)
  --players TEXT         بازیکنان با قالب name:bot_type و جداسازی با ویرگول
                         نمونه: saleh:aggressive,enemy:defensive
  --no-ui                اجرای بازی بدون رابط نمایشی
  --graphics             نمایش نقشه نویسه‌ای استراتژی داخل ترمینال (بدون پنجره جداگانه)
  --ui-turn-delay FLOAT  مکث بین نمایش نوبت‌ها بر حسب ثانیه (پیش‌فرض: ۰٫۲)
  --turn-timeout FLOAT   حداکثر زمان فکرکردن هر ربات بر حسب ثانیه (پیش‌فرض: ۰٫۵)
  --log-path PATH        مسیر فایل گزارش بازی (پیش‌فرض: ./toe.log)
  --max-turns INTEGER    حداکثر تعداد نوبت‌ها
  --debug                نمایش خطای کامل ربات و توقف هنگام بروز خطا
  --repeat INTEGER       تعداد دفعات تکرار مسابقه (پیش‌فرض: ۱)
  --ignore-bans          نادیده‌گرفتن فهرست ربات‌های مسدودشده
  --lang [en|fa]         زبان رابط و پیام‌ها (پیش‌فرض: en)
  --help-fa              نمایش همین راهنمای فارسی
  --help                 نمایش راهنمای انگلیسی Click

ربات‌های نمونه:
  aggressive, defensive, pacifist, passive, super_random

نکته: نام عملیات‌ها، نام ماژول‌ها و API مورد استفادهٔ ربات‌ها انگلیسی باقی می‌ماند.
"""


BANNED_BOTS = {"orden66"}


@click.command()
@click.option("--width", type=int, default=40, help="The width of the map.")
@click.option("--height", type=int, default=20, help="The height of the map.")
@click.option("--players", type=str, help="Players, specified as a comma separated list of player_name:bot_type (or optionally with the initial position as player_name:bot_type:x.y) .")
@click.option("--no-ui", is_flag=True, help="Don't show the ui, just run the game until the end and inform the winner.")
@click.option("--graphics", is_flag=True, help="Use the classic character-map strategy interface inside this terminal (no GUI window).")
@click.option("--ui-turn-delay", type=float, default=0.2, help="Seconds to wait between turns when showing the ui.")
@click.option("--turn-timeout", type=float, default=0.5, help="Maximum seconds a player can take to think its turn.")
@click.option("--log-path", type=click.Path(), default="./toe.log", help="Path for the log file of the game.")
@click.option("--max-turns", type=int, default=None, help="Maximum number of turns to play (no limit if not specified).")
@click.option("--debug", is_flag=True, help="In debug mode, any errors in the bot will stop the game and the traceback will be shown.")
@click.option("--repeat", type=int, default=1, help="Repeat the game N times and return stats about winners of the games.")
@click.option("--ignore-bans", is_flag=True, help="Ignore bots banned for being dangerous code.")
@click.option("--lang", type=click.Choice(["en", "fa"], case_sensitive=False), default="en", show_default=True, help="UI language: en or fa.")
@click.option("--help-fa", is_flag=True, help="نمایش راهنمای فارسی و خروج.")
def main(width, height, players, no_ui, graphics, ui_turn_delay, log_path, turn_timeout, max_turns, debug, repeat, ignore_bans, lang, help_fa):
    """
    Run a game of Terminal of Empires.

    Optionally, repeat the game N times and return stats about winners of the games.
    """
    if help_fa:
        click.echo(PERSIAN_HELP)
        return
    if graphics and no_ui:
        raise click.UsageError("--graphics cannot be combined with --no-ui")

    scoreboard = defaultdict(int)
    for game_number in range(repeat):
        if no_ui:
            print(tr(lang, "playing_game", number=game_number + 1, total=repeat))
            ui = None
        else:
            if graphics:
                try:
                    from terminal_pixel_ui import TerminalPixelUI
                except (ImportError, RuntimeError) as exc:
                    raise click.ClickException(
                        "Graphical dependencies are missing. Run: "
                        "python -m pip install -r requirements-graphics.txt"
                    ) from exc
                ui = TerminalPixelUI(ui_turn_delay, language=lang)
            else:
                ui = ToEUI(ui_turn_delay, language=lang)

        toe = ToE(width, height, ui=ui, log_path=log_path, turn_timeout=turn_timeout, debug=debug, language=lang)

        for player_info in players.split(","):
            try:
                parts = player_info.split(":")
                if len(parts) == 2:
                    name, bot_type = player_info.split(":")
                    castle_position = None
                elif len(parts) == 3:
                    name, bot_type, position = player_info.split(":")
                    x, y = position.split(".")
                    castle_position = (int(x), int(y))
                else:
                    raise ValueError()

                bot_type = bot_type.lower()
            except ValueError:
                print(tr(lang, "invalid_player", player=player_info))
                sys.exit(1)

            if bot_type in BANNED_BOTS and not ignore_bans:
                print(tr(lang, "bot_banned", bot_type=bot_type))
                sys.exit(1)

            toe.add_player(name, bot_type, castle_position=castle_position)

        if ui:
            with ui.show():
                result = toe.play(max_turns=max_turns)
        else:
            result = toe.play(max_turns=max_turns)

        if result:
            winners, turns_played = result
            print(tr(lang, "game_ended", number=game_number + 1, turns=turns_played))
            print(tr(lang, "winners"), ",".join(player.name for player in winners))
            score = 1 / len(winners)
            for winner in winners:
                scoreboard[winner.name] += score
            print()

    if repeat > 1:
        print(tr(lang, "final_scoreboard", total=repeat))
        for player, score in sorted(scoreboard.items(), key=lambda x: x[1], reverse=True):
            print(tr(lang, "score", player=player, score=score))


if __name__ == '__main__':
    main()
