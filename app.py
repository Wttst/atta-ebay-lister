import base64
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DASHBOARD_FILE = BASE_DIR / "dashboard" / "index.html"
ITEMS_FILE = DATA_DIR / "items.json"
CONFIG_FILE = DATA_DIR / "config.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)


def get_default_config():
    return {
        "env": os.environ.get("EBAY_ENV", "sandbox"),
        "client_id": os.environ.get("EBAY_CLIENT_ID", ""),
        "client_secret": os.environ.get("EBAY_CLIENT_SECRET", ""),
        "refresh_token": os.environ.get("EBAY_REFRESH_TOKEN", ""),
        "marketplace_id": "EBAY_US",
        "merchant_location_key": os.environ.get("EBAY_LOCATION_KEY", "US_WAREHOUSE"),
        "fulfillment_policy_id": os.environ.get("EBAY_FULFILLMENT_POLICY_ID", ""),
        "payment_policy_id": os.environ.get("EBAY_PAYMENT_POLICY_ID", ""),
        "return_policy_id": os.environ.get("EBAY_RETURN_POLICY_ID", ""),
    }


VERO_BRANDS = [
    "apple", "iphone", "ipad", "airpods", "macbook", "samsung", "galaxy", "sony",
    "playstation", "nintendo", "xbox", "nike", "adidas", "puma", "reebok", "gucci",
    "louis vuitton", "rolex", "lego", "disney", "marvel", "pokemon", "yeti",
    "stanley", "dyson", "dewalt", "milwaukee", "makita", "bosch", "anker",
    "baseus", "ugreen", "xiaomi", "huawei", "oppo", "vivo", "gopro", "garmin",
    "fitbit", "bose", "jbl", "beats", "velcro", "tupperware", "keurig", "vitamix",
]

FCC_WIRELESS_TERMS = [
    "bluetooth", "wifi", "wi-fi", "wireless", "rf ", "rfid", "nfc", "zigbee",
    "z-wave", "gps tracker", "4g", "5g", "lte", "walkie talkie", "two-way radio",
    "drone", "smartwatch", "smart watch", "earbuds", "remote control", "transmitter",
]

BATTERY_HAZMAT_TERMS = [
    "lithium", "li-ion", "18650", "lipo", "button cell", "cr2032", "aerosol",
    "flammable", "perfume", "cologne", "nail polish", "butane", "compressed gas",
]

RESTRICTED_TERMS = [
    "replica", "inspired by", "1:1", "aaa quality", "knockoff", "counterfeit",
    "supplement", "vitamin", "capsule", "pill", "herbal cure", "medical",
    "surgical", "contact lens", "t-shirt", "hoodie", "sneakers", "jeans",
    "jacket", "shoes", "dress", "seeds", "live plant", "knife", "switchblade",
    "lockpick", "weapon", "firearm", "gun", "laser pointer",
]

CIRCUMVENTION_TERMS = [
    "whatsapp", "gmail.com", "yahoo.com", "hotmail.com", "venmo", "zelle",
    "cash app", "aliexpress", "temu", "amazon", "walmart",
]


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: Path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_config():
    cfg = get_default_config()
    saved = load_json(CONFIG_FILE, {})
    for k, v in saved.items():
        if v:
            cfg[k] = v
    return cfg


def run_policy_check(title: str, description: str = "", fcc_id: str = "", has_own_photos: bool = False):
    text = f" {title} {description} ".lower()
    issues = []
    verdict = "LIST KARO (SAFE)"

    found_vero = [b for b in VERO_BRANDS if re.search(rf"\b{re.escape(b)}\b", text)]
    if found_vero:
        issues.append({
            "step": "Step 1 (VeRO / Brand Misuse)",
            "severity": "HARD_FAIL",
            "message": f"Brand words mile: {', '.join(found_vero)}. Title/description se hatayein ya list na karein."
        })

    found_fcc = [t.strip() for t in FCC_WIRELESS_TERMS if t in text]
    if found_fcc and not fcc_id.strip():
        issues.append({
            "step": "Step 4 (FCC ID Required)",
            "severity": "HARD_FAIL",
            "message": f"Wireless/RF keywords ({', '.join(found_fcc)}) mile aur FCC ID khali hai."
        })

    found_bat = [t for t in BATTERY_HAZMAT_TERMS if t in text]
    if found_bat:
        issues.append({
            "step": "Step 5/6 (Battery / Hazmat)",
            "severity": "HARD_FAIL",
            "message": f"Battery/Hazmat terms mile: {', '.join(found_bat)}."
        })

    found_rest = [t for t in RESTRICTED_TERMS if re.search(rf"\b{re.escape(t)}\b", text)]
    if found_rest:
        issues.append({
            "step": "Step 2/3 (Restricted / Standing Rule)",
            "severity": "HARD_FAIL",
            "message": f"Restricted category terms mile: {', '.join(found_rest)}."
        })

    found_circ = [t for t in CIRCUMVENTION_TERMS if t in text]
    if found_circ:
        issues.append({
            "step": "Step 8/10 (Supplier / Off-eBay Terms)",
            "severity": "FIX_FIRST",
            "message": f"Clean karne wale words mile: {', '.join(found_circ)}."
        })

    if len(title.strip()) > 80:
        issues.append({
            "step": "Step 8 (Title Length)",
            "severity": "FIX_FIRST",
            "message": f"Title {len(title.strip())} chars ka hai (max 80 allowed)."
        })

    if not has_own_photos:
        issues.append({
            "step": "Step 1/8 (Photos Copyright)",
            "severity": "FIX_FIRST",
            "message": "Supplier photos direct use karne mein copyright risk hota hai. Apni/licensed clean photos lagayein."
        })

    if any(i["severity"] == "HARD_FAIL" for i in issues):
        verdict = "LIST NA KARO (DON'T LIST)"
    elif any(i["severity"] == "FIX_FIRST" for i in issues):
        verdict = "FIX FIRST"

    return {"verdict": verdict, "issues": issues}


