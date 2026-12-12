import json
import re
import time
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
import requests
import folium
import pandas as pd
import folium.plugins as plugins
import generate_snow_html

def get_next_weekday(startdate, weekday):
    """
    @startdate: given date, in format '2013-05-25'
    @weekday: week day as a integer, between 0 (Monday) to 6 (Sunday)
    """
    d = datetime.strptime(startdate, '%Y-%m-%d')
    t = timedelta((7 + weekday - d.weekday()) % 7)
    return (d + t).strftime('%Y-%m-%d')

def get_reference_date():
    # On Sundays, anchor on tomorrow (Monday) instead of today so that the
    # upcoming Sat/Sun weekend stays together at the end of the week instead
    # of being split across the first and last day of the display.
    now = datetime.now()
    if now.weekday() == 6:
        now = now + timedelta(days=1)
    return now

def get_next_day(day,duration):
    """
    @startdate: given date, in format '2013-05-25'
    @weekday: week day as a integer, between 0 (Monday) to 6 (Sunday)
    """
    if day=='Mon':
        day_num = 0
    if day=='Tue':
        day_num = 1
    if day=='Wed':
        day_num = 2
    if day=='Thu':
        day_num = 3
    if day=='Fri':
        day_num = 4
    if day=='Sat':
        day_num = 5
    if day=='Sun':
        day_num = 6
    d = get_reference_date()
    t = timedelta((7 + day_num - d.weekday()) % 7)

    start = (d+t).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start+timedelta(hours=duration)
    return start, end

def days_of_week_from_today():
    # datetime object containing current date and time
    now = get_reference_date()
    days_of_a_week = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
    days_of_the_week = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
    for i in range(7):
        days_of_the_week[i] = days_of_a_week[(now.weekday()+i)%7]
    return days_of_the_week

def get_next_weekend_short():
    """
    @startdate: given date, in format '2013-05-25'
    @weekday: week day as a integer, between 0 (Monday) to 6 (Sunday)
    """
    d = datetime.now()
    t1 = timedelta((7 + 5 - d.weekday()) % 7)
    t2=t1+timedelta(days = 1)
    weekend = (d + t1).strftime('%d')+"-"+(d + t2).strftime('%d/%m/%Y')
    return weekend

def get_duration(location):
    zagreb = "15.957378573800682,45.789809813280925"
    destination = str(location[1])+","+str(location[0])
    url = "http://router.project-osrm.org/table/v1/driving/"+zagreb+";"+destination
    r= requests.get(url)
    duration = r.json()['durations'][0][1]/60
    return duration

def get_distance(key):
    if 'Distance' in locations[key].keys():
        distance=locations[key]['Distance']
    else:
        distance = get_duration(locations[key]['location'])
        locations[key]['Distance'] = distance
        with open(location_file, 'w') as f:
            json_pretty = json.dumps(locations, indent=2)
            f.write(json_pretty)
    return distance

def get_country_code(location):
    headers = {'User-Agent': 'Mozilla/5.0', 'sitename': 'https://github.com/paitty/crag-weather.git'}
    url = "https://nominatim.openstreetmap.org/reverse?lat="+str(location[0])+"&lon="+str(location[1])+"&format=jsonv2"
    r = requests.get(url, headers=headers)
    country_code = r.json()['address']['country_code'].upper()
    return country_code

def get_country(key):
    if 'country' in locations[key].keys():
        country = locations[key]['country']
    else:
        country = get_country_code(locations[key]['location'])
        locations[key]['country'] = country
        with open(location_file, 'w') as f:
            json_pretty = json.dumps(locations, indent=2)
            f.write(json_pretty)
    return country

COUNTRY_FLAGS = {
    'HR': '🇭🇷',
    'SI': '🇸🇮',
    'AT': '🇦🇹',
    'IT': '🇮🇹',
    'FR': '🇫🇷',
}

def get_flag(key):
    return COUNTRY_FLAGS.get(get_country(key), '')

