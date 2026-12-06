"""Generate build_outputs_folder/snow.html - "How's the snow?" page.

Ski counterpart of generate_dryness_html.py: an hour-by-hour model of the snow
surface (fresh snow, thaw/slush, refreeze/ice) at each resort's mid-mountain
altitude, driven by Open-Meteo hourly data (past 5 days + next 8), reported for
the morning and the afternoon of each day. run() also returns the weekend
verdict, which generate_crag_weather_html.py feeds into the ski ranking score.

Run:  python generate_snow_html.py            (live data)
      python generate_snow_html.py --sample   (synthetic weather, for offline preview)
"""
import json
import math
import random
import sys
import time
from datetime import datetime, timedelta
from html import escape

import requests

from generate_dryness_html import DAYS, TIMEZONE, fmt_drive, local_now, sun_factor

LOCATIONS_FILE = 'skiing-locations.json'
PROFILES_FILE = 'resort-profiles.json'
OUTPUT_FILE = 'build_outputs_folder/snow.html'
PAST_DAYS = 5
FORECAST_DAYS = 8        # reaches next weekend's Sunday even when run on a Sunday
# (label, hour the surface is reported at, hours whose wind/visibility count)
HALVES = (('AM', 10, range(9, 13)), ('PM', 14, range(12, 17)))
GUST_CLOSING = 17        # m/s (~60 km/h) - exposed lifts start closing
GUST_WINDY = 12          # m/s (~45 km/h)
POWDER_CM = 10

HOURLY_VARS = ['temperature_2m', 'snowfall', 'rain', 'wind_speed_10m', 'wind_gusts_10m',
               'cloud_cover_low', 'visibility', 'shortwave_radiation']

STATES = {
    'powder': ('❄️', 'Powder'),
    'good':   ('✅', 'Good'),
    'soft':   ('🌤️', 'Soft'),
    'firm':   ('🟦', 'Firm'),
    'slush':  ('💦', 'Slushy'),
    'icy':    ('🧊', 'Icy'),
}


# ---------------------------------------------------------------- inputs

def load_resorts():
    with open(LOCATIONS_FILE) as f:
        locations = json.load(f)
    try:
        with open(PROFILES_FILE) as f:
            profiles = json.load(f)
    except FileNotFoundError:
        profiles = {}
    defaults = {'elevation': None, 'aspect': None}
    defaults.update(profiles.get('_defaults', {}))
    resorts = {}
    for name, loc in locations.items():
        p = dict(defaults)
        p.update(profiles.get(name, {}))
        resorts[name] = {**loc, 'profile': p}
    return resorts


def _fetch(names, resorts, with_elevation):
    lats = ','.join(str(round(resorts[n]['location'][0], 4)) for n in names)
    lons = ','.join(str(round(resorts[n]['location'][1], 4)) for n in names)
    url = ('https://api.open-meteo.com/v1/forecast'
           f'?latitude={lats}&longitude={lons}'
           f'&hourly={",".join(HOURLY_VARS)}'
           f'&past_days={PAST_DAYS}&forecast_days={FORECAST_DAYS}'
           f'&wind_speed_unit=ms&timezone={TIMEZONE}')
    if with_elevation:
        url += '&elevation=' + ','.join(str(resorts[n]['profile']['elevation']) for n in names)
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=60,
                             headers={'User-Agent': 'crag-weather/1.0 (github.com/paitty/crag-weather)'})
            r.raise_for_status()
            data = r.json()
            if isinstance(data, dict):
                data = [data]
            return {n: d['hourly'] for n, d in zip(names, data)}
        except Exception as e:
            print(f'[snow] open-meteo attempt {attempt+1} failed: {e}')
            time.sleep(5)
    raise RuntimeError('Open-Meteo unreachable')


