"""نقطة تشغيل البرنامج."""
import argparse
import logging
import os
import sys
import time

from . import __version__
from . import config as cfgmod
from .actions import Actions
from .router import Router
from .runner import BotRunner
from .telegram_api import Telegram


def setup_logging():
    path = os.path.join(cfgmod.logs_dir(), "app.log")
    logging.basicConfig(
        filename=path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )
    return path


def headless(config):
    setup_logging()
    telegram = Telegram(config["bot_token"])
    actions = Actions(scripts_path=cfgmod.scripts_dir(), log=print, config=config)
    router = Router(config, telegram, actions, log=print)
    runner = BotRunner(telegram, router, log=print)
    runner.start()
    try:
        while runner.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        runner.stop()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="LaptopControl")
    parser.add_argument("--selftest", action="store_true", help="فحص ذاتي بدون شبكة")
    parser.add_argument("--headless", action="store_true", help="تشغيل بدون واجهة")
    parser.add_argument("--ui-shot", help="حفظ صورة من الواجهة والخروج")
    parser.add_argument("--config", help="مسار ملف إعدادات بديل")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)

    if args.version:
        print(__version__)
        return 0
    if args.selftest:
        from . import selftest

        return selftest.run()

    config = cfgmod.Config.load(args.config)
    if args.headless:
        return headless(config)

    from .gui import run_gui

    run_gui(config, shot_path=args.ui_shot)
    return 0


if __name__ == "__main__":
    sys.exit(main())
