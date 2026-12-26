"""Сторінка «Прогноз сили»: ріст усіх гравців з CSV на кілька сезонів уперед і топ клубів та збірних."""
import io
import os

import pandas as pd
import streamlit as st

import forecast_calc as fc
import growth as gr

st.set_page_config(page_title="Прогноз сили", page_icon="🔮", layout="wide")
st.header("🔮 Найсильніші клуби і збірні через кілька сезонів")
st.caption("Ріст кожного гравця рахується за формулою зі скрипту beScript (та сама, що у вкладці «Ріст гравців»). "
           "Сила команди це сума майстерності 11 найкращих гравців (С11). Усі гравці тренуються з однаковими "
           "параметрами, трансфери та нові вихованці ДЮСШ не враховуються, тому далекі сезони це орієнтир, а не прогноз.\n\n"
           "У CSV викликані в збірну гравці записані за збірною, а не за клубом, тому в клубному рейтингу їх немає і "
           "клуби з такими гравцями виглядають слабшими. Збірні рахуються за громадянством: беруться 11 найкращих "
           "гравців країни з усіх клубів і збірної.")


@st.cache_data(show_spinner="Читаю CSV...")
def load_path(path, mtime):
    return fc.load_players(path)


@st.cache_data(show_spinner="Читаю CSV...")
def load_bytes(data):
    return fc.load_players(io.BytesIO(data))


# --- Джерело даних ---------------------------------------------------------------------------
c1, c2 = st.columns(2)
upload = c1.file_uploader("CSV з гравцями", type='csv')
path = c2.text_input("або шлях до файлу", "../json/responses/all_players.csv",
                     help="Відносно папки, з якої запущено Streamlit. Файл не змінюється.")
if upload is not None:
    df = load_bytes(upload.getvalue())
elif os.path.exists(path):
    df = load_path(path, os.path.getmtime(path))
else:
    st.info("Завантажте CSV або покладіть його за вказаним шляхом.")
    st.stop()
n_called = int(df['is_national'].sum())
st.caption(f"У файлі {len(df):,} гравців, {df.loc[~df['is_national'], 'teamid'].nunique():,} клубів, "
           f"{df['nationalityid'].nunique()} національностей. Розрахунок займає приблизно "
           f"{len(df) * 0.0016 / 60:.1f} хв.".replace(',', ' '))
if n_called:
    st.warning(f"{n_called} гравців у файлі записані у складах збірних (викликані на момент вивантаження), а їхній клуб "
               "невідомий. У рейтингу клубів їх немає, тож клуби з викликаними гравцями (наприклад, зірки Валенсії) "
               "показані слабшими. Для збірних це не заважає. Щоб клуби були точними, вивантажуйте файл, коли нікого "
               "не викликано в збірні.")

# --- Параметри ---------------------------------------------------------------------------------
with st.expander("⚙️ Параметри", expanded=True):
    a1, a2, a3, a4 = st.columns(4)
    seasons = a1.number_input("Сезонів уперед", 1, 10, 5)
    base_season = a2.number_input("Поточний сезон", 1, 200, 51)
    trains_done = a3.number_input("Тренувань уже в сезоні", 0, 126, 0,
                                  help="Скільки з 126 тренувань поточного сезону вже минуло на момент вивантаження CSV.")
    regime = a4.selectbox("Режим тренувань", list(gr.REGIMES), format_func=gr.REGIMES.get, index=0)
    b1, b2, b3, b4 = st.columns(4)
    coach_young = b1.number_input("Прибавка тренера мол. (%)", 0.0, 100.0, 29.25, 0.5)
    coach_adult = b2.number_input("Прибавка тренера взр. (%)", 0.0, 100.0, 29.25, 0.5)
    exp_gain = b3.number_input("Очок досвіду за сезон", 0, 20000, 2700, 100,
                               help="2700 чемпіонат, 1944 товариські, 4644 обидва, 0 не грає")
    target = b4.number_input("Ціль кожного уміння", 1.0, 60.0, 40.0, 0.5,
                             help="Досягнувши цілі, уміння перестає тренуватися. Висока ціль означає, що тренуються всі.")
    d1, d2 = st.columns(2)
    retire = d1.checkbox("Враховувати пенсію (40+ років і майстерність нижче 50)", value=True)
    min_players = d2.number_input("Мінімум гравців у команді", 1, 40, fc.TOP_N,
                                  help="Команди чи збірні з меншою кількістю гравців у рейтинг не потрапляють.")