def add_weather(location, start_date, end_date):

    headers = {'Accept':	'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Encoding':	'gzip, deflate, br, zstd',
    'Accept-Language':	'en-US,fr;q=0.8,hr;q=0.5,en;q=0.3',
    'Connection':	'keep-alive',
    'DNT':	'1',
    'Host':	'api.met.no',
    'Priority':	'u=0, i',
    'Sec-Fetch-Dest':	'document',
    'Sec-Fetch-Mode':	'navigate',
    'Sec-Fetch-Site':	'none',
    'Sec-Fetch-User':	'?1',
    'Sec-GPC':	'1',
    'sitename': 'https://github.com/paitty/crag-weather.git',
    'Upgrade-Insecure-Requests':	'1',
    'User-Agent':	'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:135.0) Gecko/20100101 Firefox/135.0'}

    #example call
    #https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=45.434&lon=15.188
    url = "https://api.met.no/weatherapi/locationforecast/2.0/compact?lat="+str(location[0])[:6]+"&lon="+str(location[1])[:6]
    # met.no occasionally returns an empty/non-JSON body for a single request
    # (rate limiting, transient hiccup) - retry a couple of times before
    # giving up, rather than crashing the entire build over one location.
    for attempt in range(3):
        r = requests.get(url, headers=headers)
        try:
            yr_weather = r.json()
            break
        except ValueError:
            if attempt == 2:
                raise
            time.sleep(2)
    i=0
    min_temp = 100
    max_temp = -100
    rain = 0
    min_wind =100
    max_wind = -100

    while True:
        #TODO check if the datetime is our time
        datetime_object = datetime.fromisoformat(yr_weather['properties']['timeseries'][i]['time'])
        if datetime_object.replace(tzinfo=None)>=start_date:
            temperature = yr_weather['properties']['timeseries'][i]['data']['instant']['details']['air_temperature']
            wind = yr_weather['properties']['timeseries'][i]['data']['instant']['details']['wind_speed']
            if 'next_1_hours' in yr_weather['properties']['timeseries'][i]['data']:
                add_rain= yr_weather['properties']['timeseries'][i]['data']['next_1_hours']['details']['precipitation_amount']
            else:
                #TODO check if we dont miss anything like that
                add_rain= yr_weather['properties']['timeseries'][i]['data']['next_6_hours']['details']['precipitation_amount']
            #if location[0] == 44.30403029180178:
            #    print(datetime_object.replace(tzinfo=None))
            #    if 'next_1_hours' in yr_weather['properties']['timeseries'][i]['data']:
            #        print(yr_weather['properties']['timeseries'][i]['data']['next_1_hours']['details']['precipitation_amount'])
            #    else:
            #        #TODO check if we dont miss anything like that
            #        print(yr_weather['properties']['timeseries'][i]['data']['next_6_hours']['details']['precipitation_amount'])
            min_temp = min(min_temp, temperature)
            max_temp = max(max_temp, temperature)
            min_wind = min(min_wind, wind)
            max_wind = max(max_wind, wind)
            rain = rain + add_rain
        if datetime_object.replace(tzinfo=None)>=end_date:
            break
        i=i+1
    return min_temp, max_temp, rain, min_wind, max_wind

SNOW_CACHE_FILE = 'skiing-snow.json'
SNOW_FRESHNESS_HOURS = 20
SNOW_STALE_HOURS = 30
SNOW_STALE_ICON = '⚠️'
SNOW_REPORT_OLD_DAYS = 2
SKIRESORT_URL = 'https://www.skiresort.com/en/ski-resort/{}/snow-report/'
DEFAULT_RATING = 0
# Ski score penalty for the weekend snow verdict (0-100, higher is better)
# from generate_snow_html: icy/slushy adds up to this many points.
SNOW_QUALITY_WEIGHT = 100

def load_snow_cache():
    try:
        with open(SNOW_CACHE_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_snow_cache(snow_cache):
    with open(SNOW_CACHE_FILE, 'w') as f:
        json_pretty = json.dumps(snow_cache, indent=2)
        f.write(json_pretty)

def skiresort_url(key):
    slug = locations[key].get('skiresort')
    return SKIRESORT_URL.format(slug) if slug else None

def _first(pattern, text):
    m = re.search(pattern, text)
    return m.groups() if m else None

def fetch_skiresort(key):
    """Scrape the skiresort.com snow report page. Returns a dict, or None on failure."""
    url = skiresort_url(key)
    if not url:
        return None
    headers = {'User-Agent': 'Mozilla/5.0 (compatible; crag-weather/1.0)', 'Accept-Language': 'en'}
    r = requests.get(url, headers=headers, timeout=20)
    print(f'[snow] {key}: {url} -> HTTP {r.status_code}')
    if r.status_code != 200:
        return None
    text = ' '.join(BeautifulSoup(r.text, 'html.parser').get_text(' ').split())

    report = {'source': 'skiresort'}
    status = _first(r'Ski resort (open|closed)', text)
    report['is_open'] = (status[0] == 'open') if status else None
    mountain = _first(r'(\d+|-) cm Mountain \((\d[\d.,]*) m\)', text)
    base = _first(r'(\d+|-) cm Base \((\d[\d.,]*) m\)', text)
    report['mountain_cm'] = int(mountain[0]) if mountain and mountain[0] != '-' else None
    report['base_cm'] = int(base[0]) if base and base[0] != '-' else None
    report['mountain_elev'] = int(mountain[1].replace('.', '').replace(',', '')) if mountain else None
    lifts = _first(r'(\d+) of (\d+) lifts', text)
    report['lifts'] = f'{lifts[0]}/{lifts[1]}' if lifts else ''
    start = _first(r'Planned start of season: (\d{1,2} \w{3} \d{4})', text)
    report['season_start'] = start[0] if start else ''
    updated = _first(r'Updated on: (\d{1,2} \w{3} \d{4})', text)
    report['updated'] = updated[0] if updated else ''
    last_snow = _first(r'Last snowfall: (\d{1,2} \w{3} \d{4})', text)
    report['last_snowfall'] = last_snow[0] if last_snow else ''
    print(f'[snow] {key}: {report}')
    if report['is_open'] is None and mountain is None:
        report['no_report'] = True  # small resorts without a snow report on skiresort.com
    return report

_model_snow_cache = None

def fetch_model_snow_depth(key):
    """Open-Meteo modelled snow depth (cm) at the resort coordinates. Estimate, not a measurement.
    One batched request for all resorts (cached for the run), with retries."""
    global _model_snow_cache
    if _model_snow_cache is None:
        _model_snow_cache = {}
        keys = list(locations.keys())
        lats = ','.join(str(locations[k]['location'][0]) for k in keys)
        lons = ','.join(str(locations[k]['location'][1]) for k in keys)
        url = f'https://api.open-meteo.com/v1/forecast?latitude={lats}&longitude={lons}&current=snow_depth'
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=60)
                data = r.json()
                if isinstance(data, dict):
                    data = [data]
                for k, item in zip(keys, data):
                    depth_m = item.get('current', {}).get('snow_depth')
                    _model_snow_cache[k] = round(depth_m * 100) if depth_m is not None else None
                print(f'[snow] open-meteo: {_model_snow_cache}')
                break
            except Exception as e:
                print(f'[snow] open-meteo attempt {attempt+1} failed: {e}')
                time.sleep(5)
    return _model_snow_cache.get(key)

