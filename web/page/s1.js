  // Shared helpers. Everything a script writes as text happens inside dash.draw functions.
  const LX = (window.LX = {});
  LX.FIN = ['VR', 'FORTE', 'FORMAS', 'VINNOVA'];
  LX.FIN_NAME = { VR: 'VR', FORTE: 'Forte', FORMAS: 'Formas', VINNOVA: 'Vinnova' };
  LX.TABS = ['overview', 'rate', 'money', 'competition', 'university', 'about'];
  LX.DEFAULTS = { fin: '*', ar: '*', uni: '*', kon: '*', omr: '*', grp: '*', met: 'first', dim: 'finansiar', view: 'rank',
    tab: 'overview', lang: 'sv', tvals: [], pris: 'fast' };
  LX.p = () => ({ ...LX.DEFAULTS, ...dash.params() });
  LX.lang = () => (LX.p().lang === 'en' ? 'en' : 'sv');
  LX.t = (sv, en) => (LX.lang() === 'en' ? en : sv);
  LX.finColor = (f) => dash.colors[LX.FIN.indexOf(f)] || 'var(--color-fg)';
  LX.CUBE_DIMS = ['finansiar', 'omrade', 'grupp', 'larosate', 'kon'];

  // Facts about the data version (facts.csv): fetch date, last year, last full year, shares used in texts
  LX.meta = () => {
    const r = LX.rows('facts');
    if (!r) return null;
    if (LX._metaSrc !== r) { LX._metaSrc = r; LX._meta = Object.fromEntries(r.map((x) => [x.nyckel, x.varde])); }
    return LX._meta;
  };
  LX.Y0 = 2016;
  LX.Y1 = () => +((LX.meta() || {}).sista_ar || 2026);         // last decision year in the data (may be partial)
  LX.FULL = () => +((LX.meta() || {}).sista_hela_ar || 2025);  // latest full year
  LX.MONTHS = {
    sv: ['januari', 'februari', 'mars', 'april', 'maj', 'juni', 'juli', 'augusti', 'september', 'oktober', 'november', 'december'],
    en: ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'],
  };
  LX.month = (i, short = false) => { const m = LX.MONTHS[LX.lang()][i]; return short ? m.slice(0, 3) : m; };
  LX.dateText = (iso) => {
    if (!iso) return '—';
    const [y, m, d] = String(iso).split('-').map(Number);
    return `${d} ${LX.month(m - 1)} ${y}`;
  };
  LX.shortDate = (iso) => {
    if (!iso) return '—';
    const [, m, d] = String(iso).split('-').map(Number);
    return `${d} ${LX.month(m - 1, true)}`;
  };
  LX.lastDecision = () => (LX.meta() || {}).sista_beslut;
  // Research institutes among the applicant organisations (facts.csv, from config/institut.csv)
  LX.isInst = (v) => String((LX.meta() || {}).institut || '').split('|').includes(v);
  // Regions (facts.csv, from config/regioner.csv)
  LX.isRegion = (v) => String((LX.meta() || {}).regioner || '').split('|').includes(v);
  // Universities only: not an institute, a region or a special value
  LX.isUni = (v) => !LX.isInst(v) && !LX.isRegion(v) && !String(v).startsWith('_');

  // Which filters apply where. Filters that do not apply are greyed out and ignored.
  LX.ALL_FILTERS = ['fin', 'ar', 'uni', 'kon', 'omr', 'grp', 'met'];
  LX.applies = () => {
    const p = LX.p();
    let f;
    if (p.tab === 'overview') f = LX.ALL_FILTERS;
    else if (p.tab === 'rate') {
      f = p.dim === 'bidragstyp' ? ['fin', 'ar', 'kon'] : p.dim === 'bredd' ? ['fin', 'ar'] : LX.ALL_FILTERS;
      if (p.view === 'time') f = f.filter((x) => x !== 'ar');
    } else if (p.tab === 'money') f = ['fin'];
    else if (p.tab === 'competition') f = ['fin', 'ar'];
    else if (p.tab === 'university') f = ['fin', 'uni'];
    else f = [];
    return new Set(f);
  };
  LX.FILTER_NAME = { fin: ['Finansiär', 'Funder'], ar: ['Beslutsår', 'Decision year'], uni: ['Lärosäte', 'University'],
    kon: ['Kön', 'Sex'], omr: ['Forskningsområde', 'Research area'], grp: ['Ämnesgrupp', 'Subject group'], met: ['Räknesätt', 'Subject counting'] };

  LX.loc = {
    sv: d3.formatLocale({ decimal: ',', thousands: ' ', grouping: [3], currency: ['', ' kr'] }),
    en: d3.formatLocale({ decimal: '.', thousands: ',', grouping: [3], currency: ['', ' SEK'] }),
  };
  LX.int = (x) => (x == null || isNaN(x) ? '—' : LX.loc[LX.lang()].format(',.0f')(x));
  LX.pct = (x, d = 1) => (x == null || isNaN(x) ? '—' : LX.loc[LX.lang()].format(`.${d}f`)(x * 100) + ' %');
  LX.dec = (x, d = 1) => (x == null || isNaN(x) ? '—' : LX.loc[LX.lang()].format(`.${d}f`)(x));
  LX.msek = (x) => {
    if (x == null || isNaN(x)) return '—';
    const f = LX.loc[LX.lang()];
    if (x >= 1000) return f.format(',.1f')(x / 1000) + LX.t(' mdkr', ' bn SEK');
    return f.format(',.0f')(x) + LX.t(' mnkr', ' m SEK');
  };
  LX.rows = (id) => {
    const g = dash.data(id);
    return g.status === 'ok' ? g.data : null;
  };
  LX.num = (v) => (v === '' || v == null ? null : Number(v));
  LX.fins = () => (LX.p().fin === '*' ? LX.FIN : [LX.p().fin]);
  LX.wilson = (k, n) => {
    if (n == null || k == null || !(n > 0)) return [null, null, null];
    const z = 1.96, q = k / n, d = 1 + (z * z) / n;
    const c = (q + (z * z) / (2 * n)) / d;
    const h = (z * Math.sqrt((q * (1 - q)) / n + (z * z) / (4 * n * n))) / d;
    return [q, Math.max(0, c - h), Math.min(1, c + h)];
  };

  // Names of codes
  LX.labels = () => {
    const g = dash.data('labels');
    const m = new Map();
    if (g.status === 'ok') for (const r of g.data) m.set(String(r.kod), r);
    return m;
  };
  LX.TYP = {
    projekt_oppen: ['Projektbidrag, öppen utlysning', 'Project grants, open call'],
    projekt_riktad: ['Riktade projektsatsningar', 'Project grants, targeted call'],
    karriar_postdok: ['Karriär: postdok', 'Career: postdoc'],
    karriar_tidig: ['Karriär: tidig (etablering)', 'Career: early (establishment)'],
    karriar_mellan: ['Karriär: mellan (konsolidering)', 'Career: mid (consolidation)'],
    karriar_senior: ['Karriär: senior', 'Career: senior'],
    miljo: ['Forskningsmiljöer, program', 'Research environments, programmes'],
    samverkan: ['Nätverk, konferenser, gäster', 'Networks, conferences, guests'],
    innovation: ['Innovation, nyttiggörande', 'Innovation, utilisation'],
    infrastruktur: ['Infrastruktur, tidskrifter', 'Infrastructure, journals'],
    kommunikation: ['Kommunikation', 'Communication'],
    vinnova: ['Vinnovas program', 'Vinnova programmes'],
  };
  LX.BREDD = { one: ['Ett ämne', 'One subject'], subjects: ['Flera ämnen, samma ämnesgrupp', 'Several subjects, same group'],
    groups: ['Flera ämnesgrupper, samma område', 'Several groups, same area'], areas: ['Flera forskningsområden', 'Several research areas'] };
  LX.name = (dim, v) => {
    const en = LX.lang() === 'en' ? 1 : 0;
    if (v === '*') return LX.t('Alla', 'All');
    if (dim === 'finansiar') return LX.FIN_NAME[v] || v;
    if (dim === 'kon') return v === 'K' ? LX.t('Kvinnor', 'Women') : v === 'M' ? LX.t('Män', 'Men') : LX.t('Okänt', 'Unknown');
    if (dim === 'larosate') return v === '_other' ? LX.t('Övriga organisationer', 'Other organisations')
      : v === '_missing' ? LX.t('Uppgift saknas', 'No information') : v;
    if (dim === 'bidragstyp') return LX.TYP[v] ? LX.TYP[v][en] : v;
    if (dim === 'bredd') return LX.BREDD[v] ? LX.BREDD[v][en] : v;
    if (v === '_none') return LX.t('Inget ämne angivet', 'No subject stated');
    const r = LX.labels().get(v);
    if (!r) return v;
    return (dim === 'grupp' ? v + ' ' : '') + (en ? r.en : r.sv);
  };

  // The cube: one row per filter setting
  LX.DIMS = ['finansiar', 'ar', 'larosate', 'kon', 'omrade', 'grupp'];
  LX.key = (w) => LX.DIMS.map((d) => w[d]).join('|');
  LX.index = () => {
    const g = dash.data('rates');
    if (g.status !== 'ok') return null;
    if (LX._rows !== g.data) {
      LX._rows = g.data;
      LX._idx = new Map(g.data.map((r) => [LX.key(r), r]));
      LX._vals = {};
      for (const d of LX.DIMS) LX._vals[d] = [...new Set(g.data.map((r) => r[d]))].filter((v) => v !== '*').sort();
    }
    return LX._idx;
  };
  LX.values = (dim) => (LX.index() ? LX._vals[dim] : []);
  // The current filters as cube coordinates, with overrides
  LX.where = (over = {}) => {
    const p = LX.p();
    const w = { finansiar: p.fin, ar: p.ar, larosate: p.uni, kon: p.kon, omrade: p.omr, grupp: p.grp, ...over };
    if (w.grupp !== '*' && w.grupp !== '_none') w.omrade = w.grupp.slice(0, 1);
    if (w.grupp === '_none') w.omrade = '_none';
    return w;
  };
  // A cube row with every dimension '*' except those given
  LX.whereOnly = (over = {}) => ({ finansiar: '*', ar: '*', larosate: '*', kon: '*', omrade: '*', grupp: '*', ...over });
  LX.get = (w) => {
    const idx = LX.index();
    return idx ? idx.get(LX.key(w)) : undefined;
  };
  LX.m = (r) => {
    if (!r) return null;
    const f = LX.p().met === 'frac';
    const n = f ? r.nf : r.n;
    if (n == null || isNaN(n)) return null;
    return f
      ? { n: r.nf, bev: r.bevf, rate: r.ratef, lo: r.lof, hi: r.hif, msek: r.msekf, nf: 'nf', bf: 'bevf', rf: 'ratef', lf: 'lof', mf: 'msekf' }
      : { n: r.n, bev: r.bev, rate: r.rate, lo: r.lo, hi: r.hi, msek: r.msek, nf: 'n', bf: 'bev', rf: 'rate', lf: 'lo', mf: 'msek' };
  };
  LX.mFirst = (r) => (r && r.n != null ? { n: r.n, bev: r.bev, rate: r.rate, lo: r.lo, hi: r.hi } : null);
  LX.whereAttr = (w) => LX.DIMS.map((d) => d + '=' + encodeURIComponent(w[d])).join('&');
  LX.mark = (el, w, field) => {
    el.dataset.where = LX.whereAttr(w);
    el.dataset.field = field;
  };

  // Tooltip inside a chart element
  LX.tip = (el) => {
    let t = el.querySelector(':scope > .lx-tip');
    if (!t) {
      t = document.createElement('div');
      t.className = 'lx-tip';
      t.hidden = true;
      el.appendChild(t);
    }
    return {
      show(event, lines) {
        t.replaceChildren(...lines.map((l, i) => {
          const d = document.createElement('div');
          if (i === 0) d.className = 'h';
          d.textContent = l;
          return d;
        }));
        t.hidden = false;
        const box = el.getBoundingClientRect();
        let x = event.clientX - box.left + 12;
        const y = event.clientY - box.top + 12;
        if (x + t.offsetWidth > box.width) x = Math.max(0, event.clientX - box.left - t.offsetWidth - 12);
        t.style.left = x + 'px';
        t.style.top = y + 'px';
      },
      hide() { t.hidden = true; },
    };
  };
  LX.textWidth = (svg, s) => {
    const t = svg.append('text').text(s);
    const w = t.node().getComputedTextLength();
    t.remove();
    return w;
  };
  LX.clean = (g) => g.attr('font-size', null).attr('font-family', null);
  LX.empty = (el, sv, en) => {
    const p = document.createElement('p');
    p.className = 'lx-hint';
    p.textContent = LX.t(sv, en);
    el.replaceChildren(p);
  };
  // Builds a sentence from parts; parts in an array are shown bold
  LX.sentence = (el, parts) => {
    el.replaceChildren(...parts.map((x) => {
      if (Array.isArray(x)) {
        const b = document.createElement('b');
        b.textContent = x[0];
        return b;
      }
      return document.createTextNode(x);
    }));
  };

  // Line chart of yearly values. series: [{key, label, color, dash, points: [{x, y, lo, hi, n}]}]
  LX.lineChart = (el, series, { yFmt, zero = false, band = true, refY = null } = {}) => {
    const W = Math.max(280, el.clientWidth);
    const H = 300;
    el.replaceChildren();
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const all = series.flatMap((s) => s.points);
    if (!all.length) return LX.empty(el, 'Inga data för det här urvalet.', 'No data for this selection.');
    const xs = d3.range(LX.Y0, LX.Y1() + 1);
    const ys = all.flatMap((p) => [p.y, band ? p.lo : p.y, band ? p.hi : p.y]).filter((v) => v != null && !isNaN(v));
    let [y0, y1] = d3.extent(ys);
    if (zero) { y0 = Math.min(0, y0); y1 = Math.max(0, y1); }
    if (refY != null) { y0 = Math.min(y0, refY); y1 = Math.max(y1, refY); }
    const pad = (y1 - y0) * 0.08 || 0.01;
    const y = d3.scaleLinear([y0 - (zero ? pad : 0), y1 + pad], [H - 24, 8]).nice();
    if (!zero && refY == null && y.domain()[0] < 0) y.domain([0, y.domain()[1]]);
    const yTicks = y.ticks(5);
    const left = Math.max(...yTicks.map((v) => LX.textWidth(svg, yFmt(v)))) + 10;
    const kort = (l) => (l.length > 24 ? l.slice(0, 23) + '…' : l);  // end labels; full names are in the tooltip
    const labels = series.filter((s) => s.points.length).map((s) => kort(s.label));
    const right = Math.min(170, Math.max(20, ...labels.map((l) => LX.textWidth(svg, l))) + 12);
    const x = d3.scaleLinear([LX.Y0, LX.Y1()], [left, W - right]);
    svg.append('g').selectAll('line').data(yTicks).join('line')
      .attr('x1', left).attr('x2', W - right).attr('y1', y).attr('y2', y)
      .attr('stroke', 'var(--cds-chart-grid)').attr('stroke-width', 1);
    LX.clean(svg.append('g').attr('transform', `translate(${left},0)`).call(d3.axisLeft(y).tickValues(yTicks).tickFormat(yFmt).tickSize(0)))
      .call((g) => g.select('.domain').remove());
    const step = W < 480 ? 2 : 1;
    LX.clean(svg.append('g').attr('transform', `translate(0,${H - 24})`).call(d3.axisBottom(x).tickValues(xs.filter((v, i) => i % step === 0)).tickFormat(d3.format('d')).tickSize(0).tickPadding(8)))
      .call((g) => g.select('.domain').attr('stroke', 'var(--cds-chart-axis)'));
    if (refY != null) svg.append('line').attr('x1', left).attr('x2', W - right).attr('y1', y(refY)).attr('y2', y(refY))
      .attr('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '3 3');
    const line = d3.line().defined((p) => p.y != null && !isNaN(p.y)).x((p) => x(p.x)).y((p) => y(p.y));
    const area = d3.area().defined((p) => p.lo != null && !isNaN(p.lo)).x((p) => x(p.x)).y0((p) => y(p.lo)).y1((p) => y(p.hi));
    for (const s of series) {
      if (band && s.points.length) svg.append('path').datum(s.points).attr('d', area).attr('fill', s.color).attr('opacity', 0.12);
      svg.append('path').datum(s.points).attr('d', line).attr('fill', 'none').attr('stroke', s.color)
        .attr('stroke-width', 2).attr('stroke-linecap', 'round').attr('stroke-linejoin', 'round').attr('stroke-dasharray', s.dash ? '4 3' : null);
      svg.append('g').selectAll('circle').data(s.points.filter((p) => p.y != null)).join('circle')
        .attr('cx', (p) => x(p.x)).attr('cy', (p) => y(p.y)).attr('r', 2.5).attr('fill', s.color);
    }
    const ends = series.filter((s) => s.points.length).map((s) => {
      const last = s.points.filter((p) => p.y != null).slice(-1)[0];
      return { s, x: x(last.x), y: y(last.y) };
    }).sort((a, b) => a.y - b.y);
    for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 13) ends[i].y = ends[i - 1].y + 13;
    svg.append('g').selectAll('text').data(ends).join('text').attr('class', 'strong')
      .attr('x', (e) => e.x + 6).attr('y', (e) => e.y + 4).text((e) => kort(e.s.label));
    const tip = LX.tip(el);
    const rule = svg.append('line').attr('y1', 8).attr('y2', H - 24).attr('stroke', 'var(--cds-chart-axis)').attr('opacity', 0);
    svg.append('rect').attr('x', left).attr('y', 0).attr('width', W - right - left).attr('height', H).attr('fill', 'transparent')
      .on('pointermove', (event) => {
        const yr = Math.round(x.invert(d3.pointer(event)[0]));
        rule.attr('x1', x(yr)).attr('x2', x(yr)).attr('opacity', 1);
        const lines = [String(yr)];
        for (const s of series) {
          const p = s.points.find((q) => q.x === yr);
          if (p && p.y != null) lines.push(`${s.label}: ${yFmt(p.y)}` + (p.lo != null && band ? ` (${yFmt(p.lo)}–${yFmt(p.hi)})` : '') + (p.n != null ? `, n = ${LX.int(p.n)}` : ''));
        }
        tip.show(event, lines);
      })
      .on('pointerleave', () => { rule.attr('opacity', 0); tip.hide(); });
  };

  // Dot plot with intervals. items: [{key, label, v, lo, hi, n, color, ring, tip}]
  LX.dotChart = (el, items, { fmt, ref = null, onClick, logX = false, pinned = new Set(), rows = 22 } = {}) => {
    el.replaceChildren();
    if (!items.length) return LX.empty(el, 'Inga grupper med tillräckligt många beslut.', 'No groups with enough decisions.');
    const W = Math.max(280, el.clientWidth);
    const H = items.length * rows + 34;
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const labW = Math.min(W * 0.45, Math.max(...items.map((d) => LX.textWidth(svg, d.label))) + 10);
    const nW = items.some((d) => d.n != null) ? Math.max(...items.map((d) => LX.textWidth(svg, 'n = ' + LX.int(d.n)))) + 10 : 0;
    const vals = items.flatMap((d) => [d.lo, d.hi, d.v, d.ring]).filter((v) => v != null && !isNaN(v));
    if (ref != null) vals.push(ref);
    const ext = d3.extent(vals);
    const x = logX
      ? d3.scaleLog([Math.min(ext[0], 0.8) * 0.97, Math.max(ext[1], 1.25) * 1.03], [labW, W - nW - 8])
      : d3.scaleLinear([0, ext[1] * 1.05], [labW, W - nW - 8]).nice();
    const y = (i) => 8 + i * rows + rows / 2;
    const ticks = logX ? [0.25, 0.5, 0.67, 0.8, 1, 1.25, 1.5, 2, 4].filter((v) => v >= x.domain()[0] && v <= x.domain()[1]) : x.ticks(W < 480 ? 4 : 6);
    svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', x).attr('x2', x).attr('y1', 4).attr('y2', H - 26)
      .attr('stroke', 'var(--cds-chart-grid)');
    LX.clean(svg.append('g').attr('transform', `translate(0,${H - 26})`).call(d3.axisBottom(x).tickValues(ticks).tickFormat(fmt).tickSize(0).tickPadding(8)))
      .call((g) => g.select('.domain').attr('stroke', 'var(--cds-chart-axis)'));
    if (ref != null) {
      svg.append('line').attr('x1', x(ref)).attr('x2', x(ref)).attr('y1', 4).attr('y2', H - 26)
        .attr('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '3 3');
    }
    const tip = LX.tip(el);
    const g = svg.append('g').selectAll('g').data(items).join('g').attr('transform', (d, i) => `translate(0,${y(i)})`)
      .style('cursor', onClick ? 'pointer' : null);
    g.append('rect').attr('x', 0).attr('y', -rows / 2).attr('width', W).attr('height', rows)
      .attr('fill', (d) => (pinned.has(d.key) ? 'var(--cds-chart-grid)' : 'transparent'));
    // Shorten labels that do not fit; the tooltip keeps the full name
    const fit = (s) => {
      let t = s;
      while (t.length > 4 && LX.textWidth(svg, t) > labW - 10) t = t.slice(0, -2);
      return t === s ? s : t.replace(/\s+$/, '') + '…';
    };
    g.append('text').attr('class', (d) => (pinned.has(d.key) ? 'strong' : null)).attr('x', labW - 8).attr('y', 4).attr('text-anchor', 'end').text((d) => fit(d.label));
    g.append('line').attr('x1', (d) => x(d.lo)).attr('x2', (d) => x(d.hi)).attr('stroke', (d) => d.color).attr('stroke-width', 2).attr('opacity', 0.45)
      .filter((d) => d.lo == null || isNaN(d.lo)).remove();
    g.filter((d) => d.ring != null).append('circle').attr('cx', (d) => x(d.ring)).attr('r', 5).attr('fill', 'none').attr('stroke', 'var(--cds-chart-muted)').attr('stroke-width', 1.5);
    g.append('circle').attr('cx', (d) => x(d.v)).attr('r', 4.5).attr('fill', (d) => d.color).attr('stroke', 'var(--color-panel)').attr('stroke-width', 1.5)
      .filter((d) => d.v == null || isNaN(d.v)).remove();
    if (nW) g.append('text').attr('x', W - 2).attr('y', 4).attr('text-anchor', 'end').text((d) => (d.n != null ? 'n = ' + LX.int(d.n) : ''));
    g.on('pointermove', (event, d) => tip.show(event, [d.label, ...(d.tip || [`${fmt(d.v)} (${fmt(d.lo)}–${fmt(d.hi)})`])]))
      .on('pointerleave', () => tip.hide());
    if (onClick) g.on('click', (event, d) => onClick(d));
  };

  // Stacked bars per year. value(key, year) -> number
  LX.stackChart = (el, years, keys, value, color, { yFmt, tipFmt, label }) => {
    el.replaceChildren();
    const rows = years.map((y) => Object.fromEntries([['y', y], ...keys.map((k) => [k, value(k, y) || 0])]));
    if (!rows.some((r) => keys.some((k) => r[k] > 0))) return LX.empty(el, 'Inga data för det här urvalet.', 'No data for this selection.');
    const W = Math.max(280, el.clientWidth), H = 300;
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const series = d3.stack().keys(keys)(rows);
    const top = d3.max(series.at(-1), (d) => d[1]) || 1;
    const y = d3.scaleLinear([0, top * 1.08], [H - 24, 8]).nice();
    const left = Math.max(...y.ticks(5).map((v) => LX.textWidth(svg, yFmt(v)))) + 10;
    const x = d3.scaleBand(years.map(String), [left, W - 4]).padding(0.25);
    svg.append('g').selectAll('line').data(y.ticks(5)).join('line').attr('x1', left).attr('x2', W - 4).attr('y1', y).attr('y2', y).attr('stroke', 'var(--cds-chart-grid)');
    LX.clean(svg.append('g').attr('transform', `translate(${left},0)`).call(d3.axisLeft(y).ticks(5).tickFormat(yFmt).tickSize(0))).call((g) => g.select('.domain').remove());
    LX.clean(svg.append('g').attr('transform', `translate(0,${H - 24})`).call(d3.axisBottom(x).tickValues(years.map(String).filter((v, i) => W >= 480 || i % 2 === 0)).tickSize(0).tickPadding(8)))
      .call((g) => g.select('.domain').attr('stroke', 'var(--cds-chart-axis)'));
    const tip = LX.tip(el);
    svg.append('g').selectAll('g').data(series).join('g').attr('fill', (s) => color(s.key))
      .selectAll('rect').data((s) => s).join('rect')
      .attr('x', (d) => x(String(d.data.y))).attr('width', x.bandwidth()).attr('y', (d) => y(d[1]))
      .attr('height', (d) => Math.max(0, y(d[0]) - y(d[1]) - (d[1] > d[0] ? 1 : 0)))
      .on('pointermove', (event, d) => tip.show(event, [String(d.data.y), ...keys.map((k) => `${label(k)}: ${tipFmt(d.data[k])}`),
        ...(keys.length > 1 ? [`${LX.t('Totalt', 'Total')}: ${tipFmt(d3.sum(keys, (k) => d.data[k]))}`] : [])]))
      .on('pointerleave', () => tip.hide());
    if (W >= 420) svg.append('g').selectAll('text').data(rows).join('text').attr('text-anchor', 'middle')
      .attr('x', (r) => x(String(r.y)) + x.bandwidth() / 2).attr('y', (r) => y(d3.sum(keys, (k) => r[k])) - 4)
      .text((r) => { const v = d3.sum(keys, (k) => r[k]); return v > 0 ? yFmt(v) : ''; });
  };

  // Grant rates and Wilson intervals for every row of the cube, for both counting methods
  dash.calc('rates', {
    inputs: ['cube'],
    title: 'Grant rate per cube row',
    description: 'Granted / decided, with a 95 % Wilson interval, by first subject (rate) and fractionally (ratef).',
    fn: (cube) => {
      const num = (v) => (v === '' || v == null ? null : Number(v));
      const wilson = (k, n) => {
        if (n == null || k == null || !(n > 0)) return [null, null, null];
        const z = 1.96, p = k / n, d = 1 + (z * z) / n;
        const c = (p + (z * z) / (2 * n)) / d;
        const h = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / d;
        return [p, Math.max(0, c - h), Math.min(1, c + h)];
      };
      return cube.map((r) => {
        const n = num(r.n), bev = num(r.bev), nf = num(r.nf), bevf = num(r.bevf);
        const [rate, lo, hi] = wilson(bev, n);
        const [ratef, lof, hif] = wilson(bevf, nf);
        return {
          finansiar: r.finansiar, ar: String(r.ar), larosate: r.larosate, kon: r.kon, omrade: String(r.omrade), grupp: String(r.grupp),
          n, bev, rate, lo, hi, msek: num(r.msek), nf, bevf, ratef, lof, hif, msekf: num(r.msekf),
        };
      });
    },
  });

  // Controls in the HTML: buttons set a parameter
  const OM_RESET = { omr: { grp: '*' }, dim: { tvals: [] } };
  for (const b of document.querySelectorAll('.lx [data-param]')) {
    b.addEventListener('click', () => {
      if (b.disabled) return;
      const k = b.dataset.param, v = b.dataset.value;
      if (k === 'tvals') return dash.setParams({ tvals: [] }); // back to the default set
      dash.setParams({ [k]: v, ...(OM_RESET[k] || {}) });
      if (k === 'tab') dash.setLink(v);
    });
  }
  for (const b of document.querySelectorAll('#lx-resetall')) {
    b.addEventListener('click', () => {
      const keep = LX.p();
      dash.resetParams();
      dash.setParams({ ...LX.DEFAULTS, lang: keep.lang, tab: keep.tab, dim: keep.dim, view: keep.view, pris: keep.pris });
    });
  }

  // State that is not text: language, open tab, pressed buttons, filters that apply, parts shown
  dash.onData(() => {
    const p = LX.p();
    for (const root of document.querySelectorAll('.lx')) {
      root.classList.toggle('lang-en', p.lang === 'en');
      root.classList.toggle('lang-sv', p.lang !== 'en');
    }
    for (const s of document.querySelectorAll('.lx [data-tab]')) s.hidden = s.dataset.tab !== p.tab;
    for (const b of document.querySelectorAll('.lx [data-param]')) b.setAttribute('aria-pressed', String(String(p[b.dataset.param]) === b.dataset.value));
    const ok = LX.applies();
    for (const f of document.querySelectorAll('.lx [data-filter]')) {
      const on = ok.has(f.dataset.filter);
      f.classList.toggle('off', !on);
      f.setAttribute('aria-disabled', String(!on));
      for (const c of f.querySelectorAll('button, select')) c.disabled = !on;
    }
    for (const el of document.querySelectorAll('#lx-timectl, #lx-pinrow')) el.hidden = p.view !== 'time';
    for (const el of document.querySelectorAll('#lx-sexbox')) el.hidden = p.dim !== 'kon';
    for (const el of document.querySelectorAll('#lx-uniall')) el.hidden = p.uni !== '*' && !p.uni.startsWith('_') ? true : false;
    for (const el of document.querySelectorAll('#lx-uniprofile')) el.hidden = p.uni === '*' || p.uni.startsWith('_');
    for (const el of document.querySelectorAll('.lx-filters, .lx-filternote, .lx-selbar')) el.hidden = p.tab === 'about';
  });
