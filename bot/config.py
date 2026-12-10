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
    min_order_kop: int = 0
    delivery_fee_kop: int = 0
    pickup_enabled: bool = True


def parse_admin_ids(raw: str) -> frozenset[int]:
    return frozenset(int(part) for part in raw.replace(" ", "").split(",") if part)


def parse_kopecks(raw: str) -> int:
    """'700' and '700.50' from the environment both mean rubles; anything broken becomes 0."""
    try:
        rub, _, kop = raw.strip().replace(",", ".").partition(".")
        if len(kop) > 2:
            return 0
        return max(0, int(rub or 0) * 100 + int((kop or "0").ljust(2, "0")))
    except ValueError:
        return 0


def load_config() -> Config:
    return Config(
        bot_token=getenv("BOT_TOKEN", ""),
        admin_ids=parse_admin_ids(getenv("ADMIN_IDS", "")),
        db_path=Path(getenv("DB_PATH", "data/shop.db")),
        shop_name=getenv("SHOP_NAME", "Магазин"),
        tz=getenv("TZ", "Europe/Moscow"),
        min_order_kop=parse_kopecks(getenv("MIN_ORDER_KOP", "0")),
        delivery_fee_kop=parse_kopecks(getenv("DELIVERY_FEE_KOP", "0")),
        pickup_enabled=getenv("PICKUP_ENABLED", "1").strip() not in ("0", "false", "no"),
    )
