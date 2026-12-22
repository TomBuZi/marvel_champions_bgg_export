import json
import os
import webbrowser
import numpy as np
import pandas as pd
import plotly.graph_objects as go

CONFIG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config")

def load_config(filename):
    with open(os.path.join(CONFIG_DIR, filename), encoding="utf-8") as f:
        return json.load(f)

SCENARIOS    = load_config("scenarios.json")  # Reihenfolge beibehalten
HEROES       = load_config("heroes.json")
HERO_ALIASES = load_config("hero_aliases.json")

# Kanonische Heldennamen (Dual-Identity-Aliase zusammengefasst)
ALL_HEROES = {HERO_ALIASES.get(h, h) for h in HEROES}


def _load_pivot():
    """Vollständige Matrix: alle Helden × alle Szenarien, auch ohne Partien.

    Nicht gespielte Helden bzw. Szenarien bleiben als leere Zeile/Spalte sichtbar,
    damit erkennbar ist, was noch offen ist.  Die Achsen sind die Vereinigung aus
    Konfiguration und Daten, damit nichts verloren geht, was in den CSVs steht,
    aber (noch) nicht konfiguriert ist.
    """
    df = pd.read_csv('heroes_scenarios.csv', sep=';')
    pivot = df.pivot_table(index='Hero', columns='Scenario', values='Count', aggfunc='sum', fill_value=0)

    scenario_cols = list(SCENARIOS) + [s for s in pivot.columns if s not in SCENARIOS]
    pivot = pivot.reindex(columns=scenario_cols, fill_value=0)

    hero_rows = sorted(ALL_HEROES | set(pivot.index))
    pivot = pivot.reindex(index=hero_rows, fill_value=0)
    return pivot


def _load_results():
    """Gibt dict {(hero, scenario): (win, loss, incomplete)} zurück."""
    try:
        df = pd.read_csv('heroes_scenarios_results.csv', sep=';')
    except FileNotFoundError:
        return {}
    result = {}
    for _, row in df.iterrows():
        result[(row['Hero'], row['Scenario'])] = (
            int(row['Win']), int(row['Loss']), int(row['Incomplete'])
        )
    return result


def _fmt_result(total, w, l, i):
    """Formatiert Zellentext: N[W/L/I], N[W/L] oder N[N]."""
    if total == 0:
        return ''
    if i > 0:
        return f'{total}[{w}/{l}/{i}]'
    if l > 0:
        return f'{total}[{w}/{l}]'
    return f'{total}[{total}]'


def _heat_color(v, max_v):
    if v <= 0 or max_v <= 0:
        return '#ffffff'
    t = min(v / max_v, 1.0)
    r = 255
    g = int(255 * (1 - t * 0.8))
    b = int(255 * (1 - t))
    return f'rgb({r},{g},{b})'