def clean_title_80(raw_title: str) -> str:
    cleaned = raw_title or ""
    for b in VERO_BRANDS + CIRCUMVENTION_TERMS:
        cleaned = re.sub(rf"\b{re.escape(b)}\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[^\w\s\-&/+]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) <= 80:
        return cleaned
    words = cleaned.split(" ")
    out = []
    for w in words:
        if len(" ".join(out + [w])) <= 80:
            out.append(w)
        else:
            break
    return " ".join(out)


def fetch_aliexpress_url(url: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw_html = resp.read().decode("utf-8", errors="ignore")
        title_m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', raw_html, re.I)
        if not title_m:
            title_m = re.search(r"<title>(.*?)</title>", raw_html, re.I | re.S)
        title = html.unescape(title_m.group(1)).strip() if title_m else ""
        title = re.sub(r"\s*-\s*AliExpress.*$", "", title, flags=re.I)

        img_m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', raw_html, re.I)
        imgs = [img_m.group(1)] if img_m else []

        price_m = re.search(r'US\s*\$\s*([0-9]+(?:\.[0-9]{1,2})?)', raw_html)
        price = float(price_m.group(1)) if price_m else 0.0

        if not title or "captcha" in raw_html.lower():
            return {"ok": False, "message": "AliExpress ne cloud IP par captcha dikhaya. Neeche Title aur Price manual paste karein."}

        return {"ok": True, "title": title, "price": price, "images": imgs}
    except Exception as e:
        return {"ok": False, "message": f"Auto-fetch block hua ({e}). Neeche Title aur Price manual paste karein."}


def ebay_api_request(url: str, method: str = "GET", headers: dict = None, body_bytes: bytes = None):
    req = urllib.request.Request(url, data=body_bytes, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(raw)
        except Exception:
            err_json = {"raw": raw}
        return e.code, err_json


def get_ebay_access_token(cfg: dict):
    host = "https://api.sandbox.ebay.com" if cfg.get("env") == "sandbox" else "https://api.ebay.com"
    creds = f"{cfg.get('client_id', '').strip()}:{cfg.get('client_secret', '').strip()}"
    b64_creds = base64.b64encode(creds.encode("utf-8")).decode("utf-8")
    data = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": cfg.get("refresh_token", "").strip(),
        "scope": "https://api.ebay.com/oauth/api_scope https://api.ebay.com/oauth/api_scope/sell.inventory https://api.ebay.com/oauth/api_scope/sell.account"
    }).encode("utf-8")
    status, res = ebay_api_request(
        f"{host}/identity/v1/oauth2/token",
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {b64_creds}",
        },
        body_bytes=data,
    )
    if status == 200 and "access_token" in res:
        return True, res["access_token"]
    return False, json.dumps(res, ensure_ascii=False)