top_n = st.number_input("Скільки найсильніших показати", 1, 50, 5)
st.caption(f"Рахується для всіх {len(df):,} гравців файлу, приблизно {len(df) * 0.002 / 60:.0f} хв. "
           "Клуби й збірні беруться з одного розрахунку.".replace(',', ' '))

if st.button("📈 Порахувати", type="primary"):
    settings = {'coach_young': coach_young, 'coach_adult': coach_adult, 'home_bonus': False, 'exp_gain': exp_gain,
                'regime': regime, 'trains_done': int(trains_done), 'targets': {s: target for s in gr.SKILLS}}
    bar = st.progress(0.0, text="Рахую ріст гравців...")
    powers = fc.project_players(df, int(seasons), settings, progress=lambda x: bar.progress(x))
    bar.empty()
    st.session_state['fc'] = {
        'powers': powers, 'retire': retire, 'seasons': int(seasons), 'base': int(base_season),
        'tables': {by: fc.team_strength(df, powers, by, retire, int(min_players)) for by in ('team', 'nation')}}

res = st.session_state.get('fc')
if not res:
    st.stop()

powers, base, n_seas = res['powers'], res['base'], res['seasons']
labels = ['Зараз'] + [f"{base + k} с." for k in range(1, n_seas + 1)]
chart_labels = [f"{base} (зараз)"] + [f"{base + k} с." for k in range(1, n_seas + 1)]   # у графіку підписи сортуються за алфавітом
st.caption(f"Прогноз на {n_seas} сезонів уперед, місця за останнім сезоном ({labels[-1]}).")


def show_block(title, by):
    table = res['tables'][by]
    st.subheader(title)
    if table.empty:
        st.warning("Немає команд з достатньою кількістю гравців.")
        return
    last = f'S{n_seas}'
    ranked = table.sort_values(last, ascending=False)
    now_rank = table['S0'].rank(ascending=False, method='min').astype(int)
    top = ranked.head(int(top_n))
    out = pd.DataFrame({f'Місце ({labels[-1]})': range(1, len(top) + 1),
                        'Місце зараз': now_rank.reindex(top.index).to_numpy(),
                        'Команда': top['Назва'].to_numpy()})
    if by == 'team':
        out['Країна'] = top['Країна'].to_numpy()
    for k, lab in enumerate(labels):
        out[lab] = top[f'S{k}'].round(1).to_numpy()
    out['Зміна'] = (top[last] - top['S0']).round(1).to_numpy()
    st.dataframe(out, hide_index=True)
    st.line_chart(pd.DataFrame({name: [top.loc[i, f'S{k}'] for k in range(n_seas + 1)]
                                for i, name in zip(top.index, top['Назва'])}, index=chart_labels))
    names = dict(zip(top.index, top['Назва']))
    team_id = st.selectbox("Склад", list(top.index), format_func=lambda i: names[i], key=f'sel_{by}')
    pl = fc.players_table(df, powers, team_id, by, res['retire'])
    pl = pl.rename(columns={'name': 'Гравець', 'primaryposition': 'Позиція', 'age': 'Вік', 'talent': 'Талант',
                            **{f'+{k}': labels[k] for k in range(n_seas + 1)}})
    st.dataframe(pl, hide_index=True)


show_block("🏟️ Найсильніші клуби", 'team')
show_block("🌍 Найсильніші збірні (за громадянством)", 'nation')
st.caption("Сила це сума майстерності 11 найкращих (без моралі та фізи). Порожнє значення в складі означає пенсію. "
           "Для збірних береться 11 найкращих гравців національності з усіх клубів незалежно від позиції.")
