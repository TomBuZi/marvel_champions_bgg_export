import os
import webbrowser
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy.signal import savgol_filter

ASPECT_COLORS = {
    'Aggression': '#C8102E',
    'Protection': '#00A651',
    'Justice':    '#FFD700',
    'Leadership': '#0072CE',
    'Basic':      '#808080',
    'Precon':     '#A0A0A0',
    "'Pool":      '#FF69B4',
}
MARVEL_RED = '#E62429'


PLAYER_LABELS = {1: 'Solo', 2: 'Zu zweit', 3: 'Zu dritt', 4: 'Zu viert'}


def build_totals_html():
    """Kachelzeile über den Diagrammen: Partien gesamt und nach Anzahl der Personen am Tisch."""
    counts = pd.read_csv('marvel_champions_plays.csv', sep=';')['players'].value_counts().sort_index()
    total  = int(counts.sum())

    def tile(label, count, note='', cls=''):
        return (f'<div class="tile{cls}"><div class="tile-label">{label}</div>'
                f'<div class="tile-value">{count}</div><div class="tile-note">{note}</div></div>')

    tiles = [tile('Partien gesamt', total, cls=' tile-total')]
    for players, count in counts.items():
        share = f'{100 * count / total:.1f}'.replace('.', ',')
        tiles.append(tile(PLAYER_LABELS.get(players, f'Zu {players}t'), int(count), f'{share}&nbsp;%'))
    return f'<div class="tiles">{"".join(tiles)}</div>'


