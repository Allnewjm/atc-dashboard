#!/usr/bin/env python3
"""Fetch the variables Joe Consorti watches in "The Fed Just Started Printing Money Again" (Dec 13, 2026)
and write data/consorti.json for the COWEN (Bitcoin) tab. Analysis tracker only, not a forecast.

Reuses the helpers and feeds from scripts/cowen_metrics.py (same pipeline pattern). Standard library only.
Each metric keeps value, asOf, source, sourceUrl, status (ok | stale | missing), lastSuccess and a short history.
If a feed fails, the last good value is kept. Run by hand:  python3 scripts/consorti_metrics.py
"""
import datetime as dt, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cowen_metrics as cm  # noqa: E402

OUT = os.path.join(cm.ROOT, 'data', 'consorti.json')
TODAY = cm.TODAY
VIDEO = dict(title='The Fed Just Started Printing Money Again', url='https://youtu.be/uW5HVbvCxNY', date='2026-12-13',
             channel='Joe Consorti (@JoeConsorti)')
# His stated levels (video time in seconds for deep links)
LEVELS = [
    dict(id='lth', label='Long-term-holder cost basis ("$47,500")', price=47500, t=890),
    dict(id='fri', label='Friday Dec 11 low ("about $45,600")', price=45600, t=896),
    dict(id='dec5', label='Dec 5 low ("$40,811")', price=40811, t=901),
    dict(id='model', label='On-chain model bottom ("about $36,000")', price=36000, t=908),
]
# H.4.1 baseline = last Wednesday level before his Dec 14 start (Statement of Condition, Wed Dec 9, 2026; $ millions)
BASE = dict(date='2026-12-09', treasuryMm=4602286, billsMm=594706)
WINDOW = ('2026-12-14', '2027-01-14')
BD_LTH = ('lth-realized-price', 'lthRealizedPrice', 0, 'Long-term-holder realized price')

def yh(sym, fred_alt=None):
    try:
        return cm.yahoo(sym), 'Yahoo Finance ' + sym, f'https://finance.yahoo.com/quote/{sym}/', False
    except Exception as e:
        cm.log(f'yahoo {sym} failed:', e)
        if not fred_alt: raise
        h = cm.trim(cm.fred(fred_alt))
        return h, f'FRED {fred_alt} (fallback)', f'https://fred.stlouisfed.org/series/{fred_alt}', True

def series_metric(sym, label, fred_alt=None, nd=2):
    h, src, url, fb = yh(sym, fred_alt)
    return dict(value=cm.r(h[-1][1], nd), asOf=h[-1][0], history=h, label=label, fallback=fb, source=src, sourceUrl=url)

def f_lth():
    path, field, nd, label = BD_LTH
    j = cm.jget('https://bitcoin-data.com/v1/' + path)
    if isinstance(j, dict): raise RuntimeError('bitcoin-data ' + str(j)[:120])
    h = cm.merge_hist([], [[p['d'], cm.r(p[field], nd)] for p in j if p.get(field) not in (None, '')])
    lag = (TODAY - dt.date.fromisoformat(h[-1][0])).days
    return dict(value=h[-1][1], asOf=h[-1][0], history=h, label=label, lagDays=lag,
                note='Free tier is delayed about 7 days.' if lag >= 5 else '',
                source='bitcoin-data.com /v1/' + path, sourceUrl='https://bitcoin-data.com/')

def f_btc():
    m = cm.f_btc()
    # lowest daily low since the video date (Yahoo BTC-USD), to catch wicks through his levels
    low = None
    try:
        j = cm.jget('https://query1.finance.yahoo.com/v8/finance/chart/BTC-USD?range=1mo&interval=1d')['chart']['result'][0]
        ts, lo = j['timestamp'], j['indicators']['quote'][0]['low']
        v = [x for t, x in zip(ts, lo) if x is not None and cm.d_utc(t) >= VIDEO['date']]
        low = cm.r(min(v), 0) if v else None
    except Exception as e:
        cm.log('btc low since video failed:', e)
    m['lowSinceVideo'] = low
    m['history'] = m['history'][-60:]
    return m

