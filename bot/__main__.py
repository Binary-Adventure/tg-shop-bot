import argparse
import asyncio

from bot.db.demo import PRESETS
from bot.main import run

parser = argparse.ArgumentParser(prog="python -m bot", description="Shop order bot")
parser.add_argument(
    "--demo",
    nargs="?",
    const="pizza",
    choices=sorted(PRESETS),
    help="seed a demo catalogue before polling: pizza (default) or shop",
)
args = parser.parse_args()

asyncio.run(run(demo=args.demo))