def build_table_html():
    """Sortierbare HTML-Tabelle mit sticky Row/Column-Headern."""
    pivot     = _load_pivot()
    results   = _load_results()
    heroes    = list(pivot.index)
    scenarios = list(pivot.columns)
    values    = [[int(v) for v in row] for row in pivot.values.tolist()]
    max_v     = max(max(row) for row in values) if values else 1

    # Zellentexte mit W/L/I-Aufschlüsselung
    labels = []
    for hero in heroes:
        row_labels = []
        for scenario in scenarios:
            total = pivot.at[hero, scenario]
            w, l, i = results.get((hero, scenario), (0, 0, 0))
            row_labels.append(_fmt_result(total, w, l, i))
        labels.append(row_labels)

    heroes_js    = json.dumps(heroes,    ensure_ascii=False)
    scenarios_js = json.dumps(scenarios, ensure_ascii=False)
    values_js    = json.dumps(values)
    labels_js    = json.dumps(labels)

    return f"""<div style="padding:8px;font-size:12px;color:#555">
  Zahl = Partien, in Klammern [Siege/Niederlagen/Unvollst&auml;ndig]:
  <b>2[2]</b> alle gewonnen &middot; <b>3[2/1]</b> 2 Siege, 1 Niederlage &middot;
  <b>3[1/1/1]</b> zus&auml;tzlich 1 unvollst&auml;ndig
</div>
<div class="sticky-table-wrap" style="max-height:calc(100vh - 130px)">
  <table class="sticky-table" id="viz3-crosstable"></table>
</div>
<script>
(function() {{
  var heroes    = {heroes_js};
  var scenarios = {scenarios_js};
  var values    = {values_js};
  var labels    = {labels_js};
  var maxV      = {int(max_v)};
  var state     = {{type: null, idx: -1}};

  function heatColor(v) {{
    if (v <= 0) return '#ffffff';
    var t = Math.min(v / maxV, 1.0);
    return 'rgb(255,' + Math.round(255*(1-t*0.8)) + ',' + Math.round(255*(1-t)) + ')';
  }}

  function render() {{
    var hi = heroes.map(function(_,i){{return i;}});
    var si = scenarios.map(function(_,i){{return i;}});
    if (state.type==='col') hi.sort(function(a,b){{return values[b][state.idx]-values[a][state.idx];}});
    if (state.type==='row') si.sort(function(a,b){{return values[state.idx][b]-values[state.idx][a];}});

    var h = '<thead><tr><th class="tbl-corner">Held / Szenario</th>';
    si.forEach(function(s) {{
      var act = state.type==='col' && state.idx===s;
      h += '<th class="tbl-col'+(act?' tbl-sort-active':'')+'" onclick="Viz3Sort.col('+s+')">'
           + scenarios[s] + (act?' \u2193':'') + '</th>';
    }});
    h += '</tr></thead><tbody>';
    hi.forEach(function(r) {{
      var act = state.type==='row' && state.idx===r;
      h += '<tr><th class="tbl-row'+(act?' tbl-sort-active':'')+'" onclick="Viz3Sort.row('+r+')">'
           + heroes[r] + (act?' \u2193':'') + '</th>';
      si.forEach(function(s) {{
        var v = values[r][s];
        h += '<td style="background:'+heatColor(v)+'">' + labels[r][s] + '</td>';
      }});
      h += '</tr>';
    }});
    h += '</tbody>';
    document.getElementById('viz3-crosstable').innerHTML = h;
  }}

  window.Viz3Sort = {{
    col: function(i) {{
      state = (state.type==='col'&&state.idx===i) ? {{type:null,idx:-1}} : {{type:'col',idx:i}};
      render();
    }},
    row: function(i) {{
      state = (state.type==='row'&&state.idx===i) ? {{type:null,idx:-1}} : {{type:'row',idx:i}};
      render();
    }}
  }};
  render();
}})();
</script>"""


def build():
    # --- Daten laden ---
    pivot = _load_pivot()

    heroes    = list(pivot.index)
    scenarios = list(pivot.columns)

    row_height = 26
    fig_height = max(500, len(heroes) * row_height + 150)

    z_raw = pivot.values.astype(float)
    z_raw[z_raw == 0] = np.nan
    text = [[str(int(v)) if not np.isnan(v) else '' for v in row] for row in z_raw]

    heatmap = go.Heatmap(
        z=z_raw,
        x=scenarios,
        y=heroes,
        text=text,
        customdata=text,
        texttemplate='%{text}',
        textfont=dict(size=11, color='black'),
        colorscale='YlOrRd',
        showscale=True,
        colorbar=dict(title='Partien', thickness=15),
        hovertemplate='<b>%{y}</b> vs <b>%{x}</b>: %{customdata} Partien<extra></extra>',
    )

    fig = go.Figure(data=[heatmap])

    fig.update_layout(
        title=dict(text='Helden \u00d7 Szenarien \u2014 Kreuztabelle', font=dict(size=16)),
        height=fig_height,
        dragmode=False,
        margin=dict(l=10, r=10, t=60, b=10),
    )

    return fig


if __name__ == '__main__':
    fig = build()
    output = 'hero_scenario_matrix.html'
    fig.write_html(output, include_plotlyjs='cdn', full_html=True)
    print(f'Gespeichert als: {output}')
    webbrowser.open(f'file:///{os.path.abspath(output)}')