def fetch_weather(resorts):
    # Open-Meteo needs an elevation for every location in a request, so resorts
    # without one go in a second request that uses its own terrain model.
    with_elevation = [n for n in resorts if resorts[n]['profile']['elevation']]
    without = [n for n in resorts if not resorts[n]['profile']['elevation']]
    weather = {}
    if with_elevation:
        weather.update(_fetch(with_elevation, resorts, True))
    if without:
        weather.update(_fetch(without, resorts, False))
    return weather


def sample_weather(resorts):
    """Synthetic but plausible mountain weather, one scenario per resort in turn,
    so the page can be previewed offline."""
    start = local_now().replace(minute=0, second=0, microsecond=0, hour=0) - timedelta(days=PAST_DAYS)
    n_hours = (PAST_DAYS + FORECAST_DAYS) * 24
    hours = [start + timedelta(hours=h) for h in range(n_hours)]
    now_i = PAST_DAYS * 24 + local_now().hour
    scenarios = ['powder', 'icy', 'spring', 'windy', 'calm']
    out = {}
    for i, name in enumerate(resorts):
        rnd = random.Random(i)
        scenario = scenarios[i % len(scenarios)]
        base = rnd.uniform(-9, -4)
        storm_at = now_i - rnd.randint(18, 40)   # recent snowfall
        storm_cm = {'powder': 30, 'windy': 15}.get(scenario, rnd.choice([0, 0, 3]))
        thaw_at = now_i - rnd.randint(40, 60)
        future_storm = now_i + rnd.randint(60, 120) if rnd.random() < 0.5 else None
        h = {k: [] for k in HOURLY_VARS}
        h['time'] = [t.strftime('%Y-%m-%dT%H:%M') for t in hours]
        for j, t in enumerate(hours):
            day = max(0.0, math.sin(math.pi * (t.hour - 6) / 12)) if 6 <= t.hour <= 18 else 0.0
            temp = base + 6 * day + rnd.uniform(-1, 1)
            if scenario == 'spring':
                temp = -3 + 11 * day + rnd.uniform(-1, 1)
            snow = rain = 0.0
            cloud = rnd.uniform(0, 30)
            gust = rnd.uniform(3, 9)
            if storm_cm and storm_at <= j < storm_at + 12:
                snow, cloud, temp = storm_cm / 12, 95, min(temp, -4)
            if future_storm and future_storm <= j < future_storm + 10:
                snow, cloud, temp = 2.0, 95, min(temp, -3)
            if scenario == 'icy' and thaw_at <= j < thaw_at + 18:
                temp = 4 + 2 * day
                rain = 0.6 if j < thaw_at + 8 else 0.0
                cloud = 90
            if scenario == 'windy' and j >= now_i + 24:
                gust = rnd.uniform(15, 24)
            h['temperature_2m'].append(round(temp, 1))
            h['snowfall'].append(round(snow, 2))
            h['rain'].append(round(rain, 1))
            h['wind_speed_10m'].append(round(gust * 0.6, 1))
            h['wind_gusts_10m'].append(round(gust, 1))
            h['cloud_cover_low'].append(round(cloud))
            h['visibility'].append(800 if cloud > 90 else 20000)
            h['shortwave_radiation'].append(round(0 if cloud > 80 else 550 * day * rnd.uniform(0.7, 1)))
        out[name] = h
    return out


# ---------------------------------------------------------------- model

def _value(hourly, var, i, default):
    series = hourly.get(var)
    if not series or series[i] is None:
        return default
    return series[i]


