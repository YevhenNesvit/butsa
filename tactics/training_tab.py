"""
Вкладка «Тренування» для Butsa Tactics Pro.
Підключення в app.py:
    import training_tab as tt
    ...
    with tab_train:
        tt.render(st.session_state.my_roster)
"""
import pandas as pd
import streamlit as st

import training_calc as tc

def _youth_tab():
    st.caption("Чим більше талантів вищих за 1 тренується разом, тим повільніше росте кожен. Гравець, що досяг цілі, "
               "вважається таким, що залишив ДЮСШ.")
    mode = st.radio("Режим", ["Один гравець", "До 8 гравців одночасно"], horizontal=True, key='tc_y_mode')
    if mode == "Один гравець":
        c1, c2, c3 = st.columns(3)
        t0 = c1.number_input("Поточний талант (Тн)", 1.0, 9.0, 5.0, 0.001, format="%.3f", key='tc_y1_t0')
        tgt = c2.number_input("Цільовий талант (Тк)", 1.0, 9.0, 6.0, 0.1, key='tc_y1_target')
        mast = c3.number_input("Майстерність гравця", 0.0, 200.0, 90.0, 0.01, key='tc_y1_mast')
        players = [{'active': True, 't0': t0, 'target': tgt, 'mastery': mast}]
        names = ['Гравець']
    else:
        if 'tc_youth_df' not in st.session_state:
            st.session_state.tc_youth_df = pd.DataFrame({
                'Активний': [True, True, True] + [False] * 5,
                'Талант зараз': [7.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
                'Цільовий талант': [8.0, 6.0, 4.0, 4.0, 4.0, 4.0, 4.0, 4.0],
                'Майстерність': [90.0, 88.0, 87.24, 8.0, 8.0, 8.0, 8.0, 8.0],
            }, index=[f'T{i}' for i in range(1, 9)])
        st.caption("Вводьте дані прямо в таблицю: галочка «Активний» вмикає гравця, потім його поточний талант, "
                   "ціль і майстерність.")
        edited = st.data_editor(st.session_state.tc_youth_df, key='tc_youth_editor', num_rows='fixed',
                                column_config={
                                    'Талант зараз': st.column_config.NumberColumn(min_value=1.0, max_value=9.0, step=0.001, format="%.3f"),
                                    'Цільовий талант': st.column_config.NumberColumn(min_value=1.0, max_value=9.0, step=0.1),
                                    'Майстерність': st.column_config.NumberColumn(min_value=0.0, step=0.01),
                                })
        players = [{'active': bool(r['Активний']), 't0': float(r['Талант зараз']),
                    'target': float(r['Цільовий талант']), 'mastery': float(r['Майстерність'])}
                   for _, r in edited.iterrows()]
        names = list(edited.index)

    c1, c2, c3 = st.columns(3)
    coach = c1.number_input("Рівень тренера", 0, 30, 3, key='tc_y_coach')
    academy = c2.number_input("Рівень ДЮСШ", 0, 30, 3, key='tc_y_acad')
    load = c3.number_input("Навантаження, %", 0, 100, 100, key='tc_y_load')
    st.caption("За правилом таблиці вихованці тренуються як гравці з талантом 9.")
    if st.button("🎓 Порахувати талант", type="primary", key='tc_y_go'):
        if not any(p['active'] for p in players):
            st.info("Увімкніть хоча б одного гравця.")
            return
        res = tc.simulate_youth(players, coach, academy, load)
        rows = []
        for name, p, n in zip(names, players, res['steps']):
            if not p['active']:
                continue
            rows.append({'Гравець': name, 'Талант': p['t0'], 'Ціль': p['target'],
                         'Тренувань': n, 'Тижнів': round(tc.weeks(n), 1) if n else None,
                         'Сезонів': round(tc.seasons(n), 2) if n else None})
        st.dataframe(pd.DataFrame(rows), hide_index=True,
                     column_config={'Талант': st.column_config.NumberColumn(format="%.3f")})
        if any(r['Тренувань'] is None for r in rows):
            st.warning("Для гравців без числа ціль не досягається в межах розрахунку (1095 тренувань).")
        if res['n0'] > 1:
            st.caption(f"На старті тренується {res['n0']} талантів вище 1 (середній {res['avg0']:.3f}): приріст кожного "
                       f"становить {res['per_player0']:.1%} від одиночного.")
        hist = pd.DataFrame(res['history'], columns=names)
        hist = hist[[n for n, p in zip(names, players) if p['active']]]
        hist.index = range(1, len(hist) + 1)
        # Після досягнення цілі гравець виходить з ДЮСШ: його лінія обривається
        for name, p, n in zip(names, players, res['steps']):
            if p['active'] and n:
                hist.loc[hist.index > n, name] = float('nan')
        st.line_chart(hist)


def render(roster=None):
    st.header("🎓 Талант ДЮСШ")
    st.caption("Перенесено з таблиці Sequential v1.2. Формули збігаються з Excel, але працюють у самій програмі, "
               "без Excel і LibreOffice. 6 тренувань = 1 тиждень, 126 = 1 ігровий сезон.")
    _youth_tab()