def f_10y():
    try:
        out = []
        for y in (TODAY.year - 1, TODAY.year):
            x = cm.get(f'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value={y}', timeout=60)
            for blk in x.split('<m:properties>')[1:]:
                d = re.search(r'<d:NEW_DATE[^>]*>(\d{4}-\d{2}-\d{2})', blk); v = re.search(r'<d:BC_10YEAR[^>]*>([\d.]+)<', blk)
                if d and v: out.append([d.group(1), float(v.group(1))])
        if len(out) < 30: raise RuntimeError('too few treasury rows')
        h = cm.trim(sorted(out))
        return dict(value=h[-1][1], asOf=h[-1][0], history=h, label='10-year Treasury yield (%)',
                    source='US Treasury daily par yield curve', sourceUrl='https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve')
    except Exception as e:
        cm.log('treasury 10y failed, yahoo ^TNX:', e)
        m = series_metric('^TNX', '10-year Treasury yield (%)', 'DGS10', 3); m['fallback'] = True; return m

def bls(series, y0):
    import urllib.request
    body = json.dumps(dict(seriesid=series, startyear=str(y0), endyear=str(TODAY.year))).encode()
    req = urllib.request.Request('https://api.bls.gov/publicAPI/v2/timeseries/data/', data=body, headers=dict(cm.UA, **{'Content-Type': 'application/json'}))
    with urllib.request.urlopen(req, timeout=40) as r: j = json.loads(r.read().decode())
    if j.get('status') != 'REQUEST_SUCCEEDED': raise RuntimeError('bls ' + str(j.get('message'))[:120])
    out = {}
    for s in j['Results']['series']:
        out[s['seriesID']] = {f"{x['year']}-{x['period'][1:]}": float(x['value']) for x in s['data'] if x['period'].startswith('M') and x['period'] != 'M13' and re.match(r'^-?[\d.]+$', x['value'])}
    return out

def f_cpi():
    d = bls(['CUSR0000SA0', 'CUSR0000SA0L1E', 'CUUR0000SA0', 'CUUR0000SA0L1E', 'CES0000000001'], TODAY.year - 2)
    sa, core_sa, nsa, core_nsa, pay = (d[k] for k in ('CUSR0000SA0', 'CUSR0000SA0L1E', 'CUUR0000SA0', 'CUUR0000SA0L1E', 'CES0000000001'))
    m = max(k for k in sa if k in core_sa and k in nsa and k in core_nsa)
    yy, mm = int(m[:4]), int(m[5:]); prev = f'{yy}-{mm - 1:02d}' if mm > 1 else f'{yy - 1}-12'; ya = f'{yy - 1}-{mm:02d}'
    mp = max(k for k in pay)
    pp = f'{int(mp[:4])}-{int(mp[5:]) - 1:02d}' if int(mp[5:]) > 1 else f'{int(mp[:4]) - 1}-12'
    return dict(refMonth=m, headlineMoM=cm.r((sa[m] / sa[prev] - 1) * 100, 2), coreMoM=cm.r((core_sa[m] / core_sa[prev] - 1) * 100, 2),
                headlineYoY=cm.r((nsa[m] / nsa[ya] - 1) * 100, 2), coreYoY=cm.r((core_nsa[m] / core_nsa[ya] - 1) * 100, 2),
                payrollMonth=mp, payrollChangeK=cm.r(pay[mp] - pay[pp], 0), value=cm.r((sa[m] / sa[prev] - 1) * 100, 2), asOf=m + '-01',
                source='BLS Public Data API (CPI-U SA and NSA, all items and core; CES0000000001)', sourceUrl='https://www.bls.gov/cpi/')

