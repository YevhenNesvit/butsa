"""
Підказки щодо завдань гравцям (вікі: «Задания игрокам»), по одному завданню на гравця.

Це порівняльні підказки, а не симуляція: у грі немає даних про величину ефекту завдань, тому ми
лише знаходимо, де ваш гравець сильніший за відповідне уміння суперника. Усі пороги зібрані нагорі.
"""

THRESH = 1.10      # перевага щонайменше на 11% (більше 10%)
DISPATCH = 1.19    # для «Диспетчера» пас має перевищувати удар і дриблінг щонайменше на 15%
GK_DIVISOR = 7.7   # навик воротаря = майстерність / 7.7 (правила гри)
FLANK_POS = {'LM', 'RM', 'LF', 'RF', 'LW', 'RW'}
MAX_PER_TASK = {'Плеймейкер': 1, 'Дальні удари': 2, 'Фланги': 2, 'Порушення': 2}   # решта без обмежень
LINE_TITLES = {'gk': 'GK', 'def': 'DEF', 'mid': 'MID', 'att': 'ATT'}
ALL_SKILLS = ['Отбор', 'Опека', 'Дриблинг', 'Прием мяча', 'Выносливость', 'Пас', 'Сила удара', 'Точность удара']


def _sk(p, name):
    return float((p.get('skills') or {}).get(name, 0) or 0)


def _dribble(p): return _sk(p, 'Дриблинг')
def _pass(p): return _sk(p, 'Пас')
def _shot(p): return (_sk(p, 'Сила удара') + _sk(p, 'Точность удара')) / 2
def _defence(p): return (_sk(p, 'Отбор') + _sk(p, 'Опека')) / 2
def _playmaker(p): return (_sk(p, 'Прием мяча') + _dribble(p) + _shot(p)) / 3


def _fmt(adv):
    if adv is None:
        return ''
    return "понад +100%" if adv >= 1 else f"+{adv:.0%}"


def _mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def _field(squad):
    """Польові гравці з їхньою лінією: [(лінія, гравець)]. Гравців без умінь (воротарі) пропускаємо."""
    return [(line, p) for line in ('def', 'mid', 'att') for p in squad.get(line, []) if p.get('skills')]


def suggest_tasks(mine, opp):
    """mine, opp: squad_dict ({'gk': [...], 'def': [...], 'mid': [...], 'att': [...]}).
    Повертає рядки таблиці (по одному на гравця вашого складу) або [], якщо даних замало."""
    my_field, opp_field = _field(mine), _field(opp)
    if not my_field or not opp_field:
        return []

    opp_def = _mean(_defence(p) for _, p in opp_field)                       # відбір і опіка суперника
    opp_off = _mean((_dribble(p) + _pass(p) + _shot(p)) / 3 for _, p in opp_field)
    opp_skill = _mean(_mean(_sk(p, s) for s in ALL_SKILLS) for _, p in opp_field)
    opp_gk = opp['gk'][0] if opp.get('gk') else None
    gk_eq = (float(opp_gk.get('power', 0) or 0) / GK_DIVISOR) if opp_gk else 0.0

    mean_pass = _mean(_pass(p) for _, p in my_field)
    mean_pm = _mean(_playmaker(p) for _, p in my_field)
    mean_flank = _mean(max(_dribble(p), _shot(p)) for _, p in my_field)
    my_def_line = [p for line, p in my_field if line == 'def'] or [p for _, p in my_field]
    my_def = _mean(_defence(p) for p in my_def_line)
    top_shooters = {p['name'] for _, p in sorted(my_field, key=lambda lp: -_shot(lp[1]))[:5]}
    flank_strong = sum(1 for _, p in my_field
                       if (p['pos'][0].upper() in FLANK_POS) and mean_flank and max(_dribble(p), _shot(p)) >= mean_flank)

    cands = []   # (перевага, гравець, завдання, причина)
    for line, p in my_field:
        name, pos0 = p['name'], p['pos'][0].upper()
        d, s, ps = _dribble(p), _shot(p), _pass(p)
        if line in ('mid', 'att') and opp_def and d / opp_def >= THRESH:
            cands.append((d / opp_def - 1, name, 'Дриблінг',
                          f"дриблінг {d:.1f} проти відбору й опіки суперника {opp_def:.1f}"))
        if name in top_shooters and gk_eq and opp_skill / gk_eq >= THRESH:
            cands.append((opp_skill / gk_eq - 1, name, 'Дальні удари',
                          f"удар {s:.1f}, воротар суперника ≈{gk_eq:.1f} проти польових {opp_skill:.1f}"))
        pm = _playmaker(p)
        if line in ('mid', 'att') and mean_pm and opp_def and pm / mean_pm >= THRESH and pm / opp_def >= THRESH:
            cands.append((pm / mean_pm - 1, name, 'Плеймейкер',
                          f"прийом, дриблінг і удар {pm:.1f} проти {mean_pm:.1f} у складі"))
        if line == 'mid' and max(s, d) and ps / max(s, d) >= DISPATCH:
            cands.append((ps / max(s, d) - 1, name, 'Диспетчер',
                          f"пас {ps:.1f} проти удару {s:.1f} і дриблінгу {d:.1f}"))
        if line == 'mid' and pos0 not in FLANK_POS and flank_strong >= 2 and mean_pass and ps / mean_pass >= THRESH:
            cands.append((ps / mean_pass - 1, name, 'Фланги',
                          f"пас {ps:.1f} проти {mean_pass:.1f} у складі, флангових із сильною атакою: {flank_strong}"))
        if line == 'def' and my_def and _defence(p) >= my_def and opp_off / my_def >= THRESH:
            cands.append((opp_off / my_def - 1, name, 'Порушення',
                          f"атака суперника {opp_off:.1f} проти вашого захисту {my_def:.1f}, ризик карток"))

    chosen, used = {}, {}
    for adv, name, task, why in sorted(cands, key=lambda c: -c[0]):
        if name in chosen or used.get(task, 0) >= MAX_PER_TASK.get(task, 99):
            continue
        chosen[name] = (task, why, adv)
        used[task] = used.get(task, 0) + 1

    rows = []
    for line in ('gk', 'def', 'mid', 'att'):
        for p in mine.get(line, []):
            task, why, adv = chosen.get(p['name'], ('без завдання', '', None))
            rows.append({'Лінія': LINE_TITLES[line], 'Гравець': p['name'], 'Позиція': '/'.join(p['pos']),
                         'Завдання': task, 'Перевага': _fmt(adv), 'Чому': why})
    return rows
