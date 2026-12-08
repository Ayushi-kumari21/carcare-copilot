"""OTP verification and the privacy lock."""
from datetime import datetime, timedelta

import pytest

from app import auth, nhtsa
from app.seed import SARAH_VIN

NEW_VIN = "2HGFE2F52NH000001"          # valid VIN, not in the seed
OTHER_SEEDED_VIN = None                 # filled in by a fixture


@pytest.fixture(autouse=True)
def clear_wrong_codes():
    auth._wrong_codes.clear()
    yield
    auth._wrong_codes.clear()


@pytest.fixture
def nhtsa_online(monkeypatch):
    monkeypatch.setattr(nhtsa, "fetch_specs", lambda vin: {
        "year": 2022, "make": "Honda", "model": "Civic", "trim": "LX",
        "engine": "2.0L I4", "body_class": "Sedan/Saloon", "plant": "Greensburg, Indiana"})
    monkeypatch.setattr(nhtsa, "fetch_recalls", lambda *a: [])


def login(client, vin=SARAH_VIN, code="1234"):
    return client.post("/api/auth/verify-otp", json={"vin": vin, "code": code})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- existing owner ----------

def test_send_otp_goes_to_outbox(client):
    res = client.post("/api/auth/send-otp", json={"vin": SARAH_VIN})
    assert res.status_code == 200
    assert res.json()["sentTo"] == "s***@example.com"
    from app.db import connect
    with connect() as db:
        msg = db.execute("SELECT * FROM outbox WHERE kind = 'otp'").fetchone()
    assert msg["to_addr"] == "sarah.demo@example.com"
    assert "1234" in msg["body"]


def test_right_code_gives_token(client):
    res = login(client)
    assert res.status_code == 200
    assert len(res.json()["token"]) > 30


def test_wrong_code_is_rejected(client):
    res = login(client, code="0000")
    assert res.status_code == 401
    assert "1234" in res.json()["detail"]


def test_five_wrong_codes_lock_the_car(client):
    for _ in range(4):
        assert login(client, code="9999").status_code == 401
    assert login(client, code="9999").status_code == 429
    # Even the right code is refused while locked.
    assert login(client, code="1234").status_code == 429


def test_lock_survives_starting_over(client):
    """Refreshing, looking the VIN up again or Reset Demo must not clear the lock."""
    for _ in range(5):
        login(client, code="9999")
    client.get(f"/api/vehicle/{SARAH_VIN}")
    res = client.post("/api/auth/send-otp", json={"vin": SARAH_VIN})
    assert res.status_code == 429                      # no new code while locked
    assert 0 < int(res.headers["Retry-After"]) <= 300
    client.post("/api/demo/reset")
    assert login(client).status_code == 429
    assert login(client, vin=SARAH_VIN.lower()).status_code == 429


def test_lock_ends_after_five_minutes(client):
    auth._wrong_codes[SARAH_VIN] = (0, datetime.now() - timedelta(seconds=1))
    assert login(client).status_code == 200


def test_verify_on_car_without_owner(client, nhtsa_online):
    client.get(f"/api/vehicle/{NEW_VIN}")
    assert login(client, vin=NEW_VIN).status_code == 404


# ---------- the privacy lock ----------

def test_private_endpoint_needs_a_token(client):
    res = client.get(f"/api/vehicle/{SARAH_VIN}/owner")
    assert res.status_code == 401


def test_private_endpoint_with_token(client):
    token = login(client).json()["token"]
    body = client.get(f"/api/vehicle/{SARAH_VIN}/owner", headers=bearer(token)).json()
    assert body["name"] == "Sarah Miller"
    assert body["email"] == "s***@example.com"
    assert body["phone"] == "***-***-4821"
    assert body["serviceCenter"]["name"] == "Apex Honda"
    assert body["odometer"] == 48230
    assert body["odometerEstimated"] is False


def test_made_up_token_is_rejected(client):
    res = client.get(f"/api/vehicle/{SARAH_VIN}/owner", headers=bearer("not-a-real-token"))
    assert res.status_code == 401


def test_expired_token_is_rejected(client):
    token = login(client).json()["token"]
    from app.db import connect
    with connect() as db:
        db.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00' WHERE token = ?", (token,))
    res = client.get(f"/api/vehicle/{SARAH_VIN}/owner", headers=bearer(token))
    assert res.status_code == 401
    assert "expired" in res.json()["detail"]