def format_open(report):
    if report.get('no_report'):
        return 'no report'
    if report.get('is_open'):
        return '✅ ' + report['lifts'] + ' lifts' if report.get('lifts') else '✅ open'
    if report.get('season_start'):
        try:
            d = datetime.strptime(report['season_start'], '%d %b %Y')
            if d.date() > datetime.now().date():
                return 'opens ' + d.strftime('%-d %b')
        except ValueError:
            pass
    return 'closed'

def add_snow(key):
    """Returns a dict with display values for the snow columns."""
    result = {'Snow_mountain': '', 'Snow_valley': '', 'Open': '', 'Snow_report': '',
              'Snow_stale': False, 'Snow_estimate': False, 'Snow_old': False}
    if type_activity != 'skiing':
        return result

    snow_cache = load_snow_cache()
    cached = snow_cache.get(key)
    is_fresh = False
    if cached and 'fetched_at' in cached and cached.get('source') == 'skiresort':
        fetched_time = datetime.fromisoformat(cached['fetched_at'])
        is_fresh = (datetime.now() - fetched_time) < timedelta(hours=SNOW_FRESHNESS_HOURS)

    if not is_fresh:
        report = None
        try:
            report = fetch_skiresort(key)
        except Exception as e:
            print(f'[snow] {key}: skiresort failed: {e}')
        if report:
            if report['mountain_cm'] is None:
                report['model_cm'] = fetch_model_snow_depth(key)
            report['fetched_at'] = datetime.now().isoformat()
            snow_cache[key] = report
            save_snow_cache(snow_cache)
            cached = report
        # on failure keep the last known values (cached) and flag them as stale below

    if not cached or cached.get('source') != 'skiresort':
        return result

    if cached.get('mountain_cm') is not None:
        result['Snow_mountain'] = f"{cached['mountain_cm']} cm"
    elif cached.get('model_cm') is not None:
        result['Snow_mountain'] = f"~{cached['model_cm']} cm"
        result['Snow_estimate'] = True
    if cached.get('base_cm') is not None:
        result['Snow_valley'] = f"{cached['base_cm']} cm"
    result['Open'] = format_open(cached)

    if cached.get('updated'):
        try:
            d = datetime.strptime(cached['updated'], '%d %b %Y')
            result['Snow_report'] = d.strftime('%-d %b')
            result['Snow_old'] = (datetime.now() - d) > timedelta(days=SNOW_REPORT_OLD_DAYS)
        except ValueError:
            result['Snow_report'] = cached['updated']

    fetched_time = datetime.fromisoformat(cached['fetched_at'])
    result['Snow_stale'] = (datetime.now() - fetched_time) > timedelta(hours=SNOW_STALE_HOURS)
    return result

