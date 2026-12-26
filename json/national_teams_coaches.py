import os
import re
import time
import dotenv

from selenium import webdriver
from selenium.webdriver.common.by import By
from bs4 import BeautifulSoup
from urllib.parse import urljoin


# Завантажуємо логін і пароль із .env
dotenv.load_dotenv()

BASE_URL = "https://butsa.pro"
RATING_URL = BASE_URL + "/xml/ratings/zone.php?lang=rus&act=natteamsrating"

# Створюємо папку для результатів
os.makedirs("json/responses", exist_ok=True)

driver = webdriver.Chrome()


def login(driver):
    """Авторизація на сайті."""

    driver.get(RATING_URL)
    time.sleep(2)

    username_input = driver.find_element(By.NAME, "auth_name")
    password_input = driver.find_element(By.NAME, "auth_pass")

    username_input.send_keys(os.getenv("USERNAME"))
    password_input.send_keys(os.getenv("PASSWORD"))

    driver.find_element(By.NAME, "imageField").click()

    time.sleep(3)


def get_teams(driver):
    """Отримує список національних збірних."""

    driver.get(RATING_URL)
    time.sleep(2)

    soup = BeautifulSoup(driver.page_source, "html.parser")

    teams = []
    seen = set()

    for link in soup.find_all("a", href=True):
        href = link["href"]

        match = re.search(r"/roster/(\d+)$", href)

        if not match:
            continue

        team_id = match.group(1)

        if team_id in seen:
            continue

        seen.add(team_id)

        teams.append({
            "name": link.get_text(strip=True),
            "url": urljoin(BASE_URL, href)
        })

    return teams


def check_team(driver, team):
    """Перевіряє наявність тренера у збірної."""

    driver.get(team["url"])
    time.sleep(0.5)

    soup = BeautifulSoup(driver.page_source, "html.parser")

    for row in soup.find_all("tr"):
        cells = row.find_all("td", recursive=False)

        if not cells:
            continue

        if cells[0].get_text(strip=True) == "Тренер":

            cell = cells[-1]

            # Шукаємо посилання саме на профіль користувача
            coach = cell.find(
                "a",
                href=re.compile(r"/xml/office/info\.php\?user=\d+")
            )

            return coach is None

    raise Exception("Рядок «Тренер» не знайдено")


def main():
    login(driver)

    teams = get_teams(driver)

    print(f"Знайдено збірних: {len(teams)}")
    print("Починаю перевірку...\n")

    empty = []
    errors = []

    for i, team in enumerate(teams, 1):

        try:
            no_coach = check_team(driver, team)

            if no_coach:
                empty.append(team["name"])
                print(
                    f"[{i}/{len(teams)}] "
                    f"{team['name']}: НЕМАЄ ТРЕНЕРА"
                )
            else:
                print(
                    f"[{i}/{len(teams)}] "
                    f"{team['name']}: Тренер є"
                )

        except Exception as e:
            errors.append(f"{team['name']}: {e}")
            print(
                f"[{i}/{len(teams)}] "
                f"ПОМИЛКА: {team['name']}: {e}"
            )

    # Підсумок
    print("\n========== ЗБІРНІ БЕЗ ТРЕНЕРА ==========")
    print(f"Кількість: {len(empty)}")

    for name in empty:
        print(name)

    print(f"\nПеревірено: {len(teams) - len(errors)}/{len(teams)}")
    print(f"Помилок: {len(errors)}")

    # Зберігаємо збірні без тренерів
    with open(
        "json/responses/teams_without_coach.txt",
        "w",
        encoding="utf-8"
    ) as f:
        f.write("\n".join(empty))

    # Зберігаємо помилки
    with open(
        "json/responses/errors.txt",
        "w",
        encoding="utf-8"
    ) as f:
        f.write("\n".join(errors))

    print("\nРезультати збережено в json/responses/")


try:
    main()
finally:
    driver.quit()
