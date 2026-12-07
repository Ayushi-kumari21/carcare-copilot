"""Warning-light lookup: a sample id, or a dashboard photo read by Claude.

Claude may only pick from this fixed list (or say "unknown"), so it can never invent a light,
a meaning or a price. Everything shown to the customer comes from this file.
"""
import base64
import binascii
import json

from app import ai

# id, name, what the symbol looks like (for the photo reader), meaning, action, severity, cost range
LIGHTS = [
    ("check-engine", "Check engine", "amber/yellow engine block outline",
     "The engine computer found a problem. Often minor (loose gas cap), sometimes serious.",
     "If steady: book a check this week. If flashing: stop driving and call us.", "high", (0, 400)),
    ("oil", "Oil pressure", "red oil can with a drip",
     "Oil pressure is too low. The engine can be damaged within minutes.",
     "Pull over safely and turn the engine off. Do not keep driving.", "critical", (89, 900)),
    ("tpms", "Tire pressure", "amber horseshoe/tire cross-section with an exclamation mark",
     "One or more tires are under-inflated.",
     "Check tire pressures at the next gas station (the right pressure is on the sticker inside the driver's door).", "medium", (0, 40)),
    ("brake", "Brake system", "red circle with an exclamation mark or the word BRAKE inside brackets",
     "Brake fluid may be low, or the parking brake is still on.",
     "Check the parking brake. If the light stays on, drive gently to us; don't ignore it.", "critical", (90, 600)),
    ("battery", "Battery / charging", "red battery with + and - signs",
     "The battery isn't being charged. The car may stop when the battery runs flat.",
     "Turn off extras (A/C, radio) and drive to us now.", "high", (140, 650)),
    ("coolant-temp", "Engine temperature", "red thermometer in wavy lines",
     "The engine is overheating.",
     "Pull over, turn the engine off and let it cool. Don't open the radiator cap when hot.", "critical", (100, 1200)),
    ("abs", "ABS", "amber circle with the letters ABS",
     "The anti-lock brake system is off. Normal brakes still work.",
     "Drive carefully and book a check this week.", "high", (100, 800)),
    ("airbag", "Airbag (SRS)", "red seated person with a circle (airbag) in front",
     "The airbag system has a fault and may not work in a crash.",
     "Book a check soon. Ask us about any open airbag recalls, which are free.", "high", (0, 600)),
    ("maintenance", "Maintenance minder", "amber wrench",
     "Regular service is due (oil change and checks).",
     "Book your next service in the coming weeks.", "low", (74, 300)),
    ("power-steering", "Power steering (EPS)", "amber steering wheel with an exclamation mark",
     "Steering assist may be off, so steering feels heavy.",
     "Drive slowly to us; the car is steerable but harder to turn.", "high", (100, 900)),
    ("traction", "Traction control (VSA)", "amber car with wavy skid lines",
     "Flashing: the system is working on a slippery road. Steady: it is switched off or has a fault.",
     "If it stays on, book a check this week.", "medium", (0, 400)),
    ("washer-fluid", "Washer fluid", "amber windshield with a spray fountain",
     "Windshield washer fluid is low.", "Top it up at any gas station.", "low", (0, 10)),
    ("low-fuel", "Low fuel", "amber fuel pump",
     "The fuel tank is nearly empty (usually about 30-50 miles left).",
     "Fill up at the next gas station.", "low", (0, 0)),
    ("seatbelt", "Seatbelt reminder", "red seated person wearing a seatbelt",
     "A front seatbelt isn't buckled.", "Buckle up before driving.", "low", (0, 0)),
    ("door-open", "Door or trunk open", "red car seen from above with a door, hood or trunk open",
     "A door, the hood or the trunk isn't fully closed.",
     "Stop safely and close it firmly before you drive on.", "medium", (0, 0)),
    ("master-warning", "Master warning", "amber or red triangle with an exclamation mark",
     "The car has a message for you on the dashboard screen.",
     "Read the message on the screen. If it names a fault, book a check.", "medium", (0, 200)),
    ("collision-mitigation", "Collision mitigation (CMBS)", "amber car with a starburst in front of it",
     "Automatic emergency braking is off, or its radar or camera is blocked.",
     "Clean the front grille and windshield. If it stays on, book a check this week.", "high", (0, 500)),
    ("lane-keeping", "Lane keeping (LKAS)", "amber car between two lane lines",
     "Lane keeping assist is off or has a fault, often because the camera is dirty or blocked.",
     "Clean the windshield in front of the camera. If it stays on, book a check.", "medium", (0, 300)),
    ("key-fob-battery", "Key fob battery low", "key with a battery symbol",
     "The remote key's battery is running low.",
     "Replace the small coin battery in the key. We can do it in a few minutes.", "low", (5, 20)),
    ("transmission", "Automatic transmission", "amber gear with an exclamation mark inside",
     "The transmission computer found a problem.",
     "Drive gently and book a check soon. Ignoring it can turn a small fix into a costly repair.",
     "high", (100, 3500)),
]