def createTable():
    days_of_the_week = days_of_week_from_today()

    table_wrapper = soup.new_tag("div")
    table_wrapper.attrs['class'] = 'table-wrapper'
    soup.html.body.append(table_wrapper)

    new_table=soup.new_tag("table")
    new_table.attrs['class']='myTable'
    new_table.attrs['id']='myTable2'
    table_wrapper.append(new_table)
    display_table = soup.html.body.find_all("table")[-1]

    if type_activity=='climbing':
        table_names=['Crag']+days_of_the_week+['Temp','Rain','Wind','Distance','Yr.no','Windy','plezanje.net','theCrag','Maps','Waze','Rating']
    elif type_activity=='skiing':
        table_names=['Crag']+days_of_the_week+['Temp','Rain','Wind','Conditions','Snow_mountain','Snow_valley','Open','Snow_report','Distance','Yr.no','Windy','Snow report','Maps','Waze','Rating']
    
    
    
    new_header = soup.new_tag("tr")
    display_table.append(new_header)
    for col_index, col in enumerate(table_names):
        new_column_header = soup.new_tag("th")
        new_column_header.string=col
        new_column_header.attrs['onclick'] = f'sortTable({col_index})'
        display_table.tr.append(new_column_header)

    for key in sorted_by_score:
        new_line = soup.new_tag("tr")
        if 'type' in locations[key].keys():
            new_line.attrs['type']=locations[key]['type']
        new_line.attrs['data-score'] = str(weather[key]['Score'])
        display_table.append(new_line)
        last_line=display_table.find_all("tr")[-1]
        destination = 'location'
        if 'parking' in locations[key].keys():
            destination = 'parking'
        for col in table_names:
            new_tag=soup.new_tag('td')
            if col == 'Crag':
                flag = get_flag(key)
                new_tag.string=(flag+' '+key) if flag else key
            elif col == 'Rating':
                new_tag.attrs['class'] = 'rating-cell'
                new_tag.attrs['data-sort'] = str(DEFAULT_RATING)
                star_widget = soup.new_tag('div')
                star_widget.attrs['class'] = 'star-rating'
                star_widget.attrs['data-spot'] = key
                for star_value in range(1, 6):
                    star_span = soup.new_tag('span')
                    star_span.attrs['data-value'] = str(star_value)
                    if star_value <= DEFAULT_RATING:
                        star_span.attrs['class'] = 'star filled'
                        star_span.string = '★'
                    else:
                        star_span.attrs['class'] = 'star'
                        star_span.string = '☆'
                    star_widget.append(star_span)
                new_tag.append(star_widget)
            elif col == 'Yr.no':
                new_link=soup.new_tag('a')
                new_link.string='Yr.no'
                new_link.attrs['href'] = 'https://www.yr.no/en/forecast/daily-table/'+str(locations[key]['location'][0])[:6]+", "+str(locations[key]['location'][1])[:6]
                new_link.attrs['target'] = '_blank'
                new_tag.append(new_link)
            elif col == 'Windy':
                new_link=soup.new_tag('a')
                new_link.string='Windy'
                new_link.attrs['href'] = 'https://www.windy.com/'+str(locations[key]['location'][0])[:6]+"/"+str(locations[key]['location'][1])[:6]
                new_link.attrs['target'] = '_blank'
                new_tag.append(new_link)
            elif col == 'plezanje.net':
                new_link=soup.new_tag('a')
                new_link.string='plezanje.net'
                new_link.attrs['href'] = 'https://plezanje.net/plezalisce/'+key.replace('(','').replace(')','').replace(' ','-').lower()
                new_link.attrs['target'] = '_blank'
                new_tag.append(new_link)
            elif col == 'Conditions':
                new_tag.attrs['data-sort'] = str(weather[key].get('Conditions_sort', -1))
                new_link = soup.new_tag('a')
                new_link.string = weather[key]['Conditions']
                new_link.attrs['href'] = 'snow.html'
                new_link.attrs['title'] = weather[key].get('Conditions_why', '')
                new_tag.append(new_link)
            elif col == 'Snow report':
                new_link=soup.new_tag('a')
                new_link.string='skiresort'
                new_link.attrs['href'] = skiresort_url(key) or ''
                new_link.attrs['target'] = '_blank'
                new_tag.append(new_link)
            elif col == 'theCrag':
                new_link=soup.new_tag('a')
                new_link.string='theCrag'
                new_link.attrs['href'] = 'https://www.thecrag.com/en/climbing/world/search?only=areas&S='+key
                new_link.attrs['target'] = '_blank'
                new_tag.append(new_link)
            elif col == 'Maps':
                new_link=soup.new_tag('a')
                new_link.string='Maps'
                new_link.attrs['href'] = 'https://www.google.com/maps/place/'+str(locations[key][destination][0])[:6]+","+str(locations[key][destination][1])[:6]
                new_link.attrs['target'] = '_blank'
                new_tag.append(new_link)
            elif col == 'Waze':
                new_link=soup.new_tag('a')
                new_link.string='Waze'
                new_link.attrs['href'] = 'waze://?ll='+str(locations[key][destination][0])[:6]+","+str(locations[key][destination][1])[:6]
                new_link.attrs['target'] = '_blank'
                new_tag.append(new_link)    
            elif col == 'Distance':
                #TODO find better way to store distance
                distance = get_distance(key)
                new_tag.attrs['data-sort'] = str(distance)
                total_minutes=int(int(distance)/10)*10
                minutes=total_minutes%60
                hours=(total_minutes-minutes)/60
                if hours == 0:
                    new_tag.string=str(minutes)+" min"
                else:
                    new_tag.string=str(int(hours))+"h"+str(minutes)+"m"
            elif col in days_of_the_week:
                new_img=soup.new_tag('img')
                new_img.attrs['src'] = 'check-mark.png'
                new_img.attrs['width'] = 20
                if 'Temp_style' in climbing_day_style[col][key].keys():
                    new_img.attrs['src'] = 'hot.PNG'                  
                if 'Wind_style' in climbing_day_style[col][key].keys():
                    new_img.attrs['src'] = 'wind-leaf.png'                  
                if 'Rain_style' in climbing_day_style[col][key].keys():
                    new_img.attrs['src'] = 'cloud-with-rain.png'
                if 'Snow_style' in climbing_day_style[col][key].keys():
                    new_img.attrs['src'] = 'snowflake.png'
                if col in ['Sat','Sun']:
                    new_tag.attrs['style']="background-color:#bbb;"
                new_tag.append(new_img)
            else:
                if col+'_style' in weather[key].keys():
                    new_tag.attrs['style']="font-weight:bold"
                if col+'_sort' in weather[key].keys():
                    new_tag.attrs['data-sort'] = str(weather[key][col+'_sort'])
                new_tag.append(str(weather[key][col]))
                if col == 'Snow_mountain' and weather[key].get('Snow_estimate'):
                    new_tag.attrs['style'] = 'color:#888;font-style:italic'
                    new_tag.attrs['title'] = 'Model estimate (Open-Meteo) - the resort is not reporting a snow depth'
                if col in ('Snow_mountain', 'Snow_valley', 'Snow_report') and weather[key].get('Snow_old'):
                    new_tag.attrs['style'] = 'color:#888'
                    new_tag.attrs['title'] = 'Resort report is more than '+str(SNOW_REPORT_OLD_DAYS)+' days old'
                if col in ('Snow_mountain', 'Snow_valley') and weather[key].get('Snow_stale'):
                    stale_icon = soup.new_tag('span')
                    stale_icon.attrs['class'] = 'stale-icon'
                    stale_icon.attrs['title'] = 'Snow data may be outdated - the skiresort.com request has been failing for over '+str(SNOW_STALE_HOURS)+'h'
                    stale_icon.string = SNOW_STALE_ICON
                    new_tag.append(stale_icon)
            last_line.append(new_tag)