def run_model(hourly, profile):
    """Hour-by-hour state of the snow surface.

    fresh (cm): new snow on top - added by snowfall, settles over time,
                packed/blown away by wind, ruined by rain and warmth.
    wet (0-1):  liquid water in the surface - from air above 0 C, sun on the
                slope's aspect, and rain. High = slush.
    ice (0-1):  crust from wet snow refreezing - covered by new snow,
                softened by the next melt, slowly broken up by grooming.
    """
    fresh = wet = ice = 0.0
    wet_event = None      # the thaw / rain / sun spell that put water into the surface
    ice_cause = ''
    rows = []
    for i, ts in enumerate(hourly['time']):
        t = datetime.fromisoformat(ts)
        temp = _value(hourly, 'temperature_2m', i, 0.0)
        snow = _value(hourly, 'snowfall', i, 0.0)
        rain = _value(hourly, 'rain', i, 0.0)
        wind = _value(hourly, 'wind_speed_10m', i, 0.0)
        gust = _value(hourly, 'wind_gusts_10m', i, wind)
        cloud = _value(hourly, 'cloud_cover_low', i, 0.0)
        vis = _value(hourly, 'visibility', i, None)
        sw = _value(hourly, 'shortwave_radiation', i, 0.0)

        if snow > 0:
            fresh += snow
            ice = max(0.0, ice - snow / 5)        # ~5 cm covers a crust
            wet = max(0.0, wet - snow / 5)
        if rain > 0.1:
            wet = min(1.0, wet + 0.3 * rain)
            fresh *= 0.5

        melt = 0.0
        if temp > 0:
            melt += 0.03 * temp
        if temp > -1:                             # winter sun barely melts cold snow
            melt += 0.0002 * sw * sun_factor(profile['aspect'], t.hour)
        if rain > 0.1 or melt > 0:
            if wet_event is None or t - wet_event['last'] > timedelta(hours=12):
                wet_event = {'start': t, 'last': t, 'peak': temp, 'rain': 0.0, 'refreeze': 0.0}
            wet_event['last'] = t
            wet_event['peak'] = max(wet_event['peak'], temp)
            wet_event['rain'] += rain
        if melt > 0:
            wet = min(1.0, wet + melt)
            ice = max(0.0, ice - melt)            # crust softens into spring snow
            fresh *= max(0.0, 1 - 2 * melt)       # warm powder turns heavy
        elif temp < 0 and wet > 0:
            # a lightly softened surface refreezes firm; only a real thaw or rain
            # leaves enough water to turn into ice
            frozen = min(wet, 0.05 * -temp)
            wet -= frozen
            ice = min(1.0, ice + frozen)
            if wet_event:
                wet_event['refreeze'] = min(wet_event['refreeze'], temp)
                ice_cause = describe_crust(wet_event)
        if melt == 0 and snow == 0:
            ice *= 0.99                           # grooming slowly breaks up the crust
        if ice < 0.05:
            ice_cause = ''

        fresh *= 0.985                            # settling
        if wind >= 8:
            fresh *= 0.9                          # wind-packed / blown off

        rows.append({'time': t, 'temp': temp, 'snow': snow, 'rain': rain, 'gust': gust,
                     'cloud': cloud, 'vis': vis, 'fresh': fresh, 'wet': wet, 'ice': ice,
                     'ice_cause': ice_cause})
    return rows


def describe_crust(event):
    if event['rain'] >= 1:
        what = f"{event['rain']:.0f} mm rain"
    elif event['peak'] > 0.5:
        what = f"thaw to {event['peak']:+.0f}°"
    else:
        what = 'sun'
    return f"crust from {what} {DAYS[event['start'].weekday()]}, refroze at {event['refreeze']:.0f}°"


def surface_state(r):
    if r['wet'] >= 0.5:
        return 'slush'
    if r['fresh'] >= POWDER_CM:
        return 'powder'
    if r['ice'] >= 0.6:
        return 'icy'
    if r['ice'] >= 0.3:
        return 'firm'
    if r['wet'] >= 0.2:
        return 'soft'
    return 'good'


def surface_score(r):
    """0-100, changing gradually with the surface so a slightly warmer thaw
    costs a few points, not a jump from good to icy. Packed snow is 80, up to
    100 with 10 cm of powder, down to 30 for a full ice crust or deep slush."""
    score = 80.0
    if r['fresh'] > 3:
        score += min(20.0, (r['fresh'] - 3) * 20 / (POWDER_CM - 3))
    score -= 50 * r['ice']
    wet = r['wet']
    score -= 20 * wet if wet <= 0.5 else 10 + 60 * (wet - 0.5)
    return score


