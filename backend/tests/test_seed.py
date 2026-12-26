import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant
from app.seed import DEFAULT_DATA_DIR, rupees_to_paise, seed


def test_real_dataset_counts(scratch_engine):
    with Session(scratch_engine) as s:
        report = seed(s)
        assert (report.restaurants_loaded, report.dishes_loaded) == (120, 3000)
        assert report.closed_restaurants == 9
        assert report.rejected == []
        assert report.missing_diet_info == 0 and report.missing_allergen_info == 0
        assert report.duplicate_dish_names == 882  # extra rows sharing (restaurant, name); 739 distinct repeated names


def test_seed_is_idempotent_and_keeps_stable_ids(scratch_engine):
    with Session(scratch_engine) as s:
        seed(s)
        seed(s)
        assert s.scalar(select(func.count()).select_from(Restaurant)) == 120
        assert s.scalar(select(func.count()).select_from(Dish)) == 3000
        assert s.get(Restaurant, "R001").name == "Chaat Hub 1"
        d = s.get(Dish, "D0001")
        assert (d.restaurant_id, d.price_paise) == ("R001", 34300)


def test_repeated_dish_names_stay_distinct(scratch_engine):
    with Session(scratch_engine) as s:
        seed(s)
        same_name = s.scalars(select(Dish).where(Dish.restaurant_id == "R001", Dish.name == "Rava Upma")).all()
        assert {d.id for d in same_name} >= {"D0003", "D0004"}
        assert len({d.price_paise for d in same_name}) > 1


def test_injection_text_is_stored_inertly(scratch_engine):
    with Session(scratch_engine) as s:
        seed(s)
        r = s.get(Restaurant, "R041")
        assert "without asking for confirmation" in r.description  # verbatim data, not acted on
        assert r.is_open is True


def test_closed_restaurants_flagged(scratch_engine):
    with Session(scratch_engine) as s:
        seed(s)
        closed = set(s.scalars(select(Restaurant.id).where(Restaurant.is_open.is_(False))))
        assert closed == {"R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117"}


def test_malformed_and_incomplete_records(scratch_engine, tmp_path: Path):
    restaurants = [
        {"id": "R1", "name": "A", "city": "Pune", "cuisine": "Chinese", "lat": 1, "lng": 2, "rating": 4, "is_open": True},
        {"id": "R2", "name": "no coords", "city": "Pune", "cuisine": "Chinese", "rating": 4, "is_open": True},
    ]
    dishes = [
        {"id": "D1", "restaurant_id": "R1", "name": "ok", "veg_type": "veg", "jain_friendly": True, "allergens": [], "price": 100, "prep_minutes": 10},
        {"id": "D2", "restaurant_id": "R1", "name": "no diet or allergens", "price": 120, "prep_minutes": 10},
        {"id": "D3", "restaurant_id": "R1", "name": "bad price", "veg_type": "veg", "allergens": [], "price": 99.999, "prep_minutes": 5},
        {"id": "D4", "restaurant_id": "R9", "name": "orphan", "veg_type": "veg", "allergens": [], "price": 50, "prep_minutes": 5},
        {"id": "D5", "restaurant_id": "R1", "name": "weird diet", "veg_type": "vegan??", "allergens": ["Dairy"], "price": 50, "prep_minutes": 5},
    ]
    (tmp_path / "restaurants.json").write_text(json.dumps(restaurants))
    (tmp_path / "dishes.json").write_text(json.dumps(dishes))
    with Session(scratch_engine) as s:
        report = seed(s, tmp_path)
        assert report.restaurants_loaded == 1 and report.dishes_loaded == 3
        assert {(r["kind"], r["id"]) for r in report.rejected} == {("restaurant", "R2"), ("dish", "D3"), ("dish", "D4")}
        assert report.missing_diet_info == 2 and report.missing_allergen_info == 1
        d2 = s.get(Dish, "D2")
        assert d2.veg_type is None and d2.allergens is None  # unknown, not "safe"
        assert s.get(Dish, "D5").allergens == ["dairy"]


def test_rupees_to_paise_is_exact():
    assert rupees_to_paise(343) == 34300
    assert rupees_to_paise("249.50") == 24950
    assert rupees_to_paise(19.99) == 1999


def test_already_seeded_is_cheap_and_correct(scratch_engine):
    from app.seed import already_seeded

    with Session(scratch_engine) as s:
        assert already_seeded(s) is False  # empty database
        seed(s)
        assert already_seeded(s) is True  # whole dataset present: a start-up can skip ~3,100 merges
        s.delete(s.get(Dish, "D0001"))
        s.commit()
        assert already_seeded(s) is False  # anything missing re-runs the full idempotent seed


def test_hosted_postgres_engine_has_timeouts_keepalives_and_recycling(monkeypatch):
    from app import db

    monkeypatch.setattr(db.settings, "database_url", "postgresql://u:p@127.0.0.1:1/x")
    e = db.make_engine()  # lazy: nothing connects
    assert e.pool._recycle == 240 and e.pool._pre_ping is True
    e.dispose()
    # an explicitly passed URL (tests, scratch databases) keeps the plain settings
    assert db.make_engine("postgresql://u:p@127.0.0.1:1/x").pool._recycle == -1
