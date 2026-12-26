"""Повертає викликаним у збірні гравцям їхні клуби.

У all_players.csv гравець, якого викликали в збірну, записаний під збірною (без дивізіону), а клуб
не вказано. Клуб є на сторінці гравця поруч зі збірною: ( Валенсия / Португалия ). Скрипт проходить
по таких гравцях, читає клуб із профілю й виправляє all_players.csv.

Запуск (після json_to_csv.py, з тієї ж папки, що й run_all.py):
    python json/fix_national_clubs.py             # усі викликані гравці
    python json/fix_national_clubs.py --limit 5   # пробний запуск на 5 гравцях, файл не змінюється
    python json/fix_national_clubs.py --resume    # продовжити перервану загрузку (бере кеш)

Логін і пароль беруться з .env (USERNAME, PASSWORD), як в інших скриптах.
Назва збірної зберігається в новій колонці national_team.
"""
import argparse
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import dotenv
import pandas as pd
import requests
from bs4 import BeautifulSoup

dotenv.load_dotenv()

CSV_PATH = "json/responses/all_players.csv"
RAW_BACKUP = "json/responses/all_players_raw.csv"
CACHE_PATH = "json/responses/national_clubs.csv"
PROFILE_URL = "https://butsa.pro/xml/players/info.php?id={}"
LOGIN_URL = "https://butsa.pro/xml/players/transfer.php"
THREADS = 3          # як у fetcher.py: невелике навантаження на сайт
PAUSE = 0.3          # пауза після кожного запиту в потоці, секунд
CLUB_RE = re.compile(r"roster\.php\?id=(\d+)")
NATIONAL_RE = re.compile(r"/roster/(\d+)")
# поля клубу, які беремо в інших гравців цього ж клубу
CLUB_COLS = ["countryid", "countryname", "divisionid", "divisiontype", "zone", "team_division_name"]


def parse_club(html, player_id):
    """Клуб і збірна з шапки профілю: ( <a roster.php?id=304>Валенсия</a> / <a /roster/7256>Португалия</a> ).
    Повертає dict(club_id, club_name, national_id, national_name) або None, якщо шапку не знайдено."""
    soup = BeautifulSoup(html, "html.parser")
    me = re.compile(rf"info\.php\?id={player_id}\b")
    header = next((tr for tr in soup.find_all("tr") if tr.find("a", href=me)), None)
    if header is None:
        return None
    out = {"club_id": None, "club_name": None, "national_id": None, "national_name": None}
    for a in header.find_all("a", href=True):
        club, national = CLUB_RE.search(a["href"]), NATIONAL_RE.search(a["href"])
        if club and out["club_id"] is None:
            out["club_id"], out["club_name"] = club.group(1), a.get_text(strip=True)
        elif national and out["national_id"] is None:
            out["national_id"], out["national_name"] = national.group(1), a.get_text(strip=True)
    return out


def login():
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
                            "Referer": "https://butsa.pro/", "Origin": "https://butsa.pro"})
    session.post(LOGIN_URL, data={"auth_name": os.getenv("USERNAME"), "auth_pass": os.getenv("PASSWORD"),
                                  "imageField": "Login"}, allow_redirects=True)
    return session


def fetch_one(session, player_id):
    """Клуб одного гравця. Три спроби, при невдачі повертає порожній результат з помилкою."""
    for attempt in range(3):
        try:
            r = session.get(PROFILE_URL.format(player_id), timeout=20)
            if r.status_code == 200:
                r.encoding = "utf-8"
                info = parse_club(r.text, player_id)
                time.sleep(PAUSE)
                if info is not None:
                    return {"playerid": str(player_id), **info, "error": ""}
                return {"playerid": str(player_id), "club_id": None, "club_name": None,
                        "national_id": None, "national_name": None, "error": "немає шапки профілю"}
        except requests.exceptions.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    return {"playerid": str(player_id), "club_id": None, "club_name": None,
            "national_id": None, "national_name": None, "error": "запит не вдався"}


