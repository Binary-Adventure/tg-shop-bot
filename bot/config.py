from dataclasses import dataclass
from os import getenv
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: frozenset[int]
    db_path: Path
    shop_name: str
    tz: str


def parse_admin_ids(raw: str) -> frozenset[int]:
    return frozenset(int(part) for part in raw.replace(" ", "").split(",") if part)


def load_config() -> Config:
    return Config(
        bot_token=getenv("BOT_TOKEN", ""),
        admin_ids=parse_admin_ids(getenv("ADMIN_IDS", "")),
        db_path=Path(getenv("DB_PATH", "data/shop.db")),
        shop_name=getenv("SHOP_NAME", "Магазин"),
        tz=getenv("TZ", "Europe/Moscow"),
    )
