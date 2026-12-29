# ساخت نقشه‌ی همه‌ی شهرها. کنار این فایل: cities.json و pmtiles.exe
import json, math, os, re, subprocess, sys, datetime, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)   # ریشه‌ی مخزن
DATA = os.path.join(HERE, 'cities.json')
PMTILES = os.path.join(HERE, 'pmtiles.exe' if os.name == 'nt' else 'pmtiles')

def norm(t):
    t = t.replace('ي', 'ی').replace('ك', 'ک').replace('آ', 'ا')
    t = re.sub(r'^(شهر جدید |شهر |بندر )', '', t)
    return re.sub(r'[\s\u200c\-()]', '', t)

def km(a, b, c, d):
    return math.hypot((a - c) * 111, (b - d) * 111 * math.cos(math.radians(a)))

def fill_coords(cities):
    """مختصات شهرهای بدون مختصات از OpenStreetMap (یک درخواست)"""
    miss = [c for c in cities if c['lat'] is None]
    if not miss:
        return
    print('دریافت مختصات از OpenStreetMap ...')
    q = ('[out:json][timeout:240];area["ISO3166-1"="IR"][admin_level=2]->.a;'
         'node(area.a)[place~"^(city|town|village|suburb)$"];out;')
    req = urllib.request.Request('https://overpass-api.de/api/interpreter',
                                 urllib.parse.urlencode({'data': q}).encode(), {'User-Agent': 'rah-maps'})
    places = {}
    for e in json.load(urllib.request.urlopen(req, timeout=300))['elements']:
        for k in ('name', 'name:fa'):
            if k in e.get('tags', {}):
                places.setdefault(norm(e['tags'][k]), []).append(e)
    for c in miss:
        if c['clat'] is None:
            continue
        near = [(km(c['clat'], c['clon'], e['lat'], e['lon']), e) for e in places.get(norm(c['name']), [])]
        near = [x for x in near if x[0] < 100]
        if near:
            e = min(near, key=lambda x: x[0])[1]
            c['lat'], c['lon'] = round(e['lat'], 5), round(e['lon'], 5)
    with open(DATA, 'w', encoding='utf-8') as f:
        json.dump(cities, f, ensure_ascii=False, separators=(',', ':'))

def latest_build():
    for i in range(10):
        day = datetime.date.today() - datetime.timedelta(days=i)
        url = 'https://build.protomaps.com/%s.pmtiles' % day.strftime('%Y%m%d')
        try:
            urllib.request.urlopen(urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'Mozilla/5.0'}), timeout=30)
            return url
        except Exception:
            pass
    sys.exit('نسخه‌ی نقشه‌ی Protomaps پیدا نشد؛ بعداً دوباره اجرا کن.')

def git(*a):
    return subprocess.run(['git', '-C', OUT] + list(a), check=True, capture_output=True, text=True).stdout

def push(files):
    git('add', '--sparse', *files)
    git('commit', '-m', 'add %d maps' % len(files))
    git('pull', '--rebase', '--autostash')
    git('push')
    for f in files:            # آزاد کردن فضای دیسک
        git('update-index', '--skip-worktree', f)
        os.remove(os.path.join(OUT, f))

def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    with open(DATA, encoding='utf-8') as f:
        cities = json.load(f)
    try:
        fill_coords(cities)
    except Exception as e:
        print('دریافت مختصات ناموفق بود:', e)
    done = set(git('ls-tree', '--name-only', 'HEAD').split('\n'))
    batch = []
    src = latest_build()
    failed, nocoord = [], []
    for i, c in enumerate(cities, 1):
        path = os.path.join(OUT, c['id'] + '.pmtiles')
        if c['id'] + '.pmtiles' in done:
            continue
        if c['lat'] is None:
            nocoord.append(c)
            continue
        print('[%d/%d] %s - %s' % (i, len(cities), c['province'], c['name']))
        box = '%.3f,%.3f,%.3f,%.3f' % (c['lon'] - .06, c['lat'] - .045, c['lon'] + .06, c['lat'] + .045)
        tmp = path + '.part'
        if subprocess.run([PMTILES, 'extract', src, tmp, '--bbox=' + box, '--maxzoom=15']).returncode == 0:
            os.replace(tmp, path)
            batch.append(c['id'] + '.pmtiles')
            if len(batch) >= 50:
                push(batch)
                batch = []
        else:
            failed.append(c)
    if batch:
        push(batch)
    with open(os.path.join(HERE, 'report.txt'), 'w', encoding='utf-8') as f:
        for title, items in (('بدون مختصات', nocoord), ('خطا در دانلود', failed)):
            f.write('%s: %d\n' % (title, len(items)))
            f.writelines('  %s  %s / %s\n' % (c['id'], c['province'], c['name']) for c in items)
    print('تمام. بدون مختصات: %d ، خطا: %d (جزئیات در report.txt)' % (len(nocoord), len(failed)))

main()