def publish_to_ebay(payload: dict, cfg: dict):
    if not all([cfg.get("client_id"), cfg.get("client_secret"), cfg.get("refresh_token")]):
        return 400, {"error": "Settings tab mein eBay Client ID, Client Secret aur Refresh Token save karein."}

    ok, token_or_err = get_ebay_access_token(cfg)
    if not ok:
        return 401, {"error": "eBay OAuth token error", "details": token_or_err}

    token = token_or_err
    host = "https://api.sandbox.ebay.com" if cfg.get("env") == "sandbox" else "https://api.ebay.com"
    sku = re.sub(r"[^A-Za-z0-9_\-]", "", payload.get("sku") or f"AE-{uuid.uuid4().hex[:8].upper()}")[:50]

    inv_body = {
        "availability": {"shipToLocationAvailability": {"quantity": int(payload.get("quantity", 5))}},
        "condition": payload.get("condition", "NEW_OTHER"),
        "product": {
            "title": payload.get("title", "")[:80],
            "description": payload.get("description_html", ""),
            "imageUrls": [u.strip() for u in payload.get("images", []) if u.strip()][:12],
        },
    }

    st1, res1 = ebay_api_request(
        f"{host}/sell/inventory/v1/inventory_item/{urllib.parse.quote(sku)}",
        method="PUT",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Content-Language": "en-US",
        },
        body_bytes=json.dumps(inv_body).encode("utf-8"),
    )
    if st1 not in (200, 201, 204):
        return st1, {"step": "createOrReplaceInventoryItem", "details": res1}

    offer_body = {
        "sku": sku,
        "marketplaceId": cfg.get("marketplace_id", "EBAY_US"),
        "format": "FIXED_PRICE",
        "availableQuantity": int(payload.get("quantity", 5)),
        "categoryId": str(payload.get("category_id", "20742")).strip(),
        "listingDescription": payload.get("description_html", ""),
        "pricingSummary": {
            "price": {"value": f"{float(payload.get('price', 19.99)):.2f}", "currency": "USD"}
        },
        "listingPolicies": {
            "fulfillmentPolicyId": cfg.get("fulfillment_policy_id", "").strip(),
            "paymentPolicyId": cfg.get("payment_policy_id", "").strip(),
            "returnPolicyId": cfg.get("return_policy_id", "").strip(),
        },
        "merchantLocationKey": cfg.get("merchant_location_key", "US_WAREHOUSE").strip(),
    }

    st2, res2 = ebay_api_request(
        f"{host}/sell/inventory/v1/offer",
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Content-Language": "en-US",
        },
        body_bytes=json.dumps(offer_body).encode("utf-8"),
    )
    if st2 not in (200, 201):
        return st2, {"step": "createOffer", "sku": sku, "details": res2}

    offer_id = res2.get("offerId")
    if not payload.get("publish_live", False):
        return 200, {
            "status": "DRAFT_CREATED",
            "sku": sku,
            "offerId": offer_id,
            "message": f"eBay ({cfg.get('env')}) par Draft ban gaya! Offer ID: {offer_id}"
        }

    st3, res3 = ebay_api_request(
        f"{host}/sell/inventory/v1/offer/{offer_id}/publish",
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        body_bytes=b"{}",
    )
    if st3 not in (200, 201):
        return st3, {"step": "publishOffer", "sku": sku, "offerId": offer_id, "details": res3}

    return 200, {
        "status": "PUBLISHED_LIVE",
        "sku": sku,
        "offerId": offer_id,
        "listingId": res3.get("listingId"),
        "message": f"Seedha store par LIVE list ho gaya! Listing ID: {res3.get('listingId')}"
    }


class CloudHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        return json.loads(raw)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            raw = DASHBOARD_FILE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path == "/api/items":
            self._send_json(200, load_json(ITEMS_FILE, []))
            return
        if self.path == "/api/config":
            self._send_json(200, get_config())
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        data = self._read_json()

        if self.path == "/api/fetch-aliexpress":
            res = fetch_aliexpress_url(data.get("url", "").strip())
            if res.get("ok"):
                res["clean_title"] = clean_title_80(res.get("title", ""))
            self._send_json(200, res)
            return

        if self.path == "/api/policy-check":
            res = run_policy_check(
                data.get("title", ""),
                data.get("description", ""),
                data.get("fcc_id", ""),
                bool(data.get("has_own_photos", False)),
            )
            self._send_json(200, res)
            return

        if self.path == "/api/clean-title":
            self._send_json(200, {"clean_title": clean_title_80(data.get("title", ""))})
            return

        if self.path == "/api/config":
            cfg = get_config()
            cfg.update(data)
            save_json(CONFIG_FILE, cfg)
            self._send_json(200, {"ok": True})
            return

        if self.path == "/api/publish-ebay":
            cfg = get_config()
            policy = run_policy_check(
                data.get("title", ""),
                data.get("description_html", ""),
                data.get("fcc_id", ""),
                bool(data.get("has_own_photos", False)),
            )
            if policy["verdict"] == "LIST NA KARO (DON'T LIST)":
                self._send_json(400, {"error": "Policy Guard ne block kar diya!", "policy": policy})
                return
            code, res = publish_to_ebay(data, cfg)
            self._send_json(code, res)
            return

        self._send_json(404, {"error": "Not found"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    print(f"Atta Mobile Cloud Lister running on port {port}")
    HTTPServer(("0.0.0.0", port), CloudHandler).serve_forever()
