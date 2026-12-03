"""Public VIN lookup. NHTSA is replaced by a fake, so tests never need the internet."""
import pytest

from app import nhtsa
from app.seed import SARAH_VIN

ACCORD_SPECS = {
    "year": 2020, "make": "Honda", "model": "Accord", "trim": None,
    "engine": "1.5L Turbo I4", "body_class": "Sedan/Saloon", "plant": "Marysville, Ohio",
}
REAL_RECALL = {
    "campaign": "20V000000", "component": "FUEL SYSTEM, GASOLINE",
    "summary": "Fuel pump may fail.", "remedy": "Dealers will replace the fuel pump.",
}
# A valid VIN that isn't in the seed data.
NEW_VIN = "2HGFE2F52NH000001"


@pytest.fixture
def nhtsa_online(monkeypatch):
    calls = []

    def fake_specs(vin):
        calls.append(vin)
        return dict(ACCORD_SPECS)

    monkeypatch.setattr(nhtsa, "fetch_specs", fake_specs)
    monkeypatch.setattr(nhtsa, "fetch_recalls", lambda y, m, mo: [dict(REAL_RECALL)])
    return calls


@pytest.fixture
def nhtsa_offline(monkeypatch):
    def down(*args):
        raise nhtsa.NhtsaUnavailable("timeout")

    monkeypatch.setattr(nhtsa, "fetch_specs", down)
    monkeypatch.setattr(nhtsa, "fetch_recalls", down)


def test_live_lookup_returns_public_data(client, nhtsa_online):
    body = client.get(f"/api/vehicle/{SARAH_VIN}").json()
    assert body["source"] == "live"
    assert (body["year"], body["make"], body["model"]) == (2020, "Honda", "Accord")
    assert body["trim"] == "Sport"                   # kept from our data when NHTSA has none
    assert body["recalls"][0]["campaign"] == "20V000000"
    assert body["hasOwner"] is True
    assert body["maskedEmail"] == "s***@example.com"


def test_no_private_data_in_public_response(client, nhtsa_online):
    res = client.get(f"/api/vehicle/{SARAH_VIN}")
    text = res.text.lower()
    for secret in ("sarah", "miller", "48230", "odometer", "sarah.demo@example.com", "4821", "brake"):
        assert secret not in text, secret


def test_falls_back_to_saved_copy_when_nhtsa_is_down(client, nhtsa_offline):
    body = client.get(f"/api/vehicle/{SARAH_VIN}").json()
    assert body["source"] == "cached"
    assert body["model"] == "Accord"
    campaigns = [r["campaign"] for r in body["recalls"]]
    assert campaigns == ["20V771000", "21V215000", "23V858000", "24V064000", "26V332000"]
    assert body["trim"] == "Sport"


def test_second_lookup_uses_saved_copy(client, nhtsa_online):
    client.get(f"/api/vehicle/{SARAH_VIN}")
    body = client.get(f"/api/vehicle/{SARAH_VIN}").json()
    assert body["source"] == "cached"
    assert len(nhtsa_online) == 1                    # NHTSA called only once
    assert body["recalls"][0]["campaign"] == "20V000000"


def test_new_vin_without_owner(client, nhtsa_online):
    body = client.get(f"/api/vehicle/{NEW_VIN}").json()
    assert body["source"] == "live"
    assert body["hasOwner"] is False
    assert body["maskedEmail"] is None


def test_new_vin_while_nhtsa_is_down(client, nhtsa_offline):
    res = client.get(f"/api/vehicle/{NEW_VIN}")
    assert res.status_code == 503


def test_vin_nhtsa_cannot_decode(client, monkeypatch):
    def not_found(vin):
        raise nhtsa.VinNotFound("no match")

    monkeypatch.setattr(nhtsa, "fetch_specs", not_found)
    assert client.get(f"/api/vehicle/{NEW_VIN}").status_code == 404


@pytest.mark.parametrize("bad", ["123", "1HGCV1F37LA01234O", "1HGCV1F37LA01234!", "1HGCV1F37LA0123456"])
def test_invalid_vin_format(client, bad):
    res = client.get(f"/api/vehicle/{bad}")
    assert res.status_code == 422
    assert "Not a valid VIN" in res.json()["detail"]


def test_wrong_check_digit(client):
    res = client.get("/api/vehicle/1HGCV1F34LA012345")
    assert res.status_code == 422
    assert "mistyped" in res.json()["detail"]


def test_lowercase_vin_is_accepted(client, nhtsa_offline):
    assert client.get(f"/api/vehicle/{SARAH_VIN.lower()}").status_code == 200


def test_old_database_gets_new_column(tmp_path):
    """A database created before nhtsa_fetched_at existed is upgraded automatically."""
    from app.db import connect, init_db
    path = tmp_path / "old.db"
    with connect(path) as conn:
        conn.execute("CREATE TABLE vehicles (vin TEXT PRIMARY KEY, customer_id INTEGER)")
    init_db(path)
    with connect(path) as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(vehicles)")}
    assert "nhtsa_fetched_at" in cols


def test_parses_real_nhtsa_vpic_shape(monkeypatch):
    """fetch_specs turns NHTSA's field names into ours."""
    class FakeResponse:
        def raise_for_status(self): pass
        def json(self):
            return {"Results": [{
                "ModelYear": "2020", "Make": "HONDA", "Model": "Accord", "Trim": "EX",
                "DisplacementL": "1.5", "Turbo": "Yes", "EngineCylinders": "4",
                "EngineConfiguration": "In-Line", "BodyClass": "Sedan/Saloon",
                "PlantCity": "MARYSVILLE", "PlantState": "OHIO", "ErrorCode": "0",
            }]}

    monkeypatch.setattr(nhtsa.httpx, "get", lambda *a, **k: FakeResponse())
    specs = nhtsa.fetch_specs(SARAH_VIN)
    assert specs == {
        "year": 2020, "make": "Honda", "model": "Accord", "trim": "EX",
        "engine": "1.5L Turbo I4", "body_class": "Sedan/Saloon", "plant": "Marysville, Ohio",
    }


def test_network_error_becomes_unavailable(monkeypatch):
    def boom(*a, **k):
        raise nhtsa.httpx.ConnectError("no network")

    monkeypatch.setattr(nhtsa.httpx, "get", boom)
    with pytest.raises(nhtsa.NhtsaUnavailable):
        nhtsa.fetch_specs(SARAH_VIN)


def test_after_a_failure_saved_copy_is_used_without_waiting(client, monkeypatch):
    calls = []

    def down(vin):
        calls.append(vin)
        raise nhtsa.NhtsaUnavailable("timeout")

    monkeypatch.setattr(nhtsa, "fetch_specs", down)
    client.get(f"/api/vehicle/{SARAH_VIN}")
    client.get(f"/api/vehicle/{SARAH_VIN}")
    assert len(calls) == 1          # second request didn't wait on NHTSA again


def test_headline_drops_the_model_list():
    summary = ("Honda (American Honda Motor Co.) is recalling certain 2019-2020 Honda Accord, "
               "Civic Hatchback, and 2018-2019 CR-V vehicles.  The low-pressure fuel pump inside "
               "the fuel tank may fail.")
    assert nhtsa.headline(summary) == "The low-pressure fuel pump inside the fuel tank may fail."
    assert nhtsa.headline("Short text already.") == "Short text already."


def test_recalls_include_headline(client, nhtsa_offline):
    recall = client.get(f"/api/vehicle/{SARAH_VIN}").json()["recalls"][1]
    assert recall["headline"] == "The low-pressure fuel pump inside the fuel tank may fail."
