"""
Калькулятор тренувань Butsa: перенесено з Excel-таблиці Sequential v1.2.

Чиста логіка без Streamlit (інтерфейс у training_tab.py). Формули відтворюють аркуші
таблиці; відмінності від Excel позначено словом «ВІДМІННІСТЬ».

Одиниці: 6 тренувань на реальний тиждень, 126 тренувань на ігровий сезон.
"""
import math

TRAININGS_PER_WEEK = 6
TRAININGS_PER_SEASON = 126
MAX_TRAININGS_YOUTH = 1095


def xl_round(x, digits=3):
    """ROUND як в Excel: половина округлюється від нуля (round() у Python банківський)."""
    f = 10 ** digits
    return math.copysign(math.floor(abs(x) * f + 0.5 + 1e-9) / f, x)

# ------------------------------------------------------------------------------
# Аркуші 3 і 4: талант вихованців ДЮСШ (до 8 гравців одночасно)
# ------------------------------------------------------------------------------
def simulate_youth(players, coach, academy, load=100, age=17):
    """
    players: список dict(active, t0, target, mastery). Один активний гравець дає аркуш 3 («Т1»).
    Гравець тренується, поки його талант менший за ціль і за 9. Коли тренованих талантів більше
    одного, приріст кожного множиться на (1 + (9 - середній талант) / 18) / кількість тренованих.
    ВІДМІННІСТЬ: середній талант на першому кроці береться лише по активних гравцях
    (в Excel до суми потрапляли й вимкнені гравці з талантом > 1).
    Повертає dict(steps, history, n0, avg0, K0, per_player0, total0):
      steps[i] кількість тренувань до цілі (None, якщо не досягнуто),
      history[k-1][i] талант гравця i після k тренувань.
    """
    n = len(players)
    t = [float(p['t0']) for p in players]
    target = [float(p['target']) for p in players]
    mast = [float(p['mastery']) for p in players]
    eligible = [bool(p['active']) and p['t0'] >= 1 and p['target'] > 1 for p in players]
    steps = [None] * n
    history = []

    first_group = [i for i in range(n) if eligible[i] and t[i] > 1]
    n0 = len(first_group)
    avg0 = sum(t[i] for i in first_group) / n0 if n0 else 0.0
    mult0 = ((1 + (9 - avg0) / 18) / n0) if n0 > 1 else 1.0
    out = {'n0': n0, 'avg0': avg0, 'K0': (18 * n0 / (27 - avg0)) if n0 > 1 else 1.0,
           'per_player0': mult0, 'total0': mult0 * n0}

    base_k = (coach * academy * 0.13 + (9 ** 0.6) * 0.6) ** 2
    age_k = 1 - (abs(age - 22.5) ** 1.84) * 0.013
    for k in range(1, MAX_TRAININGS_YOUTH + 1):
        if k == 1:
            training, mult = eligible[:], mult0
        else:
            training = [eligible[i] and 0 < t[i] < target[i] and t[i] < 9 for i in range(n)]
            cnt = sum(training)
            avg = sum(t[i] for i in range(n) if training[i]) / cnt if cnt else 0.0
            mult = ((1 + (9 - avg) / 18) / cnt) if cnt > 1 else 1.0
        if not any(training):
            break
        new_t = t[:]
        for i in range(n):
            if not training[i]:
                continue
            g = (load * base_k / (19 + t[i] ** 2) / 50 * age_k
                 * (1 - (mast[i] ** 0.6) * (0.019 - 9 * 0.001)) / t[i] * mult)
            new_t[i] = t[i] + xl_round(g, 3)
            if steps[i] is None and ((new_t[i] > target[i]) if k == 1 else (new_t[i] >= target[i])):
                steps[i] = k
        t = new_t
        history.append(t[:])
    out.update(steps=steps, history=history)
    return out


def weeks(n):
    return n / TRAININGS_PER_WEEK


def seasons(n):
    return n / TRAININGS_PER_SEASON