def test_token_only_works_for_its_own_car(client):
    from app.db import connect
    with connect() as db:
        other_vin = db.execute(
            "SELECT vin FROM vehicles WHERE vin != ? AND customer_id IS NOT NULL LIMIT 1", (SARAH_VIN,)
        ).fetchone()["vin"]
    token = login(client).json()["token"]
    res = client.get(f"/api/vehicle/{other_vin}/owner", headers=bearer(token))
    assert res.status_code == 403


# ---------- signup for a new car ----------

def test_signup_new_car_then_verify(client, nhtsa_online):
    res = client.post("/api/auth/signup", json={
        "vin": NEW_VIN, "name": "Riya Sen", "email": "riya@example.com",
        "phone": "+1 555 010 7777", "odometer": 15200, "dealerId": "prime"})
    assert res.status_code == 201
    assert res.json()["maskedEmail"] == "r***@example.com"

    # Public lookup now says there is an owner.
    assert client.get(f"/api/vehicle/{NEW_VIN}").json()["hasOwner"] is True

    token = login(client, vin=NEW_VIN).json()["token"]
    body = client.get(f"/api/vehicle/{NEW_VIN}/owner", headers=bearer(token)).json()
    assert body["name"] == "Riya Sen"
    assert body["serviceCenter"]["id"] == "prime"
    assert body["odometer"] == 15200

    from app.db import connect
    with connect() as db:
        items = {r["item_id"]: r for r in db.execute("SELECT * FROM vehicle_items WHERE vin = ?", (NEW_VIN,))}
    assert set(items) == {"brakes", "oil", "tires", "cabin"}
    assert items["oil"]["last_done_mi"] == 15000
    assert "Estimated" in items["brakes"]["finding"]


def test_signup_with_only_name_and_email(client, nhtsa_online):
    """Dipti's current form sends name, email and an optional phone."""
    res = client.post("/api/auth/signup", json={"vin": NEW_VIN, "name": "Riya", "email": "riya@example.com", "phone": ""})
    assert res.status_code == 201
    from app.db import connect
    with connect() as db:
        car = db.execute("SELECT odometer_mi FROM vehicles WHERE vin = ?", (NEW_VIN,)).fetchone()
        owner = db.execute("SELECT c.dealer_id FROM customers c JOIN vehicles v ON v.customer_id = c.id WHERE v.vin = ?", (NEW_VIN,)).fetchone()
    assert car["odometer_mi"] > 0          # estimated from the model year
    assert owner["dealer_id"] == "apex"    # default service center


def test_cannot_sign_up_for_a_car_that_has_an_owner(client):
    res = client.post("/api/auth/signup", json={"vin": SARAH_VIN, "name": "Stranger", "email": "x@example.com"})
    assert res.status_code == 409
    # Sarah is still the owner.
    token = login(client).json()["token"]
    assert client.get(f"/api/vehicle/{SARAH_VIN}/owner", headers=bearer(token)).json()["name"] == "Sarah Miller"


@pytest.mark.parametrize("email", ["", "riya", "riya@", "riya@example", "ri ya@example.com"])
def test_signup_needs_a_valid_email(client, nhtsa_online, email):
    res = client.post("/api/auth/signup", json={"vin": NEW_VIN, "name": "Riya", "email": email})
    assert res.status_code == 422


def test_signup_unknown_service_center(client, nhtsa_online):
    res = client.post("/api/auth/signup", json={"vin": NEW_VIN, "name": "Riya", "email": "r@example.com", "dealerId": "nope"})
    assert res.status_code == 422


def test_signup_while_nhtsa_is_down_for_unseen_car(client, monkeypatch):
    def down(*a):
        raise nhtsa.NhtsaUnavailable("timeout")
    monkeypatch.setattr(nhtsa, "fetch_specs", down)
    res = client.post("/api/auth/signup", json={"vin": NEW_VIN, "name": "Riya", "email": "r@example.com"})
    assert res.status_code == 503


# ---------- mileage inside the app ----------

