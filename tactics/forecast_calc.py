"""
Масовий прогноз майстерності гравців з CSV і сили команд або збірних на кілька сезонів.
Чиста логіка без Streamlit (сторінка: pages/Прогноз_сили.py). Ріст рахує growth.project_growth.

Припущення: усі гравці тренуються з однаковими параметрами (тренери, досвід, режим), бо в CSV немає
налаштувань окремих клубів. Трансфери, нові вихованці ДЮСШ і заміни пенсіонерів не моделюються.
"""
import numpy as np
import pandas as pd

import growth as gr

CSV_COLUMNS = ['playerid', 'countryname', 'teamid', 'divisionid', 'teamname', 'nationalityid', 'nationalityname',
               'name', 'primaryposition', 'aspectname', 'age', 'power', 'talent', 'explevel', 'exppoints',
               'skl', 'tckl', 'mrk', 'drbl', 'brcv', 'edrnc', 'pass', 'shotpwr', 'shotacc']
SKILL_COLS = [('tckl', 'tckl'), ('mrk', 'mrk'), ('drbl', 'drbl'), ('brcv', 'brcv'),
              ('edrnc', 'edrnc'), ('pass', 'pass'), ('shotPwr', 'shotpwr'), ('shotAcc', 'shotacc')]
GROWTH_UNIQS = {'Профильный', 'Работяга', 'Долгожитель'}
# Лінія для особливості «Профильный»: так само, як у вкладці «Ріст гравців» (app.py), DM рахується захистом
DEF_POS = {'Sw', 'Ld', 'Cd', 'Rd', 'Lwd', 'Rwd', 'Dm'}
ATT_POS = {'Lf', 'Cf', 'Rf'}
RETIRE_AGE, RETIRE_POWER = 40, 50   # правила, розділ 8, п. 4.2
TOP_N = 11


def line_of(pos):
    if pos == 'Gk':
        return 'GK'
    if pos in DEF_POS:
        return 'DEF'
    return 'ATT' if pos in ATT_POS else 'MID'


def load_players(source):
    """Читає CSV (шлях або файловий об'єкт) і готує таблицю гравців."""
    df = pd.read_csv(source, usecols=CSV_COLUMNS)
    df['aspectname'] = df['aspectname'].fillna('')
    for col in ('skl', 'tckl', 'mrk', 'drbl', 'brcv', 'edrnc', 'pass', 'shotpwr', 'shotacc'):
        df[col] = df[col].fillna(0.0)
    df['line'] = df['primaryposition'].map(line_of)
    # Збірні в CSV це «команди» з назвою країни без дивізіону. Викликані в збірну гравці числяться за нею,
    # а не за своїм клубом (початковий клуб у файлі не збережено).
    df['is_national'] = df['divisionid'].isna() & (df['teamname'] == df['countryname'])
    df = df[df['skl'] > 0].reset_index(drop=True)
    return df


def _project_chunk(args):
    """Прогноз для порції гравців: масив [гравець, сезон 0..N] з майстерністю."""
    rows, seasons, settings = args
    out = np.empty((len(rows), seasons + 1))
    for i, (age, line, skl, skills, talent, exp_level, exp_points, uniq) in enumerate(rows):
        sk = dict(zip(gr.SKILLS, skills))
        if line == 'GK':
            sk['tckl'] = skl   # у воротаря одне уміння, у скрипті воно береться як перше
        player = {'age': age, 'line': line, 'power': skl, 'skills': sk, 'talent': talent,
                  'exp_level': exp_level, 'exp_points': exp_points,
                  'uniq': uniq if uniq in GROWTH_UNIQS else ''}
        by_age, horizon = {}, seasons
        while horizon >= 0:
            try:
                by_age = gr.project_growth(player, [age + k for k in range(horizon + 1)], settings)
                break
            except ValueError:
                # майстерність просіла нижче нуля через старіння (математика росту цього не витримує):
                # такий гравець далі не рахується і має 0
                horizon -= 1
        last = skl
        for k in range(seasons + 1):
            if k > horizon:
                last = 0.0
            elif (age + k) in by_age:
                last = by_age[age + k][0]
            out[i, k] = last
    return out


def _rows(df):
    skill_cols = [c for _, c in SKILL_COLS]
    skills = df[skill_cols].to_numpy(dtype=float)
    return [(int(a), l, float(s), tuple(sk), int(t), int(e), float(x), u)
            for a, l, s, sk, t, e, x, u in zip(df['age'], df['line'], df['skl'], skills, df['talent'],
                                              df['explevel'], df['exppoints'], df['aspectname'])]


def project_players(df, seasons, settings, progress=None, chunk=1000):
    """Майстерність кожного гравця на початку сезонів +0..+seasons. Повертає масив [len(df), seasons+1].
    Рахує послідовно (приблизно 2 мс на гравця); progress(частка) викликається після кожної порції."""
    rows = _rows(df)
    parts = []
    for n, start in enumerate(range(0, len(rows), chunk), 1):
        parts.append(_project_chunk((rows[start:start + chunk], seasons, settings)))
        if progress:
            progress(min(1.0, start / max(len(rows), 1) + chunk / max(len(rows), 1)))
    return np.vstack(parts) if parts else np.empty((0, seasons + 1))


