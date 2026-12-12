"""Plot the numbered markers read off a guidebook map photo on the same
OpenStreetMap/folium map used by the rest of this repo.

Input:  book-map-points.json  (number, color, pixel position in the photo)
Output: build_outputs_folder/book_map.html

The photo is a two-page spread, so each page is georeferenced on its own with
a least-squares affine fit on towns and peaks that are visible on the map.
Positions are approximate (about 2-4 km).
"""
import json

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
    groups = {c: folium.FeatureGroup(name=f'{c.capitalize()} markers').add_to(m) for c in COLORS}

    for p in points:
        note = p.get('note')
        yr_link = f"https://www.yr.no/en/forecast/daily-table/{p['lat']:.4f},{p['lon']:.4f}"
        popup = (f"<b>#{p['n']}</b> ({p['color']})<br>{p['lat']:.4f}, {p['lon']:.4f}"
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
      <b>Guidebook markers</b><br>
      <span style="color:{COLORS['blue']}">&#9679;</span> Blue ({counts['blue']})&nbsp;
      <span style="color:{COLORS['red']}">&#9679;</span> Red ({counts['red']})&nbsp;
      <span style="color:{COLORS['black']}">&#9679;</span> Black ({counts['black']})<br>
      <span style="font-size:11px;color:#555">Positions read from a photo: approx. &plusmn;2&ndash;4 km.
      Dashed yellow border = number/position uncertain.</span>
    </div>"""
    m.get_root().html.add_child(folium.Element(legend))
    folium.LayerControl(collapsed=True).add_to(m)
    m.save(html_filename)


if __name__ == '__main__':
    with open('book-map-points.json') as f:
        data = json.load(f)
    points = georeference(data['points'])
    build_map(points, 'build_outputs_folder/book_map.html')
    print(f'{len(points)} markers written to build_outputs_folder/book_map.html')