def f_fed():
    page = cm.get('https://www.federalreserve.gov/releases/h41/current/')
    text = ' '.join(re.sub(r'<[^>]+>', ' ', page).replace('&#xa0;', ' ').replace('&nbsp;', ' ').split())
    i = text.find('Consolidated Statement of Condition of All Federal Reserve Banks Millions of dollars')
    if i < 0: raise RuntimeError('H.4.1 table not found')
    s = text[i:i + 4000]
    wed = dt.datetime.strptime(' '.join(re.search(r'Wednesday (\w{3}) (\d{1,2}), (\d{4})', s).groups()), '%b %d %Y').date().isoformat()
    tr = re.search(r'U\.S\. Treasury securities ([\d,]{6,}) ([+-]?) ?([\d,]+)', s)
    bl = re.search(r'Bills (?:\d )?([\d,]{5,}) ([+-]?) ?([\d,]+)', s)
    ta = re.search(r'Total assets (?:\(\d\) )?([\d,]{6,})', s)
    mb = re.search(r'Mortgage-backed securities (?:\d )?([\d,]{6,})', s)
    if not (tr and bl and ta): raise RuntimeError('H.4.1 rows not parsed')
    n = lambda x: int(x.replace(',', ''))
    wk = lambda g: n(g.group(3)) * (-1 if g.group(2) == '-' else 1)
    return dict(value=n(tr.group(1)), asOf=wed, treasuryMm=n(tr.group(1)), treasuryWkChgMm=wk(tr), billsMm=n(bl.group(1)), billsWkChgMm=wk(bl),
                totalAssetsMm=n(ta.group(1)), mbsMm=n(mb.group(1)) if mb else None,
                source='Federal Reserve H.4.1, Statement of Condition (Wednesday level)', sourceUrl='https://www.federalreserve.gov/releases/h41/current/')

FEEDS = [('btc', f_btc), ('lthRealized', f_lth),
         ('wti', lambda: series_metric('CL=F', 'WTI crude (front-month futures, $/bbl)', 'DCOILWTICO')),
         ('brent', lambda: series_metric('BZ=F', 'Brent crude (front-month futures, $/bbl)', 'DCOILBRENTEU')),
         ('cpi', f_cpi), ('fed', f_fed), ('us10y', f_10y),
         ('dxy', lambda: series_metric('DX-Y.NYB', 'US Dollar Index (DXY)', 'DTWEXBGS')),
         ('spx', lambda: series_metric('^GSPC', 'S&P 500', 'SP500', 2)),
         ('kre', lambda: series_metric('KRE', 'SPDR S&P Regional Banking ETF (KRE)')),
         ('crwv', lambda: series_metric('CRWV', 'CoreWeave (CRWV)')),
         ('orcl', lambda: series_metric('ORCL', 'Oracle (ORCL)'))]

def dd(h, key=None):
    """drawdown from the highest close in the stored history, and that high"""
    hi = max(h, key=lambda p: p[1]); return cm.r((h[-1][1] / hi[1] - 1) * 100, 1), hi

def pctf(x): return 'n/a' if x is None else f'{x:+.1f}%'