BY_ID = {l[0]: l for l in LIGHTS}
SAMPLE_IDS = ["check-engine", "oil", "tpms"]
MAX_PHOTO_BYTES = 5 * 1024 * 1024
PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


class LightError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def view(light_id: str, source: str, confidence: str | None = None) -> dict:
    lid, name, _, meaning, action, severity, (lo, hi) = BY_ID[light_id]
    return {
        "id": lid, "name": name, "img": f"/samples/{lid}.svg" if lid in SAMPLE_IDS else None,
        "meaning": meaning, "action": action, "severity": severity,
        "costRange": {"min": lo, "max": hi, "text": "Usually free to fix" if hi == 0
                      else f"${lo}–${hi} if a repair is needed" if lo == 0 else f"${lo}–${hi}"},
        "source": source, "confidence": confidence,
    }


def catalog() -> list[dict]:
    return [view(l[0], "catalog") for l in LIGHTS]


def _decode(image: str) -> tuple[str, str]:
    """'data:image/png;base64,....' -> (media_type, base64 data)."""
    if not image.startswith("data:") or ";base64," not in image:
        raise LightError(422, "Send the photo as a data URL (data:image/jpeg;base64,...).")
    head, data = image.split(";base64,", 1)
    media_type = head[5:]
    if media_type not in PHOTO_TYPES:
        raise LightError(422, "Please send a JPEG, PNG, WebP or GIF photo.")
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise LightError(422, "That photo couldn't be read.")
    if len(raw) > MAX_PHOTO_BYTES:
        raise LightError(413, "That photo is too big. Please send one under 5 MB.")
    return media_type, base64.standard_b64encode(raw).decode()


PROMPT = (
    "This is a photo of a car dashboard. Identify the single most prominent warning light that is lit.\n"
    "Pick ONLY from this list (id: what it looks like):\n"
    + "\n".join(f"- {l[0]}: {l[2]}" for l in LIGHTS)
    + "\nIf no light from the list is clearly visible, or the photo isn't a dashboard, answer \"unknown\"."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "light_id": {"type": "string", "enum": [l[0] for l in LIGHTS] + ["unknown"]},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
    "required": ["light_id", "confidence"],
    "additionalProperties": False,
}


def identify(sample_id: str | None, image: str | None) -> dict:
    if sample_id:
        if sample_id not in BY_ID:
            raise LightError(404, "Unknown warning light.")
        return view(sample_id, "sample")
    if not image:
        raise LightError(422, "Send a sampleId or a photo.")
    media_type, data = _decode(image)
    if not ai.available():
        raise LightError(503, "Photo reading isn't switched on (no AI key). Try one of the samples.")
    try:
        text = ai.ask_json(
            content=[{"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}},
                     {"type": "text", "text": PROMPT}],
            schema=SCHEMA, max_tokens=1000)
    except ai.AiError:
        raise LightError(503, "We couldn't read the photo right now. Try one of the samples.")
    try:
        result = json.loads(text)
        light_id, confidence = result["light_id"], result.get("confidence")
    except (ValueError, KeyError, TypeError):
        raise LightError(503, "We couldn't read the photo right now. Try one of the samples.")
    if light_id not in BY_ID:          # only lights from our list are ever shown
        light_id = "unknown"
    if confidence not in ("high", "medium", "low"):
        confidence = "low"
    result = {"light_id": light_id, "confidence": confidence}
    if result["light_id"] == "unknown":
        return {"id": "unknown", "name": "Not sure", "img": None,
                "meaning": "We couldn't match this to a known warning light.",
                "action": "Try a closer, sharper photo of the lit symbol, or call your service center.",
                "severity": "low", "costRange": None, "source": "photo", "confidence": result["confidence"]}
    return view(result["light_id"], "photo", result["confidence"])