def create_weather():
    start_date, end_date =  get_next_day('Sat',48)
    weather = {}
    
    for key in locations.keys():
        location = locations[key]['location']
        min_temp, max_temp, rain, min_wind, max_wind = add_weather(location, start_date, end_date)
        snow = add_snow(key)
        weather[key]={}
        weather[key]['Temp']=str(int(min_temp))+"/"+str(int(max_temp))+"°"
        weather[key]['Temp_sort']=(min_temp+max_temp)/2
        weather[key]['Rain']=str(int(rain))+" mm"
        weather[key]['Rain_sort']=rain
        weather[key].update(snow)
        if snow['Snow_mountain']:
            weather[key]['Snow_mountain_sort']=int(re.sub(r'[^0-9]','',snow['Snow_mountain']) or 0)
        if rain>6:
            weather[key]['Rain_style']='bold'
        weather[key]['Wind']=str(int(min_wind))+"-"+str(int(max_wind))+" m/s"
        weather[key]['Wind_sort']=(min_wind+max_wind)/2
        if (min_wind+max_wind)/2>5:
            weather[key]['Wind_style']='bold'
        if (min_temp+max_temp)>50:
            weather[key]['Temp_style']='bold'
        avg_temp = weather[key]['Temp_sort']
        avg_wind = weather[key]['Wind_sort']
        weather[key]['Score'] = 0.5*get_distance(key)
        weather[key]['Score']+=10*rain
        weather[key]['Score']+=20*avg_wind
        weather[key]['Score']+=5*max_wind
        weather[key]['Score']+=15*max(0, avg_temp-25)
        quality = snow_quality.get(key)
        if quality:
            weather[key]['Conditions'] = quality['icons'] + ' ' + str(quality['score'])
            weather[key]['Conditions_sort'] = quality['score']
            weather[key]['Conditions_why'] = quality['why']
            weather[key]['Score'] += SNOW_QUALITY_WEIGHT * (100 - quality['score']) / 100
        else:
            weather[key]['Conditions'] = '–'
    return weather

def create_day_style():
    climbing_day_style = {}
    for day in days_of_week_from_today():
        climbing_day_style[day]={}
        day_start_date, day_end_date = get_next_day(day,24)
        for key in locations.keys():
            location = locations[key]['location']
            min_temp, max_temp, rain, min_wind, max_wind = add_weather(location, day_start_date, day_end_date)
            climbing_day_style[day][key]={}
            if rain>3:
                climbing_day_style[day][key]['Rain_style']='bold'
            if (min_wind+max_wind)/2>5:
                climbing_day_style[day][key]['Wind_style']='bold'
            if (max_temp+min_temp)>50:
                climbing_day_style[day][key]['Temp_style']='bold'
            if max_temp<2 and rain>3:
                climbing_day_style[day][key]['Snow_style']='bold'
    return climbing_day_style

def add_diff_in_weather():
    #get old climbing weather
    with open(type_activity+'-weather.json') as f:
        old_weather = json.load(f)

    #store new climbing weather to become old climbing weather next time
    with open(type_activity+'-weather.json', 'w') as f:
        json_pretty = json.dumps(weather, indent=2)
        f.write(json_pretty)

    #compute rain difference between old and new climbing weather
    for key in locations.keys():
        rain = int(weather[key]['Rain'][:-3])
        diff_rain = 0
        str_diff_rain = "0"
        if key in old_weather.keys():
            diff_rain = rain-int(old_weather[key]['Rain'][:-3])
        str_diff_rain=str(diff_rain)
        if diff_rain>0:
            str_diff_rain = "+"+str_diff_rain
        weather[key]['Rain']=str(int(rain))+" mm ("+str_diff_rain+")"

def sort_by_score():
    test = sorted(weather.items(), key=lambda x: x[1]['Score'])
    sorted_by_score=[]
    for i in range(len(test)):
        sorted_by_score.append(test[i][0])
    return sorted_by_score

