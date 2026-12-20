import os
import re
import time

import dotenv
import pandas as pd
import requests
from bs4 import BeautifulSoup

dotenv.load_dotenv()

URL = "https://butsa.pro/xml/ratings/zone.php"
BASE_PARAMS = {"act": "natteamsrating", "tournamentname": "", "tour": ""}
FLAG_RE = re.compile(r"/flag/(\d+)")
RANK_RE = re.compile(r"^\d+\.?$")
ALL_ZONES_TEXT = "Все зоны"
DEBUG = True

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
    "Referer": "https://butsa.pro/",
    "Origin": "https://butsa.pro",
})

resp = session.post(
    URL,
    data={
        "auth_name": os.getenv("USERNAME"),
        "auth_pass": os.getenv("PASSWORD"),
        "imageField": "Login",
    },
    allow_redirects=True,
)
print("LOGIN STATUS:", resp.status_code)


def get_html(zone_id, page=None):
    params = {**BASE_PARAMS, "zoneid": zone_id}
    if page:
        params["page"] = page
    for attempt in range(3):
        try:
            r = session.get(URL, params=params, timeout=20)
            if r.status_code == 200:
                return r.text
        except requests.exceptions.RequestException as e:
            print("Помилка запиту:", e)
        time.sleep(2 * (attempt + 1))
    raise SystemExit(f"Не вдалося отримати zoneid={zone_id}, page={page}")


def discover_zones():
    """Читає список зон з випадайки 'Зона' на сторінці."""
    soup = BeautifulSoup(get_html(1), "html.parser")
    select = soup.find("select", attrs={"name": "zoneid"}) or soup.find("select")
    if select is None:
        raise SystemExit(
            "Не знайшов випадайку із зонами — перевірте логін/пароль у .env"
        )
    zones = {}
    for opt in select.find_all("option"):
        name = opt.get_text(strip=True)
        value = (opt.get("value") or "").strip()
        if not value or name == ALL_ZONES_TEXT:
            continue
        zones[value] = name
    if DEBUG:
        print("Зони:", zones)
    return zones


def parse_countries(html):
    """Повертає список country_id із рядків рейтингу."""
    soup = BeautifulSoup(html, "html.parser")
    ids = []
    for row in soup.find_all("tr"):
        tds = row.find_all("td")
        if len(tds) < 3 or not RANK_RE.match(tds[0].get_text(strip=True)):
            continue
        img = row.find("img", src=FLAG_RE)
        if img:
            ids.append(FLAG_RE.search(img["src"]).group(1))
    return ids


def scrape_zone(zone_id):
    seen = []
    page = 1
    while page <= 50:
        ids = parse_countries(get_html(zone_id, page if page > 1 else None))
        new = [i for i in ids if i not in seen]
        if not new:
            break
        seen.extend(new)
        page += 1
        time.sleep(0.5)
    return seen


if __name__ == "__main__":
    zones = discover_zones()
    rows = []
    for zone_id, zone_name in zones.items():
        country_ids = scrape_zone(zone_id)
        print(f"{zone_name} (zoneid={zone_id}): {len(country_ids)} країн")
        rows += [(cid, zone_id, zone_name) for cid in country_ids]

    df = pd.DataFrame(rows, columns=["country_id", "zone_id", "zone_name"])

    dup = df[df.duplicated("country_id", keep=False)]
    if not dup.empty:
        print("УВАГА: країни у кількох зонах:\n", dup)
    df = df.drop_duplicates("country_id", keep="first")

    os.makedirs("json/responses", exist_ok=True)
    df.to_csv("json/responses/country_zones.csv", index=False, encoding="utf-8-sig")
    print("Готово, країн:", len(df))
