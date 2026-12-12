"""Ski touring page: the numbered tours from a Slovenian ski touring guidebook
map, plotted on the same OpenStreetMap/folium map used by the rest of this repo.

Input:  ski-touring-locations.json  (number, color, pixel position in the photo)
Output: build_outputs_folder/ski_touring.html      (page, linked from skiing_index.html)
        build_outputs_folder/ski_touring_map.html  (map shown in the page)

The photo is a two-page spread, so each page is georeferenced on its own with
a least-squares affine fit on towns and peaks that are visible on the map.
Positions are approximate (about 2-4 km).
"""
import json
from datetime import datetime, timedelta

import folium
import numpy as np

SPINE_X = 522  # book spine in the photo: left page x < SPINE_X

# (pixel x, pixel y, lat, lon) of reference points visible in the photo
LEFT_ANCHORS = {
    'Jôf di Montasio': (287, 292, 46.4386, 13.4336),
    'Triglav': (463, 325, 46.3783, 13.8367),
    'Tolmin': (418, 448, 46.1833, 13.7333),
    'Hermagor': (258, 198, 46.6269, 13.3672),
    'Villach': (478, 185, 46.6103, 13.8558),
    'Udine': (205, 522, 46.0637, 13.2356),
    'Spittal an der Drau': (334, 68, 46.7960, 13.4950),
}
RIGHT_ANCHORS = {
    'Jesenice': (530, 295, 46.4367, 14.0525),
    'Kranj': (664, 407, 46.2389, 14.3556),
    'Kamnik': (773, 405, 46.2259, 14.6121),
    'Škofja Loka': (613, 462, 46.1655, 14.3062),
    'Ljubljana': (752, 515, 46.0511, 14.5051),
    'Klagenfurt': (612, 160, 46.6247, 14.3053),
    'Grintovec': (714, 308, 46.3575, 14.5358),
}

COLORS = {'blue': '#1f78b4', 'red': '#c8323c', 'black': '#2b2b2b'}
COLOR_LABELS = {'blue': 'Easy', 'red': 'Medium', 'black': 'Difficult'}


def fit_affine(anchors):
    A = np.array([[x, y, 1] for x, y, _, _ in anchors.values()], float)
    b = np.array([[lat, lon] for _, _, lat, lon in anchors.values()], float)
    M, *_ = np.linalg.lstsq(A, b, rcond=None)
    return M


def georeference(points):
    left, right = fit_affine(LEFT_ANCHORS), fit_affine(RIGHT_ANCHORS)
    for p in points:
        x, y = p['px']
        lat, lon = np.array([x, y, 1]) @ (left if x < SPINE_X else right)
        p['lat'], p['lon'] = round(float(lat), 5), round(float(lon), 5)
    return points