def build(mobile=False):
    # --- Daten laden ---
    df_heroes      = pd.read_csv('heroes_total.csv', sep=';')
    df_aspects     = pd.read_csv('marvel_champions_aspect_stats.csv', sep=';')
    df_scenarios   = pd.read_csv('marvel_champions_scenario_stats.csv', sep=';')
    df_plays       = pd.read_csv('marvel_champions_plays.csv', sep=';')
    df_hero_aspects = pd.read_csv('heroes_aspects.csv', sep=';')

    df_aspects['aspect'] = df_aspects['aspect'].str.strip()

    top10_heroes    = df_heroes.sort_values('Count', ascending=False).head(10)
    top10_scenarios = df_scenarios.sort_values('count', ascending=False).head(10)

    # --- Subplots ---
    if mobile:
        fig = make_subplots(
            rows=6, cols=1,
            subplot_titles=(
                'Top 10 Meistgespielte Helden',
                'Top 10 Meistgespielte Szenarien',
                'Verteilung der Aspekte',
                'Gesamt Gewinnrate',
                'Aspekt-Präferenz der Top 5 Helden',
                'Spielaktivität über die Zeit',
            ),
            specs=[
                [{'type': 'bar'}],
                [{'type': 'bar'}],
                [{'type': 'pie'}],
                [{'type': 'pie'}],
                [{'type': 'bar'}],
                [{'type': 'scatter'}],
            ],
            vertical_spacing=0.05,
        )
        r_heroes, r_scen, r_asp_pie, r_win_pie = 1, 2, 3, 4
        r_asp_bar, c_asp_bar = 5, 1
        r_time,    c_time    = 6, 1
    else:
        fig = make_subplots(
            rows=3, cols=2,
            subplot_titles=(
                'Top 10 Meistgespielte Helden',
                'Verteilung der Aspekte',
                'Top 10 Meistgespielte Szenarien',
                'Gesamt Gewinnrate',
                'Aspekt-Präferenz der Top 5 Helden',
                'Spielaktivität über die Zeit',
            ),
            specs=[
                [{'type': 'bar'},  {'type': 'pie'}],
                [{'type': 'bar'},  {'type': 'pie'}],
                [{'type': 'bar'},  {'type': 'scatter'}],
            ],
            vertical_spacing=0.12,
            horizontal_spacing=0.1,
        )
        r_heroes, r_scen, r_asp_pie, r_win_pie = 1, 2, 1, 2
        r_asp_bar, c_asp_bar = 3, 1
        r_time,    c_time    = 3, 2

    c_heroes  = 1
    c_scen    = 1
    c_asp_pie = 1 if mobile else 2
    c_win_pie = 1 if mobile else 2

    # 1. Top 10 Helden (horizontaler Balken)
    fig.add_trace(go.Bar(
        x=top10_heroes['Count'],
        y=top10_heroes['Hero'],
        orientation='h',
        marker_color=MARVEL_RED,
        hovertemplate='<b>%{y}</b>: %{x} Spiele<extra></extra>',
    ), row=r_heroes, col=c_heroes)
    fig.update_yaxes(autorange='reversed', row=r_heroes, col=c_heroes)

    # 2. Aspekt-Donut
    aspect_colors_list = [ASPECT_COLORS.get(a, '#333333') for a in df_aspects['aspect']]
    fig.add_trace(go.Pie(
        labels=df_aspects['aspect'],
        values=df_aspects['count'],
        hole=0.6,
        marker=dict(colors=aspect_colors_list),
        textinfo='label+percent',
        hovertemplate='<b>%{label}</b>: %{value} (%{percent})<extra></extra>',
    ), row=r_asp_pie, col=c_asp_pie)

    # 3. Top 10 Szenarien (horizontaler Balken)
    fig.add_trace(go.Bar(
        x=top10_scenarios['count'],
        y=top10_scenarios['scenario'],
        orientation='h',
        marker_color='#5B2D8E',
        hovertemplate='<b>%{y}</b>: %{x} Spiele<extra></extra>',
    ), row=r_scen, col=c_scen)
    fig.update_yaxes(autorange='reversed', row=r_scen, col=c_scen)

    # 4. Gewinnrate (inkl. "Ohne Ergebnis" für nowinstats=1 oder kein Ergebnis)
    result_clean   = df_plays['result'].str.strip().str.lower()
    nowinstats_set = df_plays['nowinstats'].astype(str).str.strip() == '1'

    n_won   = ((result_clean == 'won')  & ~nowinstats_set).sum()
    n_lost  = ((result_clean == 'lost') & ~nowinstats_set).sum()
    n_other = nowinstats_set.sum()

    pie_labels = ['Gewonnen', 'Verloren', 'Ohne Ergebnis']
    pie_values = [n_won, n_lost, n_other]
    pie_colors = ['#4CAF50', '#F44336', '#9E9E9E']
    pie_pull   = [0.05, 0, 0]

    # Slices mit 0 ausblenden
    pie_labels, pie_values, pie_colors, pie_pull = zip(*(
        (l, v, c, p) for l, v, c, p in zip(pie_labels, pie_values, pie_colors, pie_pull)
        if v > 0
    ))

    fig.add_trace(go.Pie(
        labels=list(pie_labels),
        values=list(pie_values),
        marker=dict(colors=list(pie_colors)),
        pull=list(pie_pull),
        hovertemplate='<b>%{label}</b>: %{value} (%{percent})<extra></extra>',
    ), row=r_win_pie, col=c_win_pie)

    # 5. Aspekt-Präferenz Top-5-Helden (gestapelter Balken)
    top5 = df_heroes.sort_values('Count', ascending=False).head(5)['Hero'].tolist()
    df_top = df_hero_aspects[df_hero_aspects['Hero'].isin(top5)]
    pivot  = df_top.pivot_table(index='Hero', columns='Aspect', values='Count', fill_value=0)
    pivot['_total'] = pivot.sum(axis=1)
    pivot  = pivot.sort_values('_total', ascending=False).drop(columns='_total')

    for aspect in pivot.columns:
        heroes, counts = list(pivot.index), pivot[aspect].tolist()
        # Mobil waagerecht: senkrecht stehende Heldennamen ragen sonst ins nächste Diagramm
        fig.add_trace(go.Bar(
            name=aspect,
            x=counts if mobile else heroes,
            y=heroes if mobile else counts,
            orientation='h' if mobile else 'v',
            marker_color=ASPECT_COLORS.get(aspect, '#333333'),
            hovertemplate=(f'<b>%{{y}}</b> – {aspect}: %{{x}}<extra></extra>' if mobile else
                           f'<b>%{{x}}</b> – {aspect}: %{{y}}<extra></extra>'),
            showlegend=False,
        ), row=r_asp_bar, col=c_asp_bar)
    fig.update_layout(barmode='stack')

    # Farblegende als Untertitel statt als Plotly-Legende: die würde den Rand verändern
    # und auch die Einträge der Kreisdiagramme aufnehmen.
    entries = [f'<span style="color:{ASPECT_COLORS.get(a, "#333333")}">■</span> {a}'
               for a in pivot.columns]
    per_line = 4 if mobile else len(entries)
    legend = '<br>'.join('   '.join(entries[i:i + per_line])
                         for i in range(0, len(entries), per_line))
    fig.update_annotations(
        selector=dict(text='Aspekt-Präferenz der Top 5 Helden'),
        text=f'Aspekt-Präferenz der Top 5 Helden<br><span style="font-size:11px">{legend}</span>',
    )

    # 6. Spielaktivität über die Zeit (umschaltbar: Monatlich / Jährlich / Wöchentlich)
    df_plays['date'] = pd.to_datetime(df_plays['date'], errors='coerce')

    def compute_period(df, freq, sg_divisor=3):
        per = df.resample(freq, on='date').size().reset_index()
        per.columns = ['date', 'count']
        y = per['count'].values.astype(float)
        n = len(y)

        if n >= 5:
            raw = max(n // sg_divisor, 5)
            w = raw if raw % 2 == 1 else raw + 1
            w = min(w, n if n % 2 == 1 else n - 1)
            y_sm = np.maximum(savgol_filter(y, window_length=w, polyorder=2), 0)
        else:
            y_sm = y.copy()

        return per, y_sm

    per_m, sm_m = compute_period(df_plays, 'ME', sg_divisor=3)
    per_y, _    = compute_period(df_plays, 'YS', sg_divisor=2)
    per_w, sm_w = compute_period(df_plays, 'W',  sg_divisor=6)

    # Jährlich: erstes und letztes Jahr auf Ganzjahr hochrechnen
    EXTRAP_COLOR = '#42A5F5'
    y_raw_y   = per_y['count'].values.astype(float)
    y_mod_y   = y_raw_y.copy()
    mk_col_y  = ['#FF8C00'] * len(per_y)
    hover_y   = [f'{d.year}: {int(v)} Spiele'
                 for d, v in zip(per_y['date'], y_raw_y)]

    if len(per_y) >= 1:
        first_play = df_plays['date'].dropna().min()
        fy         = per_y['date'].iloc[0].year
        fy_end     = pd.Timestamp(f'{fy}-12-31')
        fy_active  = (fy_end - first_play).days + 1
        fy_total   = 366 if fy % 4 == 0 else 365
        y_mod_y[0] = round(y_raw_y[0] * fy_total / fy_active)
        mk_col_y[0] = EXTRAP_COLOR
        hover_y[0]  = (f'{fy}: {int(y_mod_y[0])} Spiele '
                       f'(hochgerechnet, Basis: {int(y_raw_y[0])} Partien in {fy_active} Tagen)')

    if len(per_y) > 1:
        today      = pd.Timestamp.today().normalize()
        ly         = per_y['date'].iloc[-1].year
        ly_start   = per_y['date'].iloc[-1]
        ly_elapsed = (today - ly_start).days + 1
        ly_total   = 366 if ly % 4 == 0 else 365
        y_mod_y[-1] = round(y_raw_y[-1] * ly_total / ly_elapsed)
        mk_col_y[-1] = EXTRAP_COLOR
        hover_y[-1]  = (f'{ly}: {int(y_mod_y[-1])} Spiele '
                        f'(hochgerechnet, Basis: {int(y_raw_y[-1])} Partien in {ly_elapsed} Tagen)')

    # Ausgleichskurve auf hochgerechneten Werten berechnen
    n_y = len(y_mod_y)
    if n_y >= 5:
        rw = max(n_y // 2, 5)
        wy = rw if rw % 2 == 1 else rw + 1
        wy = min(wy, n_y if n_y % 2 == 1 else n_y - 1)
        sm_y = np.maximum(savgol_filter(y_mod_y, window_length=wy, polyorder=2), 0)
    else:
        sm_y = y_mod_y.copy()

    n_base = len(fig.data)  # Anzahl Traces vor den Zeit-Traces

    def add_time_traces(per, y_sm, visible, fmt,
                        y_override=None, point_colors=None, hover_texts=None):
        y_plot = y_override if y_override is not None else per['count'].values.astype(float)
        mk_color = point_colors if point_colors is not None else '#FF8C00'
        if hover_texts is not None:
            hover_kw = dict(text=hover_texts,
                            hovertemplate='%{text}<extra></extra>')
        else:
            hover_kw = dict(hovertemplate=f'%{{x|{fmt}}}: %{{y}} Spiele<extra></extra>')

        fig.add_trace(go.Scatter(
            x=per['date'], y=y_plot,
            mode='lines+markers',
            marker=dict(color=mk_color, size=6),
            line=dict(color='#FF8C00', width=1),
            showlegend=False, visible=visible,
            **hover_kw,
        ), row=r_time, col=c_time)

        fig.add_trace(go.Scatter(
            x=per['date'], y=y_sm,
            mode='lines',
            line=dict(color=MARVEL_RED, width=2.5, dash='dash'),
            hovertemplate=f'%{{x|{fmt}}} Trend: %{{y:.1f}}<extra></extra>',
            showlegend=False, visible=visible,
        ), row=r_time, col=c_time)

    add_time_traces(per_m, sm_m, True,  '%b %Y')
    add_time_traces(per_y, sm_y, False, '%Y',
                    y_override=y_mod_y, point_colors=mk_col_y, hover_texts=hover_y)
    add_time_traces(per_w, sm_w, False, '%d.%m.%Y')

    def make_vis(active_idx):
        v = [True] * n_base
        for i in range(3):
            v.extend([i == active_idx] * 2)
        return v

    if mobile:
        # Platz für die Buttons zwischen Diagrammtitel und Plotfläche schaffen
        time_axis = next(fig.select_yaxes(row=r_time, col=c_time))
        y0, y1 = time_axis.domain
        time_axis.domain = [y0, y1 - 0.025]
        btn_x, btn_y = 0, y1
        btn_anchor = 'left'
    else:
        btn_x, btn_y = 0.565, 0.255
        btn_anchor = 'left'

    # --- Layout ---
    height = 2200 if mobile else 1200

    fig.update_layout(
        title=dict(text='Marvel Champions — Statistik-Dashboard', font=dict(size=18)),
        height=height,
        dragmode=False,
        showlegend=False,
        template='plotly_white',
        updatemenus=[dict(
            type='buttons',
            direction='right',
            x=btn_x,
            y=btn_y,
            xanchor=btn_anchor,
            yanchor='top',
            pad=dict(r=4, t=4),
            buttons=[
                dict(label='Monatlich',    method='update',
                     args=[{'visible': make_vis(0)}]),
                dict(label='Jährlich',     method='update',
                     args=[{'visible': make_vis(1)}]),
                dict(label='Wöchentlich',  method='update',
                     args=[{'visible': make_vis(2)}]),
            ],
            showactive=True,
            bgcolor='rgba(240,240,240,0.6)',
            bordercolor='rgba(180,180,180,0.6)',
            font=dict(size=11),
        )],
    )

    if mobile:
        # autoexpand=False: Plotly reserviert für updatemenus sonst einen rechten Rand in
        # Menübreite (314 von 390 px), übrig blieben 64 px Plotbreite. Der Platz für die
        # Heldennamen kommt stattdessen aus der verkürzten x-Domain der Balkendiagramme.
        fig.update_layout(
            title_font_size=15,
            margin=dict(l=34, r=14, t=90, b=50, autoexpand=False),
        )
        for r in (r_heroes, r_scen, r_asp_bar):
            fig.update_xaxes(domain=[0.42, 1], row=r, col=1)
            fig.update_yaxes(tickfont=dict(size=11), row=r, col=1)
        fig.update_yaxes(autorange='reversed', row=r_asp_bar, col=c_asp_bar)
        fig.update_annotations(font_size=14, x=0.5)
        # Beschriftung in den Ringen halten, außen würde sie am Rand abgeschnitten
        fig.update_traces(textposition='inside', selector=dict(type='pie'))

    return fig


if __name__ == '__main__':
    fig = build()
    output = 'dashboard.html'
    fig.write_html(output, include_plotlyjs='cdn')
    print(f'Gespeichert als: {output}')
    webbrowser.open(f'file:///{os.path.abspath(output)}')