def apply_clubs(df, clubs):
    """Підставляє клуби викликаним гравцям. df це all_players.csv, clubs це таблиця з playerid, club_id, club_name.
    Повертає (новий df, скільки гравців виправлено, скільки лишилось без клубу)."""
    df = df.copy()
    pid = df["playerid"].astype(str)
    clubs = clubs[clubs["club_id"].notna()].drop_duplicates("playerid").set_index("playerid")
    # довідник клубів: поля дивізіону беремо в будь-якого гравця цього клубу, що не викликаний
    ref_cols = [c for c in CLUB_COLS if c in df.columns]
    in_club = df[df["divisionid"].notna()].drop_duplicates("teamid")
    ref = in_club.set_index(in_club["teamid"].astype(int).astype(str))[ref_cols]
    if "national_team" not in df.columns:
        df["national_team"] = ""
    fixed = unknown = 0
    for idx in df.index[pid.isin(clubs.index) & df["divisionid"].isna()]:
        row = clubs.loc[pid[idx]]
        club_id = str(int(float(row["club_id"])))
        df.at[idx, "national_team"] = df.at[idx, "teamname"]
        df.at[idx, "teamid"] = int(club_id)
        df.at[idx, "teamname"] = row["club_name"]
        if club_id in ref.index:
            for c in ref_cols:
                df.at[idx, c] = ref.at[club_id, c]
            fixed += 1
        else:
            unknown += 1   # клуб існує, але інших його гравців у файлі немає: поля дивізіону невідомі
    return df, fixed, unknown


def main():
    parser = argparse.ArgumentParser(description="Клуби викликаних у збірні гравців")
    parser.add_argument("--limit", type=int, help="пробний запуск на N гравцях, файл не змінюється")
    parser.add_argument("--resume", action="store_true", help="не повторювати гравців, уже збережених у кеші")
    args = parser.parse_args()

    df = pd.read_csv(CSV_PATH, low_memory=False)
    called = df.loc[df["divisionid"].isna(), "playerid"].astype(str).tolist()
    print(f"Гравців без дивізіону (у збірних): {len(called)}")

    cache = pd.DataFrame()
    if args.resume and os.path.exists(CACHE_PATH):
        cache = pd.read_csv(CACHE_PATH, dtype=str)
        called = [p for p in called if p not in set(cache["playerid"])]
        print(f"У кеші вже {len(cache)}, лишилось {len(called)}")
    if args.limit:
        called = called[: args.limit]

    session = login()
    first = fetch_one(session, called[0]) if called else None
    if first and first["error"]:
        sys.exit(f"Профіль {called[0]} не завантажився ({first['error']}). Перевірте логін і пароль у .env.")

    results = [first] if first else []
    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        for i, res in enumerate(pool.map(lambda p: fetch_one(session, p), called[1:]), 2):
            results.append(res)
            if i % 100 == 0:
                print(f"  {i}/{len(called)}", flush=True)
    new = pd.DataFrame(results)
    clubs = pd.concat([cache, new], ignore_index=True) if len(cache) else new
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    clubs.to_csv(CACHE_PATH, index=False, encoding="utf-8-sig")

    errors = clubs[clubs["error"].fillna("") != ""]
    no_club = clubs[(clubs["error"].fillna("") == "") & clubs["club_id"].isna()]
    print(f"Клуб знайдено: {clubs['club_id'].notna().sum()}, помилок: {len(errors)}, без клубу в профілі: {len(no_club)}")

    if args.limit:
        print(new.head(10).to_string())
        print("Пробний запуск, all_players.csv не змінено.")
        return
    if not os.path.exists(RAW_BACKUP):
        df.to_csv(RAW_BACKUP, index=False, encoding="utf-8")
    fixed_df, fixed, unknown = apply_clubs(df, clubs)
    fixed_df.to_csv(CSV_PATH, index=False, encoding="utf-8")
    print(f"Виправлено: {fixed}, клуб без інших гравців у файлі: {unknown}. Копія оригіналу: {RAW_BACKUP}")


if __name__ == "__main__":
    main()