def add_categorical_legend(folium_map, title, colors, labels):
    if len(colors) != len(labels):
        raise ValueError("colors and labels must have the same length.")

    color_by_label = dict(zip(labels, colors))
    
    legend_categories = ""     
    for label, color in color_by_label.items():
        legend_categories += f"<li><span style='background:{color}'></span>{label}</li>"
        
    legend_html = f"""
    <div id='maplegend' class='maplegend'>
      <div class='legend-title'>{title}</div>
      <div class='legend-scale'>
        <ul class='legend-labels'>
        {legend_categories}
        </ul>
      </div>
    </div>
    """
    script = f"""
        <script type="text/javascript">
        var oneTimeExecution = (function() {{
                    var executed = false;
                    return function() {{
                        if (!executed) {{
                             var checkExist = setInterval(function() {{
                                       if ((document.getElementsByClassName('leaflet-top leaflet-right').length) || (!executed)) {{
                                          document.getElementsByClassName('leaflet-top leaflet-right')[0].style.display = "flex"
                                          document.getElementsByClassName('leaflet-top leaflet-right')[0].style.flexDirection = "column"
                                          document.getElementsByClassName('leaflet-top leaflet-right')[0].innerHTML += `{legend_html}`;
                                          clearInterval(checkExist);
                                          executed = true;
                                       }}
                                    }}, 100);
                        }}
                    }};
                }})();
        oneTimeExecution()
        </script>
      """
   

    css = """

    <style type='text/css'>
      .maplegend {
        z-index:9999;
        float:right;
        background-color: rgba(255, 255, 255, 1);
        border-radius: 5px;
        border: 2px solid #bbb;
        padding: 10px;
        font-size:12px;
        positon: relative;
      }
      .maplegend .legend-title {
        text-align: left;
        margin-bottom: 5px;
        font-weight: bold;
        font-size: 90%;
        }
      .maplegend .legend-scale ul {
        margin: 0;
        margin-bottom: 5px;
        padding: 0;
        float: left;
        list-style: none;
        }
      .maplegend .legend-scale ul li {
        font-size: 80%;
        list-style: none;
        margin-left: 0;
        line-height: 18px;
        margin-bottom: 2px;
        }
      .maplegend ul.legend-labels li span {
        display: block;
        float: left;
        height: 16px;
        width: 30px;
        margin-right: 5px;
        margin-left: 0;
        border: 0px solid #ccc;
        }
      .maplegend .legend-source {
        font-size: 80%;
        color: #777;
        clear: both;
        }
      .maplegend a {
        color: #777;
        }
    </style>
    """

    folium_map.get_root().header.add_child(folium.Element(script + css))

    return folium_map

def display_cities_on_map(html_filename):

    #headers={'User-Agent': 'Mozilla/5.0'}

    latitudes =[]
    longitudes =[]
    weather_color = []
    weather_icon = []
    links = []
    for key in locations.keys():
        latitudes.append(str(locations[key]['location'][0])[:6])
        longitudes.append(str(locations[key]['location'][1])[:6])
        icon_color ="#004506" #green
        icon_name ="✅"
        if 'Temp_style' in weather[key].keys():
            icon_color ="#D60A0A" #red
            icon_name ="🌡️"
        if 'Wind_style' in weather[key].keys():
            icon_color ="#525252" #grey
            icon_name ="💨"
        if 'Rain_style' in weather[key].keys():
            icon_color ="#0D00C8" #blue
            icon_name ="🌧️"
        weather_color.append(icon_color)
        weather_icon.append(icon_name)
        yr_link = 'https://www.yr.no/en/forecast/daily-table/'+str(locations[key]['location'][0])[:6]+", "+str(locations[key]['location'][1])[:6]
        link = '<a href="'+yr_link+'" target=”_blank”>'+key+'</a>'
        links.append(link)

    df = pd.DataFrame({'Properties':links,
                        'Latitude':latitudes,
                        'Longitude':longitudes,
                        'Weather':weather_color,
                        'Icon':weather_icon})

    if type_activity=='climbing':
        center = [45.37789272618172, 15.445964471005263]
    elif type_activity=='skiing':
        center = [46.53811886433177, 14.907210304159063]
    
    m = folium.Map(location=center, tiles="OpenStreetMap", zoom_start=7)

    for i in range(0,len(df)):
        point_location=[df.iloc[i]['Latitude'], df.iloc[i]['Longitude']]
        icon_color = df.iloc[i]['Weather']
        icon_name = df.iloc[i]['Icon']
        #print(df.iloc[i]['Properties'])
        folium.Marker(
        location=point_location,
        icon=plugins.BeautifyIcon(number=icon_name, icon_shape="marker", border_color=icon_color, text_color=icon_color),
        popup=df.iloc[i]['Properties'],
        ).add_to(m)
    
    #add legend
    #m = add_categorical_legend(m, 'Distance to Rovinj:',
    #                         colors = ['#004506',"#D60A0A","#525252", "#0D00C8"],
    #                       labels = ['All good', 'Hot', 'Windy', 'Rainy'])
    m.save(html_filename)

type_activity = 'skiing'
#type_activity = 'climbing'

