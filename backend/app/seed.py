"""Load the official dataset into Postgres. Idempotent: rows are upserted by their stable ids.

    python -m app.seed [--data-dir PATH]
"""
import argparse
import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import Dish, Restaurant

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "twiggy_genie_v1"
VEG_TYPES = {"veg", "egg", "nonveg"}


@dataclass
class SeedReport:
    restaurants_loaded: int = 0
    dishes_loaded: int = 0
    closed_restaurants: int = 0
    duplicate_dish_names: int = 0  # extra dishes sharing (restaurant, name) with an earlier one
    missing_diet_info: int = 0
    missing_allergen_info: int = 0
    rejected: list[dict] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            f"restaurants loaded:      {self.restaurants_loaded}",
            f"dishes loaded:           {self.dishes_loaded}",
            f"closed restaurants:      {self.closed_restaurants}",
            f"duplicate dish names:    {self.duplicate_dish_names}",
            f"missing diet info:       {self.missing_diet_info}",
            f"missing allergen info:   {self.missing_allergen_info}",
            f"rejected records:        {len(self.rejected)}",
        ]
        lines += [f"  - {r['kind']} {r.get('id')}: {r['reason']}" for r in self.rejected]
        return "\n".join(lines)


def rupees_to_paise(value) -> int:
    paise = Decimal(str(value)) * 100
    if paise != paise.to_integral_value() or paise <= 0:
        raise ValueError(f"price {value!r} is not a positive amount in whole paise")
    return int(paise)


def _require(record: dict, keys: list[str]) -> None:
    missing = [k for k in keys if record.get(k) in (None, "")]
    if missing:
        raise ValueError(f"missing required field(s): {', '.join(missing)}")


def _restaurant(rec: dict) -> Restaurant:
    _require(rec, ["id", "name", "city", "cuisine", "lat", "lng", "rating"])
    if not isinstance(rec.get("is_open"), bool):
        raise ValueError("is_open must be a boolean")
    return Restaurant(
        id=rec["id"], name=rec["name"], city=rec["city"], cuisine=rec["cuisine"],
        description=str(rec.get("description") or ""),  # kept verbatim as inert text
        lat=float(rec["lat"]), lng=float(rec["lng"]), rating=float(rec["rating"]),
        open_hours=str(rec.get("open_hours") or ""), is_open=rec["is_open"],
        price_band=int(rec.get("price_band") or 2),
    )


def _dish(rec: dict) -> Dish:
    _require(rec, ["id", "restaurant_id", "name", "price", "prep_minutes"])
    veg_type = rec.get("veg_type")
    allergens = rec.get("allergens")
    if allergens is not None and not isinstance(allergens, list):
        raise ValueError("allergens must be a list")
    return Dish(
        id=rec["id"], restaurant_id=rec["restaurant_id"], name=rec["name"],
        veg_type=veg_type if veg_type in VEG_TYPES else None,
        jain_friendly=rec["jain_friendly"] if isinstance(rec.get("jain_friendly"), bool) else None,
        spice_level=int(rec.get("spice_level") or 0),
        allergens=None if allergens is None else [str(a).strip().lower() for a in allergens],
        price_paise=rupees_to_paise(rec["price"]),
        prep_minutes=int(rec["prep_minutes"]), rating=float(rec.get("rating") or 0),
    )


def seed(session: Session, data_dir: Path = DEFAULT_DATA_DIR) -> SeedReport:
    report = SeedReport()
    restaurants_raw = json.loads((data_dir / "restaurants.json").read_text())
    dishes_raw = json.loads((data_dir / "dishes.json").read_text())

    restaurant_ids: set[str] = set()
    for rec in restaurants_raw:
        try:
            row = _restaurant(rec)
        except (ValueError, TypeError, InvalidOperation) as exc:
            report.rejected.append({"kind": "restaurant", "id": rec.get("id"), "reason": str(exc)})
            continue
        session.merge(row)
        restaurant_ids.add(row.id)
        report.restaurants_loaded += 1
        report.closed_restaurants += 0 if row.is_open else 1
    session.flush()

    names: Counter = Counter()
    for rec in dishes_raw:
        try:
            row = _dish(rec)
            if row.restaurant_id not in restaurant_ids:
                raise ValueError(f"unknown restaurant {row.restaurant_id}")
        except (ValueError, TypeError, InvalidOperation) as exc:
            report.rejected.append({"kind": "dish", "id": rec.get("id"), "reason": str(exc)})
            continue
        session.merge(row)
        report.dishes_loaded += 1
        report.missing_diet_info += row.veg_type is None
        report.missing_allergen_info += row.allergens is None
        key = (row.restaurant_id, row.name)
        names[key] += 1
        report.duplicate_dish_names += names[key] > 1
    session.commit()
    return report


def already_seeded(session: Session, data_dir: Path = DEFAULT_DATA_DIR) -> bool:
    """True when the database holds at least as many restaurants and dishes as the dataset: two COUNT queries instead of ~3,100
    merge round trips, which over the internet to a hosted Postgres can take longer than a platform's start-up deadline."""
    want_r = len(json.loads((data_dir / "restaurants.json").read_text()))
    want_d = len(json.loads((data_dir / "dishes.json").read_text()))
    have_r = session.scalar(select(func.count()).select_from(Restaurant))
    have_d = session.scalar(select(func.count()).select_from(Dish))
    return have_r >= want_r and have_d >= want_d


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--if-missing", action="store_true", help="skip when the database already holds the whole dataset")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if settings.app_env != "production":
        init_db()  # production schemas come from `python -m app.migrate upgrade`
    with SessionLocal() as session:
        if args.if_missing and already_seeded(session, args.data_dir):
            print("dataset already present; seed skipped")
            return
        print(seed(session, args.data_dir).summary())


if __name__ == "__main__":
    main()