def number_icon(n, color, uncertain):
    border = '2px dashed #ffd400' if uncertain else '2px solid white'
    size = 26 if n < 100 else 30
    html = (f'<div style="background:{COLORS[color]};color:white;border:{border};'
            f'border-radius:50%;width:{size}px;height:{size}px;line-height:{size - 4}px;'
            f'text-align:center;font:bold 12px Arial,sans-serif;'
            f'box-shadow:0 1px 3px rgba(0,0,0,.5);">{n}</div>')
    return folium.DivIcon(html=html, icon_size=(size, size), icon_anchor=(size // 2, size // 2))


def build_map(points, html_filename):
    m = folium.Map(location=[46.4, 13.95], tiles='OpenStreetMap', zoom_start=9)
    groups = {c: folium.FeatureGroup(name=f'{c.capitalize()} ({COLOR_LABELS[c].lower()})').add_to(m) for c in COLORS}

    for p in points:
        note = p.get('note')
        yr_link = f"https://www.yr.no/en/forecast/daily-table/{p['lat']:.4f},{p['lon']:.4f}"
        popup = (f"<b>Tour {p['n']}</b> ({p['color']} &ndash; {COLOR_LABELS[p['color']].lower()})<br>{p['lat']:.4f}, {p['lon']:.4f}"
                 f"<br><a href='{yr_link}' target='_blank'>Weather (yr.no)</a>"
                 + (f"<br><i>{note}</i>" if note else ''))
        folium.Marker(
            location=[p['lat'], p['lon']],
            icon=number_icon(p['n'], p['color'], bool(note)),
            popup=folium.Popup(popup, max_width=250),
            tooltip=f"#{p['n']}",
        ).add_to(groups[p['color']])

    counts = {c: sum(p['color'] == c for p in points) for c in COLORS}
    legend = f"""
    <div style="position:fixed;bottom:20px;left:10px;z-index:9999;background:white;
                padding:8px 10px;border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.4);
                font:13px Arial,sans-serif;max-width:230px;">
      <b>Ski tours</b><br>
      <span style="color:{COLORS['blue']}">&#9679;</span> Easy ({counts['blue']})&nbsp;
      <span style="color:{COLORS['red']}">&#9679;</span> Medium ({counts['red']})&nbsp;
      <span style="color:{COLORS['black']}">&#9679;</span> Difficult ({counts['black']})<br>
      <span style="font-size:11px;color:#555">Positions read from a photo: approx. &plusmn;2&ndash;4 km.
      Dashed yellow border = number/position uncertain.</span>
    </div>"""
    m.get_root().html.add_child(folium.Element(legend))
    folium.LayerControl(collapsed=True).add_to(m)
    m.save(html_filename)


def build_page(points, html_filename, map_filename):
    rows = []
    for p in sorted(points, key=lambda p: p['n']):
        lat, lon = p['lat'], p['lon']
        dot = f"<span style='color:{COLORS[p['color']]};font-size:1.2em'>&#9679;</span>"
        links = (f"<a href='https://www.yr.no/en/forecast/daily-table/{lat:.4f},{lon:.4f}' target='_blank'>Yr</a> "
                 f"<a href='https://www.google.com/maps/place/{lat:.4f},{lon:.4f}' target='_blank'>Maps</a>")
        rows.append(f"<tr><td>{p['n']}</td><td data-v='{p['color']}'>{dot} {COLOR_LABELS[p['color']]}</td>"
                    f"<td>{lat:.4f}, {lon:.4f}</td><td>{links}</td><td class='note'>{p.get('note', '')}</td></tr>")
    updated = (datetime.now() + timedelta(hours=2)).strftime('%d/%m/%Y %H:%M')
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Ski touring in Slovenia - Ski Weather</title>
<style>
*, *::before, *::after {{ box-sizing: border-box; }}
html, body {{ width:100%; max-width:100%; overflow-x:hidden; }}
body {{ font-family:-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
       margin:0; padding:14px 16px; background:#fafafa; color:#263238; }}
.header-card {{ background:#fff; border-radius:10px; box-shadow:0 1px 4px rgba(0,0,0,.15); padding:16px 20px; margin-bottom:14px; }}
.header-card h1 {{ margin:0 0 8px; font-size:1.4rem; }}
.header-card p {{ margin:0; color:#555; font-size:.9rem; line-height:1.6; }}
.feature-btn {{ display:inline-block; margin-top:12px; padding:8px 14px; background:#37474f; color:#fff;
               text-decoration:none; border-radius:6px; font-size:.85rem; }}
.map-frame {{ width:100%; height:70vh; border:0; border-radius:10px; box-shadow:0 1px 4px rgba(0,0,0,.2); }}
.table-wrapper {{ width:100%; max-height:75vh; overflow:auto; -webkit-overflow-scrolling:touch; margin:14px 0;
                 border-radius:10px; box-shadow:0 1px 4px rgba(0,0,0,.2); }}
.myTable {{ background:#f7f7f7; border-collapse:collapse; font-size:13px; white-space:nowrap; width:100%; }}
.myTable td, .myTable th {{ padding:6px 8px; border:1px solid #ddd; }}
.myTable th {{ position:sticky; top:0; z-index:2; background:#37474f; color:#fff; border-color:#263238; cursor:pointer; user-select:none; }}
.myTable td.note {{ white-space:normal; font-size:11px; color:#607d8b; }}
</style>
</head>
<body>
<div class="header-card">
  <h1>Ski touring in Slovenia</h1>
  <p>
    {len(points)} tours from a ski touring guidebook map: Julian Alps, Karavanke and Kamnik-Savinja Alps.
    <br>Colour = difficulty as in the book. Positions were read from a photo of the map, so they are approximate (about 2&ndash;4 km).
    <br>Updated on {updated}
  </p>
  <a class="feature-btn" href="skiing_index.html">&larr; Ski weather</a>
  <a class="feature-btn" href="snow.html">❄️ How&#39;s the snow?</a>
</div>
<iframe class="map-frame" src="{map_filename}"></iframe>
<div class="table-wrapper">
<table class="myTable" id="tourTable">
<tr><th onclick="sortTable(0)">#</th><th onclick="sortTable(1)">Difficulty</th><th>Location</th><th>Links</th><th>Note</th></tr>
{chr(10).join(rows)}
</table>
</div>
<script>
function sortTable(col) {{
  const t = document.getElementById('tourTable');
  const rows = Array.from(t.rows).slice(1);
  const order = {{blue: 0, red: 1, black: 2}};
  const key = r => col === 0 ? +r.cells[0].textContent : order[r.cells[1].dataset.v] * 1000 + +r.cells[0].textContent;
  const asc = t.dataset.sort !== col + 'a';
  rows.sort((a, b) => asc ? key(a) - key(b) : key(b) - key(a));
  rows.forEach(r => t.tBodies[0].appendChild(r));
  t.dataset.sort = col + (asc ? 'a' : 'd');
}}
</script>
</body>
</html>
"""
    with open(html_filename, 'w', encoding='utf-8') as f:
        f.write(html)


def run():
    with open('ski-touring-locations.json') as f:
        data = json.load(f)
    points = georeference(data['points'])
    build_map(points, 'build_outputs_folder/ski_touring_map.html')
    build_page(points, 'build_outputs_folder/ski_touring.html', 'ski_touring_map.html')
    print(f'[ski touring] {len(points)} tours written to build_outputs_folder/ski_touring.html')


if __name__ == '__main__':
    run()