def explain(rows, i):
    now = rows[i]['time']
    past72 = [r for r in rows[:i + 1] if r['time'] > now - timedelta(hours=72)]
    snow72 = sum(r['snow'] for r in past72)
    rain72 = sum(r['rain'] for r in past72)
    tmax48 = max(r['temp'] for r in past72 if r['time'] > now - timedelta(hours=48))
    bits = [f'{snow72:.0f} cm new in 72h' if snow72 >= 1 else 'no new snow in 72h']
    if rain72 >= 1:
        bits.append(f'{rain72:.0f} mm rain in 72h')
    if tmax48 > 0.5:
        bits.append(f'thaw to {tmax48:+.0f}° in 48h')
    bits.append(f'{rows[i]["temp"]:.0f}° at {now.hour}:00')
    return ', '.join(bits), snow72


def half_verdict(rows, index, day, hour, window):
    i = index.get(day.replace(hour=hour))
    if i is None:
        return None
    state = surface_state(rows[i])
    emoji, label = STATES[state]
    score = surface_score(rows[i])
    hours = [rows[index[day.replace(hour=h)]] for h in window if day.replace(hour=h) in index] or [rows[i]]
    flags = []
    gust = max(r['gust'] for r in hours)
    if gust >= GUST_CLOSING:
        flags.append(('💨', f'gusts {gust * 3.6:.0f} km/h - lifts may close'))
        score -= 30
    elif gust >= GUST_WINDY:
        flags.append(('💨', f'windy on top ({gust * 3.6:.0f} km/h)'))
        score -= 10
    cloud = sum(r['cloud'] for r in hours) / len(hours)
    snowing = sum(r['snow'] for r in hours) / len(hours)
    vis = [r['vis'] for r in hours if r['vis'] is not None]
    if cloud >= 75 or snowing >= 0.5 or (vis and min(vis) < 1000):
        flags.append(('🌫️', 'flat light / poor visibility'))
        score -= 15
    tmin = min(r['temp'] for r in hours)
    if tmin <= -15:
        flags.append(('🥶', f'very cold ({tmin:.0f}°)'))
        score -= 5
    why, _ = explain(rows, i)
    if state in ('firm', 'icy') and rows[i]['ice_cause']:
        why = rows[i]['ice_cause'] + ', ' + why
    return {'state': state, 'emoji': emoji, 'label': label, 'score': round(max(0, min(100, score))),
            'why': why, 'flags': flags}


# ---------------------------------------------------------------- weekend / ranking

def weekend_days():
    """Same weekend as the ski ranking: next Saturday on or after today, or the
    following one when today is Sunday (see get_reference_date)."""
    ref = local_now().replace(minute=0, second=0, microsecond=0, hour=0)
    if ref.weekday() == 6:
        ref += timedelta(days=1)
    sat = ref + timedelta(days=(5 - ref.weekday()) % 7)
    return [sat, sat + timedelta(days=1)]


def build_rows(resorts, weather):
    today = local_now().replace(minute=0, second=0, microsecond=0, hour=0)
    check_days = [today + timedelta(days=d) for d in range(FORECAST_DAYS)]
    result = []
    for name, resort in resorts.items():
        if name not in weather:
            continue
        rows = run_model(weather[name], resort['profile'])
        index = {r['time']: i for i, r in enumerate(rows)}
        cells = [[half_verdict(rows, index, d, hour, window) for _, hour, window in HALVES]
                 for d in check_days]
        now_i = index.get(local_now().replace(minute=0, second=0, microsecond=0))
        snow72 = explain(rows, now_i)[1] if now_i is not None else 0
        result.append({'name': name, 'resort': resort, 'cells': cells, 'snow72': snow72})
    return check_days, result


