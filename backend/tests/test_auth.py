from sqlalchemy import select

from app.models import AuthToken, User

from helpers import new_user

SIGNUP = {"email": "Asha@Example.com", "password": "correct horse", "diet": "veg", "allergens": ["peanut"],
          "city": "Pune", "budget": 400, "name": "Asha", "address_text": "12 MG Road"}


def test_signup_login_profile_roundtrip(client):
    res = client.post("/api/auth/signup", json=SIGNUP)
    assert res.status_code == 201
    me = client.get("/api/me", headers={"Authorization": f"Bearer {res.json()['token']}"}).json()
    assert (me["email"], me["diet"], me["allergens"], me["city"], me["budget_paise"]) == ("asha@example.com", "veg", ["peanut"], "Pune", 40000)
    assert me["address_text"] == "12 MG Road"

    login = client.post("/api/auth/login", json={"email": "ASHA@example.com", "password": "correct horse"})
    assert login.status_code == 200
    assert client.get("/api/me", headers={"Authorization": f"Bearer {login.json()['token']}"}).status_code == 200


def test_login_rejects_bad_credentials_with_one_error(client):
    client.post("/api/auth/signup", json=SIGNUP)
    wrong_pw = client.post("/api/auth/login", json={"email": SIGNUP["email"], "password": "nope nope nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "whatever1"})
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json() == unknown.json()
    assert wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_duplicate_email_and_weak_password(client):
    assert client.post("/api/auth/signup", json=SIGNUP).status_code == 201
    dup = client.post("/api/auth/signup", json=SIGNUP)
    assert (dup.status_code, dup.json()["error"]["code"]) == (409, "EMAIL_TAKEN")
    short = client.post("/api/auth/signup", json={**SIGNUP, "email": "b@example.com", "password": "short"})
    assert short.status_code == 422 and short.json()["error"]["code"] == "VALIDATION_ERROR"


def test_missing_and_invalid_bearer_rejected(client):
    for path in ("/api/me", "/api/cart", "/api/orders", "/api/restaurants", "/api/dishes"):
        res = client.get(path)
        assert (res.status_code, res.json()["error"]["code"]) == (401, "MISSING_CREDENTIALS"), path
        bad = client.get(path, headers={"Authorization": "Bearer tg_not-a-real-token"})
        assert (bad.status_code, bad.json()["error"]["code"]) == (401, "INVALID_TOKEN"), path
    assert client.post("/api/orders/preview").status_code == 401


def test_eval_token_creates_fresh_user_with_profile(client, db):
    res = client.post("/api/eval/token", json={"diet": "jain", "allergens": ["Peanuts", "GLUTEN"], "city": "mumbai", "budget": 500})
    assert res.status_code == 200 and set(res.json()) == {"token"}
    me = client.get("/api/me", headers={"Authorization": f"Bearer {res.json()['token']}"}).json()
    assert (me["diet"], me["allergens"], me["city"], me["budget_paise"]) == ("jain", ["gluten", "peanut"], "Mumbai", 50000)

    other = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Delhi", "budget": 500}).json()["token"]
    assert other != res.json()["token"]
    assert len(db.scalars(select(User)).all()) == 2


def test_eval_token_validation(client):
    assert client.post("/api/eval/token", json={"diet": "keto", "allergens": [], "city": "Pune"}).status_code == 422
    unknown_city = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Atlantis"})
    assert unknown_city.status_code == 422 and unknown_city.json()["error"]["code"] == "UNKNOWN_CITY"
    assert client.post("/api/eval/token", json={"diet": "veg", "allergens": []}).status_code == 422


def test_diet_aliases_and_allergen_normalisation(client):
    headers = new_user(client, diet="non-veg", allergens=["tree nuts", "Soya", "kiwi"])
    me = client.get("/api/me", headers=headers).json()
    assert me["diet"] == "nonveg"
    assert me["allergens"] == ["soy", "tree_nut"]
    assert me["unverified_allergens"] == ["kiwi"]  # reported, never silently treated as checked


def test_broad_nut_term_expands_to_all_nut_allergens(client):
    me = client.get("/api/me", headers=new_user(client, allergens=["nuts"])).json()
    assert me["allergens"] == ["peanut", "tree_nut"]


def test_secrets_are_not_stored_in_plaintext(client, db):
    token = client.post("/api/auth/signup", json=SIGNUP).json()["token"]
    stored = db.scalars(select(AuthToken)).all()
    assert token not in {t.token_hash for t in stored} and len(stored[0].token_hash) == 64
    user = db.scalars(select(User)).one()
    assert "correct horse" not in user.password_hash and user.password_hash.startswith("$argon2")


def test_profile_update_renormalises(client):
    headers = new_user(client, diet="nonveg", city="Pune")
    res = client.patch("/api/me", json={"diet": "jain", "allergens": ["milk"], "budget": 250}, headers=headers)
    assert res.status_code == 200
    me = res.json()
    assert (me["diet"], me["allergens"], me["budget_paise"]) == ("jain", ["dairy"], 25000)
    assert client.patch("/api/me", json={"diet": "bogus"}, headers=headers).status_code == 422


def test_unknown_email_still_does_password_work(client, monkeypatch):
    from app.services import users
    calls = []
    real = users.verify_password
    monkeypatch.setattr(users, "verify_password", lambda pw, h: calls.append(h) or real(pw, h))
    client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "whatever1"})
    assert len(calls) == 1  # a hash was verified even though the account does not exist