def build(M):
    items, V = [], lambda k: (M.get(k) or {})
    yt = lambda s: f"{VIDEO['url']}?t={s}"
    def item(id, group, title, his, status, why, value, details, m, t, **kw):
        items.append(dict(id=id, group=group, title=title, his=his, status=status, statusWhy=why, valueText=value, details=details,
                          asOf=(m or {}).get('asOf'), source=(m or {}).get('source'), sourceUrl=(m or {}).get('sourceUrl'),
                          feed=((m or {}).get('status') or 'missing') if m else 'nofeed', stale=bool((m or {}).get('stale')),
                          note=(m or {}).get('note'), fallback=bool((m or {}).get('fallback')), videoUrl=yt(t), **kw))
    # ---- WTI / oil (thing 1)
    w, b = V('wti'), V('brent')
    if w.get('value') is not None:
        st = 'bullish' if w['value'] < 80 else 'neutral'
        item('wti', 'three', 'Oil: WTI crude vs $80', 'Thing 1 of 3 (video 15:29): "If oil stays under $80 and the December inflation numbers come in low, Warsh has no good argument left for two more rate hikes." He cites WTI at $77 on Fri Dec 11 and about $67 before the Iran war.',
             st, 'Rule (his only stated level): WTI below $80 = bullish in his framework (weakens the case for more hikes); at or above $80 = neutral.',
             f"${w['value']:.2f}", [f"vs $80 line: {w['value'] - 80:+.2f}", f"Brent ${b['value']:.2f} (he cited under $85)" if b.get('value') is not None else 'Brent: no data', 'Futures front-month; can differ slightly from FRED spot.'], w, 1409,
             spark=dict(history=cm.trim(w['history'])[-180:], lines=[dict(y=80, label='$80')], fmt='usd0'))
    else:
        item('wti', 'three', 'Oil: WTI crude vs $80', 'Thing 1 of 3 (15:29): oil under $80.', 'nofeed', 'No data from any feed.', 'no data', [], None, 1409)
    # ---- CPI (thing 1b)
    c = V('cpi')
    if c.get('refMonth'):
        item('cpi', 'three', 'Inflation: CPI (December print due Jan 13)', 'Thing 1 of 3 (15:33): "the December inflation numbers come in low". He gives no numeric cutoff. Context he cited: Nov CPI -0.1% m/m, energy -4.6%, core CPI 2.9% y/y (4:02).',
             'awaiting', 'His test is the December CPI, released Wed Jan 13, 2027 at 7:30 AM CT (BLS schedule). He names no number, so no bullish or bearish call is made until then.',
             f"core {c['coreYoY']:.1f}% y/y", [f"Headline {c['headlineMoM']:+.2f}% m/m (SA); reference month {c['refMonth']}, released Dec 10", f"Core {c['coreMoM']:+.2f}% m/m SA · headline {c['headlineYoY']:.1f}% y/y NSA"], c, 1480, asOfLabel='Nov 2026 data (BLS, released Dec 10, 2026)')
    else:
        item('cpi', 'three', 'Inflation: CPI (December print due Jan 13)', 'December CPI "low".', 'nofeed', 'BLS feed failed.', 'no data', [], None, 1480)
    # ---- AI lending (thing 2)
    cr, orc = V('crwv'), V('orcl')
    det = ['No free feed for "can AI companies borrow": it is a news and deal-flow judgment (bond and loan deals pulled, spreads, downgrades).',
           'Proxies below are mine, not his: stock drawdowns from the 1-year high. The separate bank-sector and AI data-center watch routine tracks the deals.']
    for k, nm in (('crwv', 'CoreWeave'), ('orcl', 'Oracle')):
        m = V(k)
        if m.get('history'):
            d, hi = dd(m['history']); det.append(f"{nm} ${m['value']:.2f}, {pctf(d)} from 1y high ${hi[1]:.2f} ({hi[0]}) [proxy]")
    item('ai', 'three', 'Lending: can AI companies still borrow?', "Thing 2 of 3 (15:35): 'I want to see whether AI companies can borrow again, because if they can't, that's how the break begins.' No number given.",
         'nofeed', 'No free feed. Shown as a manual watch, with proxy stock moves for context only (not his variables).', 'no free feed', det, cr or orc or None, 935)
    # ---- Fed balance sheet (thing 3)
    f = V('fed')
    if f.get('treasuryMm'):
        chg = (f['treasuryMm'] - BASE['treasuryMm']) / 1000; bchg = (f['billsMm'] - BASE['billsMm']) / 1000
        in_win = f['asOf'] >= WINDOW[0]
        if f['asOf'] <= BASE['date']: st, why = 'neutral', 'No H.4.1 after the Dec 14 start yet. Next release Thu Dec 17 (Wed Dec 16 level).'
        elif chg > 10: st, why = 'bullish', 'Treasury holdings are up more than $10B since the Dec 9 baseline: in his framework "the big print is starting early" (bullish for BTC after the break).'
        else: st, why = 'neutral', 'Treasury holdings are up $10B or less since the Dec 9 baseline: consistent with the announced reserve-management program, no early big print.'
        item('fed', 'three', 'Fed balance sheet: Treasury holdings vs +$10B', 'Thing 3 of 3 (15:44): the balance sheet "updates every Thursday afternoon. The program runs from December 14th to January 14th. So if you see more than $10 billion being added to it, the big print is starting early."',
             st, 'Rule: change in Treasury securities held outright since the Wed Dec 9 level ($4,602.3B). Above +$10B = bullish (his "early print"), otherwise neutral. Caveat: bills were already rising before Dec 14 (+$5.3B in the week to Dec 9), so the test is noisy.',
             f"{chg:+.1f}B vs +10B", [f"Treasury securities ${f['treasuryMm'] / 1000:,.1f}B on Wed {f['asOf']} (baseline ${BASE['treasuryMm'] / 1000:,.1f}B on {BASE['date']})",
                                      f"Bills ${f['billsMm'] / 1000:,.1f}B, {bchg:+.1f}B vs baseline; last week {f['billsWkChgMm'] / 1000:+.1f}B",
                                      f"Total assets ${f['totalAssetsMm'] / 1000:,.1f}B", f"Program window {WINDOW[0]} to {WINDOW[1]}; releases Thursdays about 3:30 PM CT"], f, 935,
             inWindow=in_win, changeBn=cm.r(chg, 1))
    else:
        item('fed', 'three', 'Fed balance sheet: Treasury holdings vs +$10B', 'Thing 3 of 3: more than $10B added.', 'nofeed', 'H.4.1 feed failed.', 'no data', [], None, 935)
    # ---- supporting
    y = V('us10y')
    if y.get('value') is not None:
        st = 'bullish' if y['value'] < 5.01 else 'neutral'
        item('us10y', 'support', '10-year Treasury yield vs pre-hike 5.01%', 'At 3:20 he says the 10-year was 5.01% the day before the hike and closed Friday at 4.88%. His reading: a falling yield after a hike means bond buyers expect a weaker economy and Fed cuts.',
             st, 'Rule (my banding of his comparison): below the 5.01% pre-hike close = bullish in his framework (market betting on a weaker economy and later easing); at or above = neutral.',
             f"{y['value']:.2f}%", [f"vs 5.01%: {y['value'] - 5.01:+.2f} pts"], y, 200, spark=dict(history=cm.trim(y['history'])[-180:], lines=[dict(y=5.01, label='5.01%')], fmt='pct2'))
    dx = V('dxy')
    if dx.get('value') is not None:
        h = dx['history']; hi = max(p[1] for p in h); c30 = cm.pct_change(h, 30)
        st = 'bearish' if (c30 is not None and c30 > 0) else 'neutral'
        item('dxy', 'support', 'US dollar (DXY): trend and 21-month high', 'At 3:39 he says the dollar index closed Thursday at its highest in 21 months, a reason the Fed should not hike and a headwind for dollar borrowers worldwide. No numeric level.',
             st, 'Rule (same as the Cowen section): dollar up over 30 days = bearish for BTC in his framework; down = neutral. His "21-month high" is not verified here (feed keeps 1 year).',
             f"{dx['value']:.2f}", [f"30-day change {pctf(c30)}", f"1-year high in stored history {hi:.2f}"] + (['Fallback: broad dollar index, not DXY'] if dx.get('fallback') else []), dx, 219)
    sp = V('spx')
    if sp.get('history'):
        d, hi = dd(sp['history'])
        st = 'bullish' if d <= -20 else 'neutral'
        item('spx', 'support', 'S&P 500 drawdown vs the 20% "Fed put" zone', 'At 1:51 he says the S&P is about 10% below its October high; at 9:58 he says the Fed historically stepped in at about a 20% drop (Dec 2018) but this Fed says it will not.',
             st, 'Rule: drawdown of 20% or more from the 1-year high = bullish in his framework (the zone where he says the Fed historically backed off); less = neutral (the break is "still ahead").',
             f"{d:.1f}% from high", [f"S&P {sp['value']:,.2f}; 1-year high {hi[1]:,.2f} on {hi[0]}"], sp, 111, spark=None)
    k = V('kre')
    if k.get('history'):
        d, hi = dd(k['history'])
        st = 'bearish' if d <= -20 else 'neutral'
        item('kre', 'support', 'Bank stocks: regional bank ETF drawdown vs -20% bear market', 'At 10:17 he says bank stocks are about 20% below their summer highs, "officially in a bear market", and calls it step two, the break. Waller\'s one named worry is bank exposure to AI.',
             st, 'Rule: 20% or more below the 1-year high = bearish (his "break" signal); less = neutral. KRE is my proxy for his unspecified "bank stocks".',
             f"{d:.1f}% from high", [f"KRE ${k['value']:.2f}; 1-year high ${hi[1]:.2f} on {hi[0]}"], k, 617)
    item('payroll', 'support', 'Jobs: Nov nonfarm payrolls', 'At 0:19 he says the economy lost 6,000 jobs in November vs about +90,000 expected, evidence the Fed is hiking into a recession.',
         'neutral' if c.get('payrollChangeK') is not None else 'nofeed', 'Context only: he gives no threshold. A negative print feeds his "break" story but does not by itself change the BTC call. Next release Jan 8, 2027.',
         f"{c['payrollChangeK']:+,.0f}K in {c['payrollMonth']}" if c.get('payrollChangeK') is not None else 'no data', ['Consensus (about +90K) is his figure, not verified here'], c if c.get('payrollChangeK') is not None else None, 19, asOfLabel='Nov 2026 data (BLS)')
    # ---- BTC ladder
    bt, lt = V('btc'), V('lthRealized')
    levels = []
    for L in LEVELS:
        e = dict(L); e['url'] = yt(L['t'])
        if L['id'] == 'lth': e['feedValue'] = lt.get('value'); e['feedAsOf'] = lt.get('asOf')
        levels.append(e)
    return items, levels