def alive_mask(ages, powers, retire=True):
    """Хто ще грає на початку сезону k: після 40 років із майстерністю нижче 50 гравець іде на пенсію назавжди."""
    seasons = powers.shape[1]
    alive = np.ones(powers.shape, dtype=bool)
    if retire:
        gone = np.zeros(len(powers), dtype=bool)
        for k in range(seasons):
            gone |= (ages + k >= RETIRE_AGE) & (powers[:, k] < RETIRE_POWER)
            alive[:, k] = ~gone
    return alive


def team_strength(df, powers, by='team', retire=True, min_players=TOP_N):
    """Сила команди: сума майстерності TOP_N найкращих (С11) на початку кожного сезону.
    by='team' (клуби, без збірних) або 'nation' (збірні: усі гравці країни за громадянством, з клубів і збірної).
    Повертає таблицю: група, назва, країна, гравців, S0..SN (суми) і той самий набір у середніх."""
    if by == 'team':
        keep = ~df['is_national'].to_numpy()   # збірні рахуємо окремо, це не клуби
        df, powers = df.loc[keep], powers[keep]
    gid, gname = ('teamid', 'teamname') if by == 'team' else ('nationalityid', 'nationalityname')
    alive = alive_mask(df['age'].to_numpy(), powers, retire)
    seasons = powers.shape[1]
    base = df[[gid, gname, 'countryname']].copy() if by == 'team' else df[[gid, gname]].copy()
    sums = {}
    for k in range(seasons):
        tmp = pd.DataFrame({'g': df[gid].to_numpy(), 'p': np.where(alive[:, k], powers[:, k], np.nan)}).dropna()
        top = tmp.sort_values('p', ascending=False).groupby('g').head(TOP_N)
        sums[k] = top.groupby('g')['p'].sum()
    table = pd.DataFrame(sums)
    table.columns = [f'S{k}' for k in range(seasons)]
    now_count = pd.DataFrame({'g': df[gid], 'a': alive[:, 0]}).groupby('g')['a'].sum()
    table['Гравців'] = now_count
    meta = base.drop_duplicates(gid).set_index(gid)
    table['Назва'] = meta[gname]
    table['Країна'] = meta['countryname'] if by == 'team' else ''
    table = table[table['Гравців'] >= min_players].fillna(0.0)
    table.index.name = 'id'
    return table


def players_table(df, powers, group_id, by='team', retire=True):
    """Гравці однієї команди або збірної з прогнозом майстерності по сезонах."""
    gid = 'teamid' if by == 'team' else 'nationalityid'
    mask = (df[gid] == group_id).to_numpy()
    sub = df.loc[mask, ['name', 'primaryposition', 'age', 'talent']].copy()
    p = powers[mask]
    alive = alive_mask(sub['age'].to_numpy(), p, retire)
    for k in range(p.shape[1]):
        sub[f'+{k}'] = np.where(alive[:, k], p[:, k], np.nan).round(2)
    return sub.sort_values('+0', ascending=False).reset_index(drop=True)


def compute_rankings(df, seasons, settings, retire=True, min_players=TOP_N, progress=None):
    """Один прогноз для всіх гравців і дві таблиці сили: клуби та збірні (за громадянством)."""
    powers = project_players(df, seasons, settings, progress=progress)
    clubs = team_strength(df, powers, 'team', retire, min_players)
    nations = team_strength(df, powers, 'nation', retire, min_players)
    return powers, clubs, nations


def season_labels(base, seasons):
    return ['Зараз'] + [f"{base + k} с." for k in range(1, seasons + 1)]


def top_table(table, seasons, sort_index, n=5, per_player=False):
    """Топ-n за сезоном sort_index (0 це зараз): місце, місце зараз, назва, суми по сезонах, зміна."""
    div = TOP_N if per_player else 1
    ranked = table.sort_values(f'S{sort_index}', ascending=False)
    now_rank = table['S0'].rank(ascending=False, method='min').astype(int)
    top = ranked.head(n)
    out = pd.DataFrame({'Місце': range(1, len(top) + 1), 'Місце зараз': now_rank.reindex(top.index).to_numpy(),
                        'Команда': top['Назва'].to_numpy(), 'Країна': top['Країна'].to_numpy()})
    return top, out, div


def top_by_season(table, seasons, n=5):
    """Матриця «хто в топ-n у кожному сезоні»: рядки це місця, стовпці це сезони."""
    cols = {}
    for k in range(seasons + 1):
        cols[k] = list(table.sort_values(f'S{k}', ascending=False).head(n)['Назва'])
    return pd.DataFrame(cols, index=range(1, n + 1))
