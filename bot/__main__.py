import argparse
import asyncio

from bot.main import run

parser = argparse.ArgumentParser(prog="python -m bot", description="Shop order bot")
parser.add_argument(
    "--demo",
    action="store_true",
    help="seed the demo catalogue before polling",
)
args = parser.parse_args()

asyncio.run(run(demo=args.demo))