def main():
    old = {}
    if os.path.exists(OUT):
        try: old = json.load(open(OUT))
        except Exception as e: cm.log('could not read old file:', e)
    om, M = old.get('metrics', {}), {}
    for key, fn in FEEDS:
        prev = om.get(key) or {}
        try:
            m = fn(); m['history'] = cm.merge_hist(prev.get('history'), m.get('history')) if m.get('history') else m.get('history')
            m['status'] = 'fallback' if m.get('fallback') else 'ok'; m['lastSuccess'] = TODAY.isoformat(); m['stale'] = False; m.pop('error', None)
            cm.log(f'{key}: ok {m.get("value")} as of {m.get("asOf")}')
        except Exception as e:
            cm.log(f'{key}: FAILED {e}')
            m = dict(prev) if prev else dict(value=None, history=[], source=None)
            ls = m.get('lastSuccess'); m['stale'] = (ls is None) or (TODAY - dt.date.fromisoformat(ls)).days > cm.STALE_DAYS
            m['status'] = 'missing' if m.get('value') is None and not m.get('refMonth') else ('stale' if m['stale'] else (m.get('status') or 'ok')); m['error'] = str(e)[:200]
        M[key] = m
    items, levels = build(M)
    out = dict(schema=1, video=VIDEO, levels=levels, items=items,
               stage=dict(hike=dict(done=True, text='Hike: done. Fed raised 25 bp to 4.00% to 4.25% on Wed Dec 9, 2026 (12-0); new median projection about 4.6% for end-2027.'),
                          brk=dict(done=False, text='Break: "still ahead of us" (his view). Not yet confirmed by any hard signal on this board.'),
                          print=dict(done=True, text='Print: started small. $10B of Treasury bill purchases announced Fri Dec 11 for Dec 14 to Jan 14 (the Fed calls it reserve management).')),
               dates=[dict(date='2026-12-17', text='Fed H.4.1 balance sheet (first release after the program starts; Thursdays)'),
                      dict(date='2027-01-08', text='December jobs report, 7:30 AM CT (BLS)'), dict(date='2027-01-13', text='December CPI, 7:30 AM CT (BLS)'),
                      dict(date='2027-01-14', text='End of the $10B bill-purchase window'), dict(date='2027-01-27', text='FOMC decision, 1:00 PM CT (his next update)')],
               baseline=BASE, window=WINDOW, metrics=M)
    strip = lambda d: {k: v for k, v in d.items() if k not in ('generatedAt', 'log')}
    if old and json.dumps(strip(old), sort_keys=True) == json.dumps(strip(out), sort_keys=True):
        cm.log('no change; file left as is'); return 0
    out['generatedAt'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'); out['log'] = cm.LOG
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT + '.tmp', 'w') as f: json.dump(out, f, separators=(',', ':'))
    os.replace(OUT + '.tmp', OUT); cm.log('wrote', OUT); return 0

if __name__ == '__main__':
    sys.exit(main())