def test_signup_without_mileage_then_update_it_in_the_app(client, nhtsa_online):
    client.post("/api/auth/signup", json={"vin": NEW_VIN, "name": "Riya", "email": "riya@example.com"})
    token = login(client, vin=NEW_VIN).json()["token"]
    before = client.get(f"/api/vehicle/{NEW_VIN}/owner", headers=bearer(token)).json()
    assert before["odometerEstimated"] is True

    res = client.put(f"/api/vehicle/{NEW_VIN}/odometer", json={"odometer": 21400}, headers=bearer(token))
    assert res.status_code == 200
    after = client.get(f"/api/vehicle/{NEW_VIN}/owner", headers=bearer(token)).json()
    assert after["odometer"] == 21400
    assert after["odometerEstimated"] is False

    from app.db import connect
    with connect() as db:
        oil = db.execute("SELECT last_done_mi FROM vehicle_items WHERE vin = ? AND item_id = 'oil'", (NEW_VIN,)).fetchone()
    assert oil["last_done_mi"] == 15000    # recalculated from the real mileage
    card = client.get(f"/api/vehicle/{NEW_VIN}/health", headers=bearer(token)).json()
    assert {i["source"]["type"] for i in card["items"]} == {"estimate"}
    assert card["items"][0]["source"]["label"] == "Estimate from your mileage. We'll check it at your next visit."


def test_real_mileage_cannot_go_down(client):
    token = login(client).json()["token"]
    res = client.put(f"/api/vehicle/{SARAH_VIN}/odometer", json={"odometer": 40000}, headers=bearer(token))
    assert res.status_code == 422
    assert "can't go down" in res.json()["detail"]
    ok = client.put(f"/api/vehicle/{SARAH_VIN}/odometer", json={"odometer": 48500}, headers=bearer(token))
    assert ok.status_code == 200


def test_owner_can_fix_a_mileage_typo(client):
    """482300 instead of 48230: the owner can correct it, but not below the reading before it."""
    h = bearer(login(client).json()["token"])
    put = lambda n: client.put(f"/api/vehicle/{SARAH_VIN}/odometer", json={"odometer": n}, headers=h)
    assert put(482300).status_code == 200
    assert put(48400).status_code == 200                 # fixed
    assert put(48300).status_code == 200                 # fixed again, still above the old 48,230
    res = put(48000)
    assert res.status_code == 422 and "48,230" in res.json()["detail"]
    client.post("/api/demo/simulate-time", json={"days": 10})   # time moves on: no more going back
    assert put(48300).status_code == 422


def test_updating_mileage_needs_the_owner(client):
    res = client.put(f"/api/vehicle/{SARAH_VIN}/odometer", json={"odometer": 50000})
    assert res.status_code == 401


# ---------- service center inside the app ----------

def test_list_service_centers(client):
    centers = client.get("/api/service-centers").json()
    assert [c["name"] for c in centers] == ["Apex Honda", "Prime Honda"]
    assert centers[0]["distance"] == "2.1 mi"


def test_change_service_center_keeps_history(client):
    from app.db import connect
    with connect() as db:
        db.execute("INSERT INTO declines (vin, customer_id, dealer_id, item_id, reason, value_usd, created_at) "
                   "SELECT vin, customer_id, 'apex', 'tires', 'time', 39, '2026-12-01T10:00:00' FROM vehicles WHERE vin = ?",
                   (SARAH_VIN,))
    token = login(client).json()["token"]
    res = client.put(f"/api/vehicle/{SARAH_VIN}/service-center", json={"dealerId": "prime"}, headers=bearer(token))
    assert res.json()["serviceCenter"]["name"] == "Prime Honda"
    me = client.get(f"/api/vehicle/{SARAH_VIN}/owner", headers=bearer(token)).json()
    assert me["serviceCenter"]["id"] == "prime"
    with connect() as db:
        old = db.execute("SELECT dealer_id FROM declines WHERE vin = ?", (SARAH_VIN,)).fetchone()
    assert old["dealer_id"] == "apex"      # history stays with the dealer where it happened


def test_change_service_center_needs_owner_and_real_dealer(client):
    assert client.put(f"/api/vehicle/{SARAH_VIN}/service-center", json={"dealerId": "prime"}).status_code == 401
    token = login(client).json()["token"]
    res = client.put(f"/api/vehicle/{SARAH_VIN}/service-center", json={"dealerId": "nope"}, headers=bearer(token))
    assert res.status_code == 422
