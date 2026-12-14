/* CONSORTI section of the COWEN (Bitcoin) tab: the variables Joe Consorti watches in
   "The Fed Just Started Printing Money Again" (Dec 13, 2026). Analysis only, not a forecast and not advice.
   Reads data/consorti.json (written by scripts/consorti_metrics.py in the daily workflow). cowen.js calls
   window.cwConsorti.html(helpers) while rendering and window.cwConsorti.load() while loading. No tokens used. */
(function () {
  'use strict';
  let D = null, ERR = false;
  const STATUS = {bullish: ['BULLISH', 'ok'], neutral: ['NEUTRAL', 'cs-neu'], bearish: ['BEARISH', 'red'], awaiting: ['AWAITING DATA', 'warn'], nofeed: ['NO FREE FEED', 'cs-nofeed']};
  const FMT = {usd0: v => '$' + Math.round(v), pct2: v => v.toFixed(2) + '%'};

  async function load() {
    try { const r = await fetch('data/consorti.json?t=' + Date.now(), {cache: 'no-store'}); if (!r.ok) throw new Error(r.status); D = await r.json(); ERR = false; }
    catch (e) { console.warn('consorti load failed', e); ERR = true; }
  }

  function html(H) {
    const {esc, usd, num, pct, fmtDay, fmtCT, M, chart, lastN} = H;
    if (!D) return '<h3 id="cw-consorti">CONSORTI WATCHLIST</h3><p class="small">' + (ERR ? 'Could not load data/consorti.json.' : 'Loading…') + '</p>';
    const V = D.video || {};
    const tip = (text) => text ? ' <span class="cw-tipwrap"><button type="button" class="cw-info" aria-expanded="false" aria-label="His reading">ⓘ</button><div class="cw-tip" hidden role="tooltip"><b>Consorti\'s view:</b> ' + esc(text) + '</div></span>' : '';
    const pill = s => { const p = STATUS[s] || STATUS.neutral; return '<span class="cs-pill ' + p[1] + '">' + p[0] + '</span>'; };
    const feedBadge = it => {
      if (it.feed === 'nofeed') return '<span class="cw-badge cs-nofeed">NO FEED</span>';
      const st = it.stale ? 'stale' : it.fallback ? 'fallback' : it.feed || 'ok';
      const cls = st === 'ok' ? 'ok' : st === 'fallback' ? 'warn' : 'red';
      return '<span class="cw-badge ' + cls + '">' + (st === 'ok' ? 'OK' : st.toUpperCase()) + '</span>';
    };
    const asOf = it => it.asOfLabel ? esc(it.asOfLabel) : fmtDay(it.asOf);
    const spark = it => {
      const s = it.spark; if (!s || !s.history || s.history.length < 2) return '';
      return chart([{name: it.title.split(':')[0], color: '#57c7ff', data: s.history}], {h: 130, fmt: FMT[s.fmt] || (v => num(v, 0)),
        lines: (s.lines || []).map(l => ({y: l.y, label: l.label, color: '#ffb83d'}))});
    };
    const card = it => '<div class="cw-card cs-card ' + esc(it.status) + '"><div class="cw-ct">' + esc(it.title) + tip(it.his) + '</div>'
      + '<div class="cw-val">' + esc(it.valueText) + '</div><div>' + pill(it.status) + '</div>'
      + (it.details || []).map(d => '<div class="small">' + esc(d) + '</div>').join('')
      + spark(it)
      + '<div class="small cs-why">' + esc(it.statusWhy) + '</div>'
      + '<div class="small">' + (it.source ? 'as of ' + asOf(it) + ' · <a href="' + esc(it.sourceUrl || '#') + '" target="_blank" rel="noopener">' + esc(it.source) + '</a> ' : 'no source: ') + feedBadge(it)
      + (it.note ? '<br>' + esc(it.note) : '') + (it.error ? '' : '') + '</div>'
      + '<div class="small"><a href="' + esc(it.videoUrl) + '" target="_blank" rel="noopener">his words in the video ↗</a></div></div>';

    // ---- BTC ladder (uses the live BTC price from the COWEN refresh when available)
    const btc = M('btc'), p = btc.value, low = (D.metrics.btc || {}).lowSinceVideo, lth = (D.metrics.lthRealized || {});
    const lv = (D.levels || []).slice().sort((a, b) => b.price - a.price);
    const model = lv.find(l => l.id === 'model') || {price: 36000};
    const ladderStatus = p == null ? 'nofeed' : p <= model.price ? 'bullish' : 'bearish';
    const ladderWhy = p == null ? 'No BTC price.' : p <= model.price
      ? 'BTC is at or below his ~$36K bottom target: the zone where, in his framework, the low forms.'
      : 'Rule: above his ~$36K target = bearish near term in his framework ("the low is probably still ahead of us"). At or below $36K = bullish (his bottom zone).';
    const rows = lv.map(l => {
      const d = p ? (l.price / p - 1) * 100 : null, above = p != null && p >= l.price;
      const wick = low != null && low < l.price;
      return '<tr><td>' + esc(l.label) + '</td><td>' + usd(l.price) + '</td><td class="' + (above ? 'ok' : 'red') + '">' + (p == null ? '—' : above ? 'BTC above' : 'BTC below') + '</td><td>' + pct(d, 1) + ' to reach</td><td>' + (wick ? '<span class="warn small">traded below since video</span>' : '') + '</td><td><a href="' + esc(l.url) + '" target="_blank" rel="noopener">video ↗</a></td></tr>';
    }).join('');
    const ladder = '<div class="cw-card cs-card wide ' + ladderStatus + '"><div class="cw-ct">Bitcoin vs his downside ladder' + tip('He says BTC is "sitting right on" the ~$47,500 long-term-holder cost basis, expects a retest of the Dec 5 low ($40,811), and picks about $36,000 (an unnamed on-chain model) as the bottom, reached "during the break before the Fed finally turns" (14:40 to 15:27).') + '</div>'
      + '<div class="cw-val">' + usd(p) + '</div><div>' + pill(ladderStatus) + '</div>'
      + '<table class="cw-src cs-tbl"><tr><th>His level</th><th>Price</th><th>Now</th><th>Distance</th><th>Check</th><th></th></tr>' + rows + '</table>'
      + '<div class="small">Lowest BTC daily low since the video date: ' + usd(low) + ' (Yahoo BTC-USD). The $36K model is unnamed and has no free feed, so it is his number, not verified.</div>'
      + '<div class="small">Cross-check of his $47,500: bitcoin-data.com long-term-holder realized price is ' + usd(lth.value) + ' as of ' + fmtDay(lth.asOf) + ' (free tier is delayed about 7 days).</div>'
      + chart([{name: 'BTC', color: '#39ff8f', data: lastN(btc.history || [], 30)}, {name: 'LTH realized', color: '#57c7ff', data: lastN(lth.history || [], 30), dash: 1}],
          {h: 200, fmt: v => '$' + Math.round(v / 1000) + 'K', lines: lv.map((l, i) => ({y: l.price, label: usd(l.price), color: ['#ffb83d', '#ffb83d', '#ff8a3d', '#ff4d4d'][i % 4]}))})
      + '<div class="small cs-why">' + esc(ladderWhy) + '</div>'
      + '<div class="small">price as of ' + fmtCT(btc.asOf) + ' · <a href="' + esc(btc.sourceUrl || '#') + '" target="_blank" rel="noopener">' + esc(btc.source || 'CoinGecko') + '</a> ' + (btc.live ? '<span class="cw-badge ok">LIVE</span>' : '') + '</div></div>';

    const items = D.items || [], three = items.filter(i => i.group === 'three'), sup = items.filter(i => i.group === 'support');
    const scored = items.filter(i => ['bullish', 'neutral', 'bearish'].includes(i.status)).concat([{status: ladderStatus}]).filter(i => ['bullish', 'neutral', 'bearish'].includes(i.status));
    const cnt = s => scored.filter(i => i.status === s).length;
    const st = D.stage || {};
    const stage = ['hike', 'brk', 'print'].map((k, i) => { const s = st[k] || {}; return '<div class="cs-stage ' + (s.done ? 'done' : 'todo') + '"><b>' + (i + 1) + '. ' + ['HIKE', 'BREAK', 'PRINT'][i] + ' ' + (s.done ? '✔' : '…') + '</b><div class="small">' + esc(s.text || '') + '</div></div>'; }).join('');
    const dates = (D.dates || []).filter(d => d.date >= new Date().toLocaleDateString('en-CA', {timeZone: 'America/Chicago'})).map(d => '<div class="ev"><b>' + fmtDay(d.date) + '</b> ' + esc(d.text) + '</div>').join('');

    return '<section id="cw-consorti" class="cs-wrap"><h3>CONSORTI WATCHLIST · FROM “' + esc(V.title) + '” (' + fmtDay(V.date) + ')</h3>'
      + '<p class="cw-disc">The variables <b>' + esc(V.channel) + '</b> says he is watching in <a href="' + esc(V.url) + '" target="_blank" rel="noopener">this video</a>. Statuses are <b>his framework applied to current data</b>, not mine and not proven rules. His $36K target and “the break is still ahead” are opinions. The video carried sponsor reads (SALT Lending, Simple Mining, Stronghold/Strong Wealth) and promotes his paid Bitcoin Terminal. <b>Analysis only, not a forecast and not advice.</b></p>'
      + '<p class="small">Data job ' + fmtCT(D.generatedAt) + ' · yellow “NO FREE FEED” means no free source exists, so nothing is guessed. ' + (cnt('bullish')) + ' bullish · ' + cnt('neutral') + ' neutral · ' + cnt('bearish') + ' bearish (scored items only).</p>'
      + '<div class="cs-stages">' + stage + '</div>'
      + '<h3>BITCOIN LEVELS HE CITES</h3><div class="cw-grid">' + ladder + '</div>'
      + '<h3>HIS “THREE THINGS” FOR THE NEXT SEVEN WEEKS (15:27 TO 15:55)</h3><div class="cw-grid">' + three.map(card).join('') + '</div>'
      + '<h3>SUPPORTING READS HE CITES</h3><div class="cw-grid">' + sup.map(card).join('') + '</div>'
      + '<h3>DATES HE FLAGGED</h3><div class="cw-cal">' + dates + '</div>'
      + '<p class="small">Refresh: the daily job runs about 7 AM CT and again Thursday evenings after the Fed posts H.4.1. ↻ Refresh above updates only the BTC price. Oil and index quotes are delayed futures or end-of-day values; check the as-of on each card.</p></section>';
  }
  window.cwConsorti = {load, html};
})();
