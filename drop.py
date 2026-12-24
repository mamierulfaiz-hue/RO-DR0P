import json
import os
import time
from datetime import datetime
import requests

# ================= CONFIGURATION =================
WEBHOOK_URL = "https://discord.com/api/webhooks/1585001808357494825/JH-R8DiSiyLxs2noFSoI16F3d2zrRWrgzBBssbulbpdAgtcWl3VAiyFul81t8DS-HcHP"
WEBHOOK_NAME = "RO:DR0P"
AVATAR_URL = ""       # Optional: paste a direct .png/.jpg link for your bot icon
ROLE_ID = ""          # Optional: put your Role ID numbers inside the quotes for a ping
CHECK_INTERVAL = 180  # Checks every 3 minutes
STATE_FILE = "drop_state.json"

# Filters (set to True to cut out noise)
FREE_ONLY = False         # Only post free items
ON_SALE_ONLY = False      # Skip items that are currently Off Sale

# Official Roblox Catalog V2 API (CreatorTargetId=1 means made by Roblox only)
CATALOG_URL = "https://catalog.roblox.com/v2/search/items/details"
THUMBNAIL_URL = "https://thumbnails.roblox.com/v1/assets"
HEADERS = {"User-Agent": "RO-DR0P-Discord-Webhook/1.0"}
# =================================================


def load_seen():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return set(json.load(f))
    return set()


def save_seen(seen_ids):
    with open(STATE_FILE, "w") as f:
        json.dump(sorted(list(seen_ids)), f, indent=2)


def fetch_latest_items():
    params = {
        "Category": 11,          # Accessories (hats, hair, faces, back, etc.)
        "CreatorTargetId": 1,    # Official Roblox account only
        "CreatorType": "User",   # Required by Catalog V2 API
        "SortType": 3,           # Recently Updated / Newest
        "Limit": 30,             # Must be 10, 28, 30, 60, or 120
    }
    res = requests.get(CATALOG_URL, params=params, headers=HEADERS, timeout=15)
    res.raise_for_status()
    return res.json().get("data", [])


def fetch_thumbnail(asset_id):
    try:
        params = {
            "assetIds": str(asset_id),
            "size": "420x420",
            "format": "Png",
            "isCircular": "false",
        }
        res = requests.get(THUMBNAIL_URL, params=params, headers=HEADERS, timeout=10)
        res.raise_for_status()
        data = res.json().get("data", [])
        if data:
            return data[0].get("imageUrl")
    except Exception:
        pass
    return None


def get_item_status(item):
    price = item.get("price")
    price_status = item.get("priceStatus", "")
    is_off_sale = item.get("isOffSale", False)
    sale_location = item.get("saleLocationType", "")

    if is_off_sale or price_status in ("Off Sale", "OffSale"):
        if price == 0 or price_status == "Free":
            return "FREE (Not For Sale)", "Off Sale", 9807270  # Gray
        return "Off Sale", "Not purchasable", 9807270  # Gray

    if sale_location in ("ExperiencesDevApiOnly", "ExperienceOnly"):
        if price == 0 or price_status == "Free":
            return "FREE (In-Game)", "Earned in experience", 5793266  # Blurple
        return f"{price:,} Robux (In-Game)" if price else "In-Game Only", "Experience only", 5793266

    if price_status == "Free" or price == 0:
        return "FREE 🎉", "On Sale (Website)", 5763719  # Green

    if price is None:
        return "Unavailable", "Not listed for sale", 9807270  # Gray

    return f"{price:,} Robux", "On Sale", 16705372  # Gold


def get_item_type(item):
    taxonomy = item.get("taxonomy") or []
    if taxonomy and isinstance(taxonomy, list):
        return taxonomy[0].get("taxonomyName", "Accessory")
    return "Accessory"


def format_relative_time(iso_str):
    if not iso_str:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        unix_ts = int(dt.timestamp())
        return f"<t:{unix_ts}:R>"
    except Exception:
        return "Unknown"


def send_webhook(item):
    asset_id = item.get("id")
    name = item.get("name", "New Roblox Item")
    description = (item.get("description") or "No description provided.").strip()
    url = f"https://www.roblox.com/catalog/{asset_id}"
    created_iso = item.get("itemCreatedUtc")

    price_text, status_text, color = get_item_status(item)
    item_type = get_item_type(item)
    created_rel = format_relative_time(created_iso)
    image_url = fetch_thumbnail(asset_id)

    if len(description) > 150:
        description = description[:150].rsplit(" ", 1)[0] + "..."

    embed = {
        "title": name,
        "url": url,
        "description": description,
        "color": color,
        "fields": [
            {"name": "Price", "value": price_text, "inline": True},
            {"name": "Status", "value": status_text, "inline": True},
            {"name": "Type", "value": item_type, "inline": True},
            {"name": "Created", "value": created_rel, "inline": True},
            {"name": "Asset ID", "value": f"`{asset_id}`", "inline": True},
            {"name": "Creator", "value": "Roblox", "inline": True},
        ],
    }

    if image_url:
        embed["thumbnail"] = {"url": image_url}

    payload = {
        "username": WEBHOOK_NAME,
        "content": f"<@&{ROLE_ID}>" if ROLE_ID else "",
        "embeds": [embed],
    }

    if AVATAR_URL:
        payload["avatar_url"] = AVATAR_URL

    res = requests.post(WEBHOOK_URL, json=payload, timeout=15)
    res.raise_for_status()


def main():
    if "YOUR_DISCORD_WEBHOOK_URL_HERE" in WEBHOOK_URL or not WEBHOOK_URL.startswith("http"):
        print("ERROR: You forgot to paste your Discord Webhook URL into drops.py!")
        return

    print("Starting RO:DROPS Watcher...")
    seen_ids = load_seen()
    first_run = len(seen_ids) == 0

    while True:
        try:
            items = fetch_latest_items()
            for item in items:
                item_id = item.get("id")
                if not item_id or item_id in seen_ids:
                    continue

                seen_ids.add(item_id)

                if first_run:
                    continue

                if ON_SALE_ONLY and (item.get("isOffSale") or item.get("priceStatus") in ("Off Sale", "OffSale")):
                    continue

                if FREE_ONLY and item.get("price") != 0 and item.get("priceStatus") != "Free":
                    continue

                print(f"New item detected: {item.get('name')}")
                send_webhook(item)

            save_seen(seen_ids)

            if first_run:
                first_run = False
                print(f"Cached {len(seen_ids)} existing items. Waiting for new official Roblox drops...")

        except Exception as e:
            print(f"Error checking Roblox Catalog: {e}")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()