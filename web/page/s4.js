  // 2. Grant rates: one explorer for every way of grouping, as a ranking or over time
  LX.overFor = (dim, v) => (dim === 'omrade' ? { omrade: v, grupp: '*' } : dim === 'grupp' ? { grupp: v } : { [dim]: v });
  // Grant rate of one group (v, or '*' for the whole selection) in one year (or '*')
  LX.rateOf = (dim, v, ar) => {
    const p = LX.p();
    if (LX.CUBE_DIMS.includes(dim)) {
      const r = LX.m(LX.get(LX.where({ ...LX.overFor(dim, v), ar })));
      return r ? { n: r.n, bev: r.bev, rate: r.rate, lo: r.lo, hi: r.hi } : null;
    }
    const rows = LX.rows(dim === 'bidragstyp' ? 'grant_types' : 'interdisciplinarity');
    if (!rows) return null;
    const r = dim === 'bidragstyp'
      ? rows.find((q) => q.finansiar === p.fin && String(q.ar) === String(ar) && q.kon === p.kon && q.bidragstyp === v)
      : rows.find((q) => q.finansiar === p.fin && String(q.ar) === String(ar) && q.typ === v);
    if (!r) return null;
    const n = LX.num(r.n), bev = LX.num(r.bev);
    const [rate, lo, hi] = LX.wilson(bev, n);
    return { n, bev, rate, lo, hi };
  };
  LX.rateValues = (dim) => {
    const p = LX.p();
    if (dim === 'bidragstyp') return Object.keys(LX.TYP);
    if (dim === 'bredd') return Object.keys(LX.BREDD);
    let vals = LX.values(dim).filter((v) => v !== '_unknown' && v !== '_none');
    if (dim === 'grupp' && p.omr !== '*') vals = vals.filter((v) => v.startsWith(p.omr));
    return vals;
  };
  LX.ready = (dim) => (LX.CUBE_DIMS.includes(dim) ? !!LX.index() : !!LX.rows(dim === 'bidragstyp' ? 'grant_types' : 'interdisciplinarity'));
  LX.trendVals = () => {
    const p = LX.p();
    const dim = p.dim;
    if ((p.tvals || []).length) return p.tvals;
    if (dim === 'finansiar') return LX.FIN;
    if (dim === 'omrade') return ['1', '2', '3', '4', '5', '6'];
    if (dim === 'kon') return ['K', 'M'];
    if (dim === 'bredd') return Object.keys(LX.BREDD);
    if (dim === 'bidragstyp') return p.fin === 'VINNOVA' ? ['vinnova'] : ['projekt_oppen', 'projekt_riktad', 'karriar_postdok', 'karriar_tidig'];
    // Universities and subject groups: the six largest for the current filters
    return LX.rateValues(dim).filter((v) => !v.startsWith('_')).map((v) => ({ v, r: LX.rateOf(dim, v, '*') }))
      .filter((d) => d.r).sort((x, y) => y.r.n - x.r.n).slice(0, 6).map((d) => d.v);
  };
  LX.trendColor = (dim, v, i) => (dim === 'finansiar' ? LX.finColor(v) : dash.colors[i % dash.colors.length]);
  LX.rankItems = () => {
    const p = LX.p();
    const dim = p.dim;
    return LX.rateValues(dim).map((v) => {
      const r = LX.rateOf(dim, v, p.ar);
      if (!r || !(r.n >= 20)) return null;
      return { key: v, label: LX.name(dim, v), v: r.rate, lo: r.lo, hi: r.hi, n: r.n, bev: r.bev,
        color: dim === 'finansiar' ? LX.finColor(v) : dash.colors[0],
        tip: [`${LX.t('Beviljandegrad', 'Grant rate')}: ${LX.pct(r.rate)} (${LX.pct(r.lo)}–${LX.pct(r.hi)})`, `${LX.t('Beviljade', 'Granted')}: ${LX.int(r.bev)} / ${LX.int(r.n)}`] };
    }).filter(Boolean).sort((a, b) => b.v - a.v);
  };
  LX.timeSeries = () => {
    const p = LX.p();
    const dim = p.dim;
    const pts = (v) => d3.range(LX.Y0, LX.Y1() + 1).map((y) => {
      const r = LX.rateOf(dim, v, String(y));
      return r && r.n >= 20 ? { x: y, y: r.rate, lo: r.lo, hi: r.hi, n: r.n } : null;
    }).filter(Boolean);
    const vals = LX.trendVals();
    return [{ key: '*', label: LX.t('Hela urvalet', 'Whole selection'), color: 'var(--cds-chart-muted)', dash: true, points: pts('*') },
      ...vals.map((v, i) => ({ key: v, label: LX.name(dim, v), color: LX.trendColor(dim, v, i), points: pts(v) }))];
  };

  dash.draw('rate_headline', (el) => {
    const p = LX.p();
    if (!LX.ready(p.dim)) { el.textContent = '—'; return; }
    if (p.view === 'rank') {
      const it = LX.rankItems();
      const all = LX.rateOf(p.dim, '*', p.ar);
      if (it.length < 2) { el.textContent = LX.t('För få grupper med minst 20 beslut för att jämföra.', 'Too few groups with at least 20 decisions to compare.'); return; }
      const hi = it[0], lo = it.at(-1);
      LX.sentence(el, LX.lang() === 'en'
        ? ['Highest: ', [hi.label], ` (${LX.pct(hi.v)}). Lowest: `, [lo.label], ` (${LX.pct(lo.v)}). Whole selection: `, [all ? LX.pct(all.rate) : '—'], `. ${it.length} groups with at least 20 decisions.`]
        : ['Högst: ', [hi.label], ` (${LX.pct(hi.v)}). Lägst: `, [lo.label], ` (${LX.pct(lo.v)}). Hela urvalet: `, [all ? LX.pct(all.rate) : '—'], `. ${it.length} grupper med minst 20 beslut.`]);
    } else {
      const s = LX.timeSeries();
      const F = LX.FULL();
      const a = s[0].points.find((q) => q.x === 2017), b = s[0].points.find((q) => q.x === F);
      if (!a || !b) { el.textContent = LX.t(`Det finns inte data för hela perioden 2017–${F} för det här urvalet.`, `There is no data for the whole of 2017–${F} for this selection.`); return; }
      const fall = s.slice(1).map((x) => ({ x, a: x.points.find((q) => q.x === 2017), b: x.points.find((q) => q.x === F) }))
        .filter((d) => d.a && d.b).sort((u, v) => (u.b.y - u.a.y) - (v.b.y - v.a.y))[0];
      const parts = LX.lang() === 'en'
        ? ['For the whole selection the grant rate went from ', [LX.pct(a.y)], ' in 2017 to ', [LX.pct(b.y)], ` in ${F}.`]
        : ['För hela urvalet gick beviljandegraden från ', [LX.pct(a.y)], ' 2017 till ', [LX.pct(b.y)], ` ${F}.`];
      if (fall) parts.push(...(LX.lang() === 'en'
        ? [' Largest fall among those shown: ', [fall.x.label], ` (${LX.pct(fall.a.y)} → ${LX.pct(fall.b.y)}).`]
        : [' Störst nedgång bland de visade: ', [fall.x.label], ` (${LX.pct(fall.a.y)} → ${LX.pct(fall.b.y)}).`]));
      LX.sentence(el, parts);
    }
  });

  dash.draw('rate_chart', (el) => {
    const p = LX.p();
    if (!LX.ready(p.dim)) { el.replaceChildren(); return; }
    if (p.view === 'rank') {
      const all = LX.rateOf(p.dim, '*', p.ar);
      const pinned = new Set(p.tvals || []);
      LX.dotChart(el, LX.rankItems(), {
        fmt: (v) => LX.pct(v, 0), ref: all ? all.rate : null, pinned,
        onClick: (d) => {
          const cur = (LX.p().tvals || []).length ? LX.p().tvals : [];
          const next = cur.includes(d.key) ? cur.filter((x) => x !== d.key) : [...cur, d.key].slice(-8);
          dash.setParams({ tvals: next, view: 'time' });
        },
      });
    } else {
      LX.lineChart(el, LX.timeSeries(), { yFmt: (v) => LX.pct(v, 0), band: LX.trendVals().length <= 3 });
    }
  });

  dash.draw('trend_add', (sel) => {
    const p = LX.p();
    if (!LX.ready(p.dim)) { sel.replaceChildren(); return; }
    const cur = LX.trendVals();
    const vals = LX.rateValues(p.dim).filter((v) => !cur.includes(v));
    sel.replaceChildren(new Option(LX.t('+ Lägg till …', '+ Add …'), ''), ...vals.map((v) => new Option(LX.name(p.dim, v), v)));
    sel.value = '';
    sel.disabled = !vals.length;
    sel.onchange = () => { if (sel.value) dash.setParams({ tvals: [...cur, sel.value].slice(-8) }); };
  });
  dash.draw('pins', (el) => {
    const p = LX.p();
    if (!LX.ready(p.dim)) { el.replaceChildren(); return; }
    const cur = LX.trendVals();
    el.replaceChildren(...cur.map((v, i) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'lx-pin';
      b.style.borderColor = LX.trendColor(p.dim, v, i);
      b.textContent = LX.name(p.dim, v) + '  ×';
      b.title = LX.t('Ta bort', 'Remove');
      b.onclick = () => dash.setParams({ tvals: cur.filter((x) => x !== v) });
      return b;
    }));
  });

  // Sex: odds ratios from the precomputed models
  const sexRows = () => {
    const g = dash.data('sex_or');
    return g.status === 'ok' ? g.data.map((r) => ({ ...r, or: +r.or, lag: +r.lag, hog: +r.hog, n: +r.n, p: +r.p })) : null;
  };
  const orFmt = (v) => LX.loc[LX.lang()].format('.2f')(v);
  dash.draw('sex_or', (el) => {
    const rows = sexRows();
    if (!rows) { el.replaceChildren(); return; }
    const metods = [['crude', 'var(--cds-chart-muted)', LX.t('Okorrigerad', 'Crude')], ['within_call', 'var(--color-fg)', LX.t('Inom utlysning', 'Within call')], ['adjusted', 'var(--cds-chart-reference)', LX.t('Justerad', 'Adjusted')]];
    const items = [];
    for (const f of LX.FIN) for (const [m, c, ml] of metods) {
      const r = rows.find((q) => q.finansiar === f && q.omrade === '*' && q.metod === m);
      if (r) items.push({ key: f + m, label: m === 'within_call' ? LX.FIN_NAME[f] : '', v: r.or, lo: r.lag, hi: r.hog, color: c,
        tip: [LX.FIN_NAME[f], `${ml}: OR ${orFmt(r.or)} (${orFmt(r.lag)}–${orFmt(r.hog)})`, `p = ${r.p < 0.001 ? '< 0.001' : orFmt(r.p)}`] });
    }
    LX.dotChart(el, items, { fmt: orFmt, ref: 1, logX: true, rows: 14 });
  });
  dash.draw('sex_area', (el) => {
    const rows = sexRows();
    if (!rows || !LX.labels().size) { el.replaceChildren(); return; }
    const p = LX.p();
    const fins = p.fin === '*' ? LX.FIN : [p.fin];
    const items = [];
    for (const a of ['1', '2', '3', '4', '5', '6']) {
      let first = true;
      for (const f of fins) {
        const r = rows.find((q) => q.finansiar === f && String(q.omrade) === a && q.metod === 'within_call');
        if (!r || !(r.hog / r.lag < 6)) continue;
        const j = rows.find((q) => q.finansiar === f && String(q.omrade) === a && q.metod === 'adjusted');
        items.push({ key: a + f, label: first ? LX.name('omrade', a) : '', v: r.or, lo: r.lag, hi: r.hog, n: r.n, color: LX.finColor(f),
          tip: [`${LX.FIN_NAME[f]}, ${LX.name('omrade', a)}`,
            `${LX.t('Inom utlysning', 'Within call')}: OR ${orFmt(r.or)} (${orFmt(r.lag)}–${orFmt(r.hog)}), p ${r.p < 0.001 ? '< 0.001' : '= ' + orFmt(r.p)}`,
            ...(j ? [`${LX.t('Justerad (år, bidragstyp)', 'Adjusted (year, grant type)')}: OR ${orFmt(j.or)} (${orFmt(j.lag)}–${orFmt(j.hog)}), p ${j.p < 0.001 ? '< 0.001' : '= ' + orFmt(j.p)}`] : [])] });
        first = false;
      }
    }
    LX.dotChart(el, items, { fmt: orFmt, ref: 1, logX: true, rows: 14 });
  });
  dash.draw('sex_year', (el) => {
    if (!LX.index()) { el.replaceChildren(); return; }
    const pts = LX.values('ar').map((y) => {
      const k = LX.m(LX.get(LX.where({ ar: y, kon: 'K' })));
      const m = LX.m(LX.get(LX.where({ ar: y, kon: 'M' })));
      if (!k || !m || k.n < 20 || m.n < 20) return null;
      const d = k.rate - m.rate;
      const se = Math.sqrt((k.rate * (1 - k.rate)) / k.n + (m.rate * (1 - m.rate)) / m.n);
      return { x: +y, y: d * 100, lo: (d - 1.96 * se) * 100, hi: (d + 1.96 * se) * 100, n: k.n + m.n };
    }).filter(Boolean);
    LX.lineChart(el, [{ key: 'diff', label: LX.t('Kvinnor − män', 'Women − men'), color: dash.colors[0], points: pts }],
      { yFmt: (v) => LX.loc[LX.lang()].format('+.0f')(v), zero: true, refY: 0 });
  });
