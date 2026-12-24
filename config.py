import os

def get_admin_ids():
    raw = os.getenv("ADMIN_IDS", "")
    return {int(x.strip()) for x in raw.split(",") if x.strip().isdigit()}

ADMIN_IDS = get_admin_ids()
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "")