def weekend_quality(check_days, resort_rows):
    """name -> weekend verdict: mean score of Sat/Sun mornings and afternoons,
    the four half-day icons, and a tooltip."""
    weekend = weekend_days()
    out = {}
    for row in resort_rows:
        halves = []
        for d in weekend:
            if d not in check_days:
                continue
            for (label, _, _), v in zip(HALVES, row['cells'][check_days.index(d)]):
                if v:
                    halves.append((f'{DAYS[d.weekday()]} {label}', v))
        if not halves:
            continue
        score = round(sum(v['score'] for _, v in halves) / len(halves))
        icons = ''.join(v['emoji'] for _, v in halves)
        why = ' · '.join(f'{when}: {v["label"]}' + ''.join(f' {e}' for e, _ in v['flags'])
                         for when, v in halves)
        out[row['name']] = {'score': score, 'icons': icons, 'why': why}
    return out


# ---------------------------------------------------------------- page

def render(check_days, resort_rows, quality, source_note):
    weekend = weekend_days()
    resort_rows.sort(key=lambda r: (-quality.get(r['name'], {'score': -1})['score'],
                                    r['resort'].get('Distance', 0)))
    best = resort_rows[0]['name'] if resort_rows and resort_rows[0]['name'] in quality else None
    updated = local_now().strftime('%d/%m/%Y %H:%M')
    n = len(check_days)

    head_days = ''.join(
        f'<th onclick="sortTable({i+1})" class="{"wk" if d in weekend else ""}">'
        f'{DAYS[d.weekday()]} {d.day}.</th>' for i, d in enumerate(check_days))

    body = []
    for row in resort_rows:
        resort, name = row['resort'], row['name']
        lat, lon = resort['location']
        tds = [f'<td><b>{escape(name)}</b></td>']
        for d, halves in zip(check_days, row['cells']):
            wk = ' wk' if d in weekend else ''
            present = [v for v in halves if v]
            if not present:
                tds.append(f'<td class="na{wk}" data-sort="-1">–</td>')
                continue
            avg = round(sum(v['score'] for v in present) / len(present))
            blocks = []
            for (label, _, _), v in zip(HALVES, halves):
                if not v:
                    continue
                flags = ''.join(f'<span title="{escape(text)}">{e}</span>' for e, text in v['flags'])
                tip = v['why'] + ''.join(f' · {text}' for _, text in v['flags'])
                blocks.append(f'<div class="half {v["state"]}" title="{escape(tip)}">'
                              f'<span class="hl">{label}</span> {v["emoji"]} {v["label"]} <b>{v["score"]}</b> {flags}</div>')
            first = present[0]
            tds.append(f'<td class="day{wk}" data-sort="{avg}">{"".join(blocks)}'
                       f'<div class="why">{escape(first["why"])}</div></td>')
        dist = resort.get('Distance', 0)
        elevation = resort['profile']['elevation']
        tds.append(f'<td data-sort="{row["snow72"]:.1f}">{row["snow72"]:.0f} cm</td>')
        tds.append(f'<td data-sort="{elevation or 0}">{f"{elevation} m" if elevation else "–"}</td>')
        tds.append(f'<td data-sort="{dist}">{fmt_drive(dist)}</td>')
        links = []
        if resort.get('skiresort'):
            links.append(f'<a href="https://www.skiresort.com/en/ski-resort/{resort["skiresort"]}/snow-report/" target="_blank">Snow report</a>')
        links.append(f'<a href="https://www.yr.no/en/forecast/daily-table/{str(lat)[:6]}, {str(lon)[:6]}" target="_blank">Yr</a>')
        links.append(f'<a href="https://www.google.com/maps/place/{str(lat)[:6]},{str(lon)[:6]}" target="_blank">Maps</a>')
        tds.append('<td>' + ' · '.join(links) + '</td>')
        good_weekend = int(quality.get(name, {'score': 0})['score'] >= 75)
        body.append(f'<tr data-dist="{dist}" data-good="{good_weekend}">' + ''.join(tds) + '</tr>')

    if best:
        headline = f'Best snow this weekend: <span class="top-pick">{escape(best)}</span>'
    else:
        headline = "How's the snow?"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>How's the snow? - Ski Weather</title>