for type_activity in ['skiing', 'climbing']:

    location_file = type_activity+'-locations.json'

    with open(location_file) as f:
        locations = json.load(f)
    
    snow_quality = {}
    if type_activity == 'skiing':
        try:
            snow_quality = generate_snow_html.run()
        except Exception as e:
            print(f'[snow] snow page failed, ranking without it: {e}')

    weather = create_weather()

    climbing_day_style = create_day_style()

    #add_diff_in_weather()

    sorted_by_score = sort_by_score()

    # dd/mm/YY H:M
    now2 = datetime.now() + timedelta(hours=2)
    header_now_date_time = now2.strftime("%d/%m/%Y %H:%M")
    header_next_weekend = get_next_weekend_short()

    multipitch_filter_html = ""
    snow_formula = '+ (100 &minus; weekend snow quality) ' if type_activity == 'skiing' else ''
    if type_activity == 'climbing':
        multipitch_filter_html = """<label class="filter-label">
            <input type="checkbox" id="hideClosedCheckbox" onchange="searchTable()">
            Show only multi-pitch routes
        </label>"""

    HTML_header = f"""<!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style type="text/css">
            *, *::before, *::after {{
                box-sizing: border-box;
            }}
            html, body {{
                width: 100%;
                max-width: 100%;
                overflow-x: hidden;
            }}
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                margin: 0;
                padding: 14px 16px;
                background-color: #fafafa;
                color: #263238;
            }}
            .header-card {{
                background-color: #fff;
                border-radius: 10px;
                box-shadow: 0 1px 4px rgba(0,0,0,0.15);
                padding: 16px 20px;
                margin-bottom: 14px;
            }}
            .header-card h1 {{
                margin: 0 0 8px 0;
                font-size: 1.4rem;
            }}
            .header-card h1 .top-pick {{
                color: #37474f;
                border-bottom: 3px solid #37474f;
            }}
            .header-card p {{
                margin: 0;
                color: #555;
                font-size: 0.9rem;
                line-height: 1.6;
            }}
            .filter-label {{
                display: inline-flex;
                align-items: center;
                gap: 6px;
                margin-top: 12px;
                font-size: 0.9rem;
                cursor: pointer;
            }}
            .filter-label input {{
                width: 18px;
                height: 18px;
            }}
            .feature-btn {{
                display: inline-block;
                margin-top: 12px;
                padding: 8px 14px;
                background-color: #37474f;
                color: #fff;
                text-decoration: none;
                border-radius: 6px;
                font-size: 0.85rem;
            }}
            .stale-icon {{
                font-size: 0.55em;
                vertical-align: super;
                margin-left: 2px;
            }}
            .stale-legend {{
                font-size: 0.8rem;
                color: #555;
                margin-top: 8px;
            }}
            .table-wrapper {{
                width: 100%;
                max-height: 70vh;
                overflow: auto;
                -webkit-overflow-scrolling: touch;
                margin: 10px 0;
                border-radius: 10px;
                box-shadow: 0 1px 4px rgba(0,0,0,0.2);
            }}
            .myTable {{ background-color:#f7f7f7;border-collapse:collapse;font-size:14px;white-space:nowrap; }}
            .myTable tr:nth-child(2n) {{background-color:#e9e9e9;}}
            .myTable td, .myTable th {{ padding:10px 12px;border:1px solid #ddd; }}
            .myTable th {{
                position: sticky;
                top: 0;
                z-index: 2;
                background-color: #37474f;
                color: #fff;
                border-color: #263238;
                cursor: pointer;
                user-select: none;
            }}
            .myTable th:hover {{
                background-color: #455a64;
            }}
            .myTable td:first-child, .myTable th:first-child {{
                position: sticky;
                left: 0;
                z-index: 1;
            }}
            .myTable th:first-child {{ z-index: 3; }}
            .myTable tr:nth-child(odd) td:first-child {{ background-color: #f7f7f7; }}
            .myTable tr:nth-child(2n) td:first-child {{ background-color: #e9e9e9; }}
            td.rating-cell {{
                padding-left: 6px;
                padding-right: 6px;
            }}
            .star-rating {{
                display: inline-flex;
                user-select: none;
            }}
            .star-rating .star {{
                cursor: pointer;
                font-size: 13px;
                line-height: 1;
                color: #bbb;
            }}
            .star-rating .star.filled {{
                color: #f5a623;
            }}
        </style>
        <title>{type_activity.capitalize()} Weather</title>
        <script>
            function searchTable() {{
                let table = document.getElementById('myTable2');
                let rows = table.getElementsByTagName('tr');
                let hideClosed = document.getElementById('hideClosedCheckbox').checked;

                for (let i = 1; i < rows.length; i++) {{  // Start from 1 to skip the header
                    let type = rows[i].getAttribute('type');
                    let hideRow = false;

                    // Check if any of the cells in the row contains the word "Closed"
                    if (type != 'multipitch') {{
                        hideRow = true;
                    }}
                    rows[i].style.display = 'none';
                    // If the checkbox is checked, hide rows containing "Closed"
                    if (hideRow && hideClosed) {{
                        rows[i].style.display = 'none';
                    }} else {{
                        rows[i].style.display = '';
                    }}
                }}
            }}

            let currentSortCol = null;
            let currentSortAsc = true;

            function sortTable(colIndex) {{
                let table = document.getElementById('myTable2');
                let tbody = table.tBodies[0] || table;
                let headerRow = table.rows[0];

                if (currentSortCol === colIndex) {{
                    currentSortAsc = !currentSortAsc;
                }} else {{
                    currentSortCol = colIndex;
                    currentSortAsc = true;
                }}

                let rows = Array.from(tbody.rows).slice(1);
                rows.sort((rowA, rowB) => {{
                    let cellA = rowA.cells[colIndex];
                    let cellB = rowB.cells[colIndex];
                    let rawA = cellA.getAttribute('data-sort');
                    let rawB = cellB.getAttribute('data-sort');
                    let numA = rawA !== null ? parseFloat(rawA) : parseFloat(cellA.textContent);
                    let numB = rawB !== null ? parseFloat(rawB) : parseFloat(cellB.textContent);
                    let comparison;
                    if (!isNaN(numA) && !isNaN(numB)) {{
                        comparison = numA - numB;
                    }} else {{
                        comparison = cellA.textContent.trim().localeCompare(cellB.textContent.trim());
                    }}
                    return currentSortAsc ? comparison : -comparison;
                }});

                rows.forEach(row => tbody.appendChild(row));

                for (let i = 0; i < headerRow.cells.length; i++) {{
                    let indicator = headerRow.cells[i].querySelector('.sort-indicator');
                    if (indicator) {{ indicator.remove(); }}
                }}
                let newIndicator = document.createElement('span');
                newIndicator.className = 'sort-indicator';
                newIndicator.textContent = currentSortAsc ? ' ▲' : ' ▼';
                headerRow.cells[colIndex].appendChild(newIndicator);
            }}

            const RATING_NAMESPACE = '{type_activity}';
            const DEFAULT_RATING = {DEFAULT_RATING};

            function ratingStorageKey(spot) {{
                return 'crag-weather-rating:' + RATING_NAMESPACE + ':' + spot;
            }}

            function getRating(spot) {{
                let stored = localStorage.getItem(ratingStorageKey(spot));
                return stored === null ? DEFAULT_RATING : parseInt(stored, 10);
            }}

            function setRating(spot, value) {{
                localStorage.setItem(ratingStorageKey(spot), String(value));
            }}

            function renderStars(widget, value) {{
                widget.querySelectorAll('.star').forEach(function(star) {{
                    let starValue = parseInt(star.getAttribute('data-value'), 10);
                    let filled = starValue <= value;
                    star.textContent = filled ? '★' : '☆';
                    star.classList.toggle('filled', filled);
                }});
                widget.closest('td').setAttribute('data-sort', value);
            }}

            function initRatings() {{
                document.querySelectorAll('.star-rating').forEach(function(widget) {{
                    let spot = widget.getAttribute('data-spot');
                    renderStars(widget, getRating(spot));
                    widget.querySelectorAll('.star').forEach(function(star) {{
                        star.addEventListener('click', function() {{
                            let newValue = parseInt(star.getAttribute('data-value'), 10);
                            if (newValue === getRating(spot)) {{ newValue = 0; }}
                            setRating(spot, newValue);
                            renderStars(widget, newValue);
                            recomputeRanking();
                        }});
                    }});
                }});
                recomputeRanking();
            }}

            // Each star shaves this many points off a spot's weather score
            // (lower score is better) - comparable to the wind/heat terms in
            // the formula, enough to meaningfully move a favorite up without
            // overriding genuinely bad weather.
            const RATING_SCORE_WEIGHT = 20;

            function combinedScore(row) {{
                let baseScore = parseFloat(row.getAttribute('data-score'));
                let widget = row.querySelector('.star-rating');
                let rating = widget ? getRating(widget.getAttribute('data-spot')) : 0;
                return baseScore - RATING_SCORE_WEIGHT * rating;
            }}

            function recomputeRanking() {{
                let table = document.getElementById('myTable2');
                let tbody = table.tBodies[0] || table;
                let rows = Array.from(tbody.rows).slice(1);
                rows.sort(function(rowA, rowB) {{
                    return combinedScore(rowA) - combinedScore(rowB);
                }});
                rows.forEach(row => tbody.appendChild(row));

                let topPick = document.querySelector('.top-pick');
                let topWidget = rows.length > 0 ? rows[0].querySelector('.star-rating') : null;
                if (topPick && topWidget) {{
                    topPick.textContent = topWidget.getAttribute('data-spot');
                }}
            }}

            document.addEventListener('DOMContentLoaded', initRatings);
        </script>
    </head>
    <body>
        <div class="header-card">
            <h1>Let's go {type_activity} in <span class="top-pick">{sorted_by_score[0]}</span>!</h1>
            <p>
                Weekend {header_next_weekend}
                <br>
                Updated on {header_now_date_time}
                <br>
                Based on yr.no API
                <br>
                Score = 0.5 &times; distance (min) + 10 &times; rain (mm) + 20 &times; avg wind (m/s) + 5 &times; max wind (m/s) + 15 &times; heat above 25&deg; {snow_formula}&minus; 20 &times; your rating &mdash; lower is better
            </p>
            {multipitch_filter_html}
            <br>
            <a class="feature-btn" href="https://github.com/paitty/crag-weather/issues/new?title=Feature+request%3A+&labels=enhancement" target="_blank">💡 Suggest a new feature</a>
            {'<a class="feature-btn" href="dryness.html">💧 Is the rock dry?</a>' if type_activity == 'climbing' else '<a class="feature-btn" href="snow.html">❄️ How&#39;s the snow?</a> <a class="feature-btn" href="ski_touring.html">⛷️ Ski touring in Slovenia</a>'}
        </div>
    </body>
    </html>
    """

    soup = BeautifulSoup(HTML_header, "html.parser")

    createTable()

    if type_activity == 'skiing':
        stale_legend = soup.new_tag('p')
        stale_legend.attrs['class'] = 'stale-legend'
        stale_legend.string = 'Snow data from skiresort.com. Grey italic ~ = model estimate (Open-Meteo) when the resort reports no depth. '+SNOW_STALE_ICON+' = skiresort.com fetch failing for over '+str(SNOW_STALE_HOURS)+'h'
        soup.body.append(stale_legend)

    HTML_footer = """   <br> <div class="container">
    <iframe id="iframe1" name="iframe1" frameborder="0"  
        src=" """+type_activity+"""_detail_footprint.html" width="800" height="500"></iframe>
        </div>  """

    soup_footer = BeautifulSoup(HTML_footer, "html.parser")

    soup.body.append(soup_footer)

    html = soup.prettify("utf-8")
    if type_activity=='climbing':
        with open("build_outputs_folder/index.html", "wb") as file:
            file.write(html)
    else:
        with open("build_outputs_folder/"+type_activity+"_index.html", "wb") as file:
            file.write(html)

    display_cities_on_map('build_outputs_folder/'+type_activity+'_detail_footprint.html')

import generate_pollen_html

generate_pollen_html.generate_pollen_table()
