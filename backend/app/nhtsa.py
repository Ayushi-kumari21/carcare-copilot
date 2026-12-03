"""Public vehicle data from NHTSA (the US road-safety agency), with a saved copy.

Two free NHTSA services, no API key needed:
  * vPIC VIN decoder  -> year, make, model, trim, engine, body, factory
  * Recalls API       -> safety recalls for a year + make + model

Flow for one lookup:
  1. If we fetched this VIN from NHTSA in the last 24 hours, use our saved copy.
  2. Otherwise ask NHTSA live (4-second timeout) and save the answer.
  3. If NHTSA fails, fall back to the saved copy (source = "cached").
"""
import sqlite3
from datetime import datetime, timedelta

import httpx

VPIC_URL = "https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}?format=json"
RECALLS_URL = "https://api.nhtsa.gov/recalls/recallsByVehicle"
TIMEOUT_SECONDS = 4.0
FRESH_FOR = timedelta(hours=24)
# After NHTSA fails, use saved copies for a minute instead of waiting on it again.
RETRY_AFTER = timedelta(seconds=60)
_last_failure: datetime | None = None


class NhtsaUnavailable(Exception):
    """NHTSA could not be reached (timeout, network error, bad response)."""


class VinNotFound(Exception):
    """NHTSA answered, but could not decode this VIN."""


# ---------- talking to NHTSA ----------

def fetch_specs(vin: str) -> dict:
    """Decode a VIN with NHTSA vPIC. Returns our own field names."""
    try:
        res = httpx.get(VPIC_URL.format(vin=vin), timeout=TIMEOUT_SECONDS)
        res.raise_for_status()
        row = res.json()["Results"][0]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        raise NhtsaUnavailable(str(e)) from e

    if not row.get("Make") or not row.get("ModelYear"):
        raise VinNotFound(row.get("ErrorText") or "NHTSA could not decode this VIN")

    engine_parts = []
    if row.get("DisplacementL"):
        engine_parts.append(f"{float(row['DisplacementL']):.1f}L")
    if row.get("Turbo") == "Yes":
        engine_parts.append("Turbo")
    if row.get("EngineCylinders"):
        prefix = "I" if "line" in (row.get("EngineConfiguration") or "").lower() else "V"
        engine_parts.append(f"{prefix}{row['EngineCylinders']}")
    plant = ", ".join(p.title() for p in (row.get("PlantCity"), row.get("PlantState")) if p)

    return {
        "year": int(row["ModelYear"]),
        "make": row["Make"].title(),
        "model": row.get("Model") or None,
        "trim": row.get("Trim") or None,
        "engine": " ".join(engine_parts) or None,
        "body_class": row.get("BodyClass") or None,
        "plant": plant or None,
    }


def fetch_recalls(year: int, make: str, model: str) -> list[dict]:
    """Safety recalls for a model year. Returns our own field names."""
    try:
        res = httpx.get(RECALLS_URL, params={"make": make, "model": model, "modelYear": year},
                        timeout=TIMEOUT_SECONDS)
        res.raise_for_status()
        results = res.json().get("results", [])
    except (httpx.HTTPError, ValueError) as e:
        raise NhtsaUnavailable(str(e)) from e
    return [
        {
            "campaign": r.get("NHTSACampaignNumber", ""),
            "component": r.get("Component"),
            "summary": r.get("Summary"),
            "remedy": r.get("Remedy"),
        }
        for r in results
    ]


def headline(summary: str | None) -> str | None:
    """A short one-line version of a recall summary, for small screens.

    NHTSA summaries usually start with a long list of affected models
    ("Honda ... is recalling certain 2018-2020 Accord ... vehicles."), then say what's wrong.
    We drop that first sentence and keep the next one.
    """
    if not summary:
        return summary
    sentences = [x.strip() for x in summary.replace("  ", " ").split(". ") if x.strip()]
    if len(sentences) > 1 and "is recalling" in sentences[0]:
        sentences = sentences[1:]
    first = sentences[0]
    return first if first.endswith(".") else first + "."


# ---------- the saved copy ----------

def _save(db: sqlite3.Connection, vin: str, specs: dict, recalls: list[dict], now: datetime) -> None:
    exists = db.execute("SELECT 1 FROM vehicles WHERE vin = ?", (vin,)).fetchone()
    if exists:
        # Keep our own value when NHTSA leaves a field empty (e.g. trim).
        db.execute(
            """UPDATE vehicles SET year = ?, make = ?,
                   model = COALESCE(?, model), trim = COALESCE(?, trim),
                   engine = COALESCE(?, engine), body_class = COALESCE(?, body_class),
                   plant = COALESCE(?, plant), nhtsa_fetched_at = ?
               WHERE vin = ?""",
            (specs["year"], specs["make"], specs["model"], specs["trim"], specs["engine"],
             specs["body_class"], specs["plant"], now.isoformat(timespec="seconds"), vin))
    else:
        # A car we've never seen: public data only, no owner yet.
        db.execute(
            """INSERT INTO vehicles (vin, year, make, model, trim, engine, body_class, plant, nhtsa_fetched_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (vin, specs["year"], specs["make"], specs["model"], specs["trim"], specs["engine"],
             specs["body_class"], specs["plant"], now.isoformat(timespec="seconds")))
    db.execute("DELETE FROM recalls WHERE vin = ?", (vin,))
    db.executemany(
        "INSERT INTO recalls (vin, campaign, component, summary, remedy, source) VALUES (?,?,?,?,?,'nhtsa_live')",
        [(vin, r["campaign"], r["component"], r["summary"], r["remedy"]) for r in recalls])
    db.commit()


def lookup(db: sqlite3.Connection, vin: str, now: datetime | None = None) -> tuple[sqlite3.Row, list, str]:
    """Return (vehicle row, recall rows, source) where source is 'live' or 'cached'.

    Raises VinNotFound or NhtsaUnavailable when there is no saved copy to fall back on.
    """
    now = now or datetime.now()
    saved = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()

    fresh = (
        saved is not None and saved["nhtsa_fetched_at"]
        and now - datetime.fromisoformat(saved["nhtsa_fetched_at"]) < FRESH_FOR
    )
    global _last_failure
    recently_failed = _last_failure is not None and now - _last_failure < RETRY_AFTER
    source = "cached"
    if not fresh and not (recently_failed and saved is not None):
        try:
            specs = fetch_specs(vin)
            recalls = fetch_recalls(specs["year"], specs["make"], specs["model"] or "")
            _save(db, vin, specs, recalls, now)
            source = "live"
        except (NhtsaUnavailable, VinNotFound) as e:
            if isinstance(e, NhtsaUnavailable):
                _last_failure = now
            if saved is None:
                raise
            # NHTSA failed, but we have a saved copy: use it.

    vehicle = db.execute("SELECT * FROM vehicles WHERE vin = ?", (vin,)).fetchone()
    recalls = db.execute("SELECT * FROM recalls WHERE vin = ? ORDER BY id", (vin,)).fetchall()
    return vehicle, recalls, source