<style>
*, *::before, *::after {{ box-sizing: border-box; }}
html, body {{ width:100%; max-width:100%; overflow-x:hidden; }}
body {{ font-family:-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
       margin:0; padding:14px 16px; background:#fafafa; color:#263238; }}
.header-card {{ background:#fff; border-radius:10px; box-shadow:0 1px 4px rgba(0,0,0,.15); padding:16px 20px; margin-bottom:14px; }}
.header-card h1 {{ margin:0 0 8px; font-size:1.4rem; }}
.top-pick {{ color:#37474f; border-bottom:3px solid #37474f; }}
.header-card p {{ margin:0; color:#555; font-size:.9rem; line-height:1.6; }}
.controls {{ display:flex; flex-wrap:wrap; gap:14px; align-items:center; margin-top:12px; font-size:.9rem; }}
.controls select, .controls input {{ font-size:.9rem; }}
.controls input[type=checkbox] {{ width:18px; height:18px; vertical-align:middle; }}
.feature-btn {{ display:inline-block; margin-top:12px; padding:8px 14px; background:#37474f; color:#fff;
               text-decoration:none; border-radius:6px; font-size:.85rem; }}
details {{ margin-top:12px; font-size:.85rem; color:#555; }}
details li {{ margin:3px 0; }}
.table-wrapper {{ width:100%; max-height:75vh; overflow:auto; -webkit-overflow-scrolling:touch; margin:10px 0;
                 border-radius:10px; box-shadow:0 1px 4px rgba(0,0,0,.2); }}
.myTable {{ background:#f7f7f7; border-collapse:collapse; font-size:13px; white-space:nowrap; }}
.myTable td, .myTable th {{ padding:6px 8px; border:1px solid #ddd; vertical-align:top; }}
.myTable th {{ position:sticky; top:0; z-index:2; background:#37474f; color:#fff; border-color:#263238; cursor:pointer; user-select:none; }}
.myTable th.wk {{ background:#263238; }}
.myTable td:first-child, .myTable th:first-child {{ position:sticky; left:0; z-index:1; background:#f7f7f7; }}
.myTable th:first-child {{ z-index:3; background:#37474f; }}
td.wk {{ box-shadow:inset 0 0 0 2px #90a4ae; }}
td.na {{ color:#999; }}
.half {{ padding:2px 4px; border-radius:4px; margin-bottom:2px; }}
.half.powder {{ background:#dceefc; }}
.half.good   {{ background:#e3f4e1; }}
.half.soft   {{ background:#f1f6d8; }}
.half.slush  {{ background:#fff0d6; }}
.half.firm   {{ background:#e3ecf4; }}
.half.icy    {{ background:#e6e3f4; }}
.hl {{ font-size:10px; color:#607d8b; }}
.why {{ font-size:11px; color:#607d8b; white-space:normal; min-width:120px; max-width:170px; line-height:1.3; margin-top:2px; }}
.legend {{ font-size:.8rem; color:#555; margin-top:6px; }}
</style>
<script>
let sortCol = null, sortAsc = false;
function sortTable(c) {{
  const t = document.getElementById('snowTable'), tb = t.tBodies[0] || t;
  sortAsc = (sortCol === c) ? !sortAsc : (c > {n});
  sortCol = c;
  const rows = Array.from(tb.rows).slice(1);
  rows.sort((a, b) => {{
    const ra = a.cells[c].getAttribute('data-sort'), rb = b.cells[c].getAttribute('data-sort');
    const na = ra !== null ? parseFloat(ra) : NaN, nb = rb !== null ? parseFloat(rb) : NaN;
    const cmp = (!isNaN(na) && !isNaN(nb)) ? na - nb : a.cells[c].textContent.trim().localeCompare(b.cells[c].textContent.trim());
    return sortAsc ? cmp : -cmp;
  }});
  rows.forEach(r => tb.appendChild(r));
}}
function filterRows() {{
  const maxD = parseFloat(document.getElementById('maxDrive').value);
  const goodOnly = document.getElementById('goodOnly').checked;
  const rows = document.getElementById('snowTable').rows;
  for (let i = 1; i < rows.length; i++) {{
    const r = rows[i];
    let show = parseFloat(r.getAttribute('data-dist')) <= maxD;
    if (goodOnly && r.getAttribute('data-good') !== '1') show = false;
    r.style.display = show ? '' : 'none';
  }}
}}
</script>
</head>
<body>
<div class="header-card">
  <h1>{headline}</h1>
  <p>Estimated snow surface each morning (10:00) and afternoon (14:00) at mid-mountain, 0 (bad) to 100 (great).<br>
     Updated on {updated} · {escape(source_note)}</p>
  <div class="controls">
    <label>Max drive
      <select id="maxDrive" onchange="filterRows()">
        <option value="120">2h</option><option value="180">3h</option>
        <option value="300">5h</option><option value="99999" selected>any</option>
      </select></label>
    <label><input type="checkbox" id="goodOnly" onchange="filterRows()"> Good at the weekend</label>
  </div>
  <details>
    <summary>How the snow score works</summary>
    <ul>
      <li>Runs an hour-by-hour model of the snow surface over the last {PAST_DAYS} days and the next {FORECAST_DAYS}, at each resort's mid-mountain altitude (set in resort-profiles.json).</li>
      <li><b>❄️ Powder:</b> {POWDER_CM}+ cm of fresh snow that hasn't been warmed, rained on or wind-packed yet. Fresh snow settles over a day or two.</li>
      <li><b>🟦 Firm / 🧊 Icy:</b> the surface got wet (thaw, rain, strong sun) and then refroze - firm after a mild thaw, icy after a real thaw or rain. The cell says which thaw or rain caused it. New snow covers it; grooming slowly breaks it up.</li>
      <li><b>💦 Slushy:</b> air above 0° or sun soaking the surface right now. <b>🌤️ Soft:</b> a little softened - often nice spring snow in the afternoon after an icy morning.</li>
      <li><b>✅ Good:</b> cold packed / groomed snow, nothing special happening.</li>
      <li>The score moves gradually: packed snow is 80, up to 100 with fresh powder, down towards 30 as the crust gets harder or the slush deeper.</li>
      <li>Deducted: 💨 gusts over 45 km/h (-10) or over 60 km/h when lifts may close (-30), 🌫️ low cloud, snowfall or fog - flat light (-15), 🥶 below -15° (-5).</li>
      <li>The weekend average feeds the ranking on the ski weather page. It's a model - snowmaking, grooming and local showers can still surprise you.</li>
    </ul>
  </details>
  <a class="feature-btn" href="skiing_index.html">← Ski weather</a>
  <a class="feature-btn" href="https://github.com/paitty/crag-weather/issues/new?title=Snow+report%3A+&labels=snow" target="_blank">📝 Report real conditions</a>
</div>
<div class="table-wrapper">
<table class="myTable" id="snowTable">
<tr><th onclick="sortTable(0)">Resort</th>{head_days}
<th onclick="sortTable({n+1})">New snow 72h</th><th onclick="sortTable({n+2})">Altitude</th><th onclick="sortTable({n+3})">Distance</th><th>Links</th></tr>
{chr(10).join(body)}
</table>
</div>
<p class="legend">Weekend days are outlined. Hover a cell for the reasons. Tap a column header to sort. Weather: Open-Meteo.</p>
</body>
</html>
"""


def run(sample=False):
    """Build snow.html and return the weekend verdict per resort for the ranking."""
    resorts = load_resorts()
    if sample:
        weather, note = sample_weather(resorts), 'SAMPLE DATA - not a real forecast'
    else:
        weather, note = fetch_weather(resorts), 'Based on Open-Meteo'
    check_days, rows = build_rows(resorts, weather)
    quality = weekend_quality(check_days, rows)
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        f.write(render(check_days, rows, quality, note))
    print(f'[snow] wrote {OUTPUT_FILE} with {len(rows)} resorts')
    return quality


if __name__ == '__main__':
    run(sample='--sample' in sys.argv)
