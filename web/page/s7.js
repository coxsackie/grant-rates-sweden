  // 5. University: actual against expected grants
  const ueRows = () => LX.rows('university_expected');
  const ratioFmt = (v) => LX.dec(v, 2);
  dash.draw('oe_rank', (el) => {
    const rows = ueRows();
    if (!rows) { el.replaceChildren(); return; }
    const p = LX.p();
    const items = rows.filter((r) => r.finansiar === p.fin && String(r.ar) === '*' && +r.n >= 100 && !LX.isInst(r.larosate)).map((r) => ({
      key: r.larosate, label: r.larosate, v: +r.kvot, lo: +r.kvot_lag, hi: +r.kvot_hog, n: +r.n,
      color: +r.kvot_lag > 1 ? dash.colors[2] : +r.kvot_hog < 1 ? dash.colors[1] : 'var(--cds-chart-muted)',
      tip: [`${LX.t('Faktiskt', 'Actual')}: ${LX.int(+r.bev)} ${LX.t('beviljade', 'granted')} (${LX.pct(+r.bev / +r.n)})`,
        `${LX.t('Förväntat', 'Expected')}: ${LX.dec(+r.forvantat, 0)} (${LX.pct(+r.forvantat / +r.n)})`,
        `${LX.t('Kvot', 'Ratio')}: ${ratioFmt(+r.kvot)} (${ratioFmt(+r.kvot_lag)}–${ratioFmt(+r.kvot_hog)})`],
    })).sort((a, b) => b.v - a.v);
    LX.dotChart(el, items, { fmt: ratioFmt, ref: 1, logX: true, onClick: (d) => dash.setParams({ uni: d.key }) });
  });
  dash.draw('uni_tiles', (el) => {
    const rows = ueRows();
    if (!rows) { el.replaceChildren(); return; }
    const p = LX.p();
    const r = rows.find((q) => q.larosate === p.uni && q.finansiar === p.fin && String(q.ar) === '*');
    if (!r) return LX.empty(el, 'För få ansökningar från lärosätet för den här finansiären (färre än 20).', 'Too few applications from the university for this funder (fewer than 20).');
    const tile = (sv, en, big, note) => {
      const d = document.createElement('div');
      d.className = 'lx-kpi';
      const l = document.createElement('span'); l.className = 'lbl'; l.textContent = LX.t(sv, en);
      const b = document.createElement('span'); b.className = 'big'; b.textContent = big;
      const n = document.createElement('span'); n.className = 'note'; n.textContent = note;
      d.append(l, b, n);
      return d;
    };
    el.replaceChildren(
      tile('Faktisk beviljandegrad', 'Actual grant rate', LX.pct(+r.bev / +r.n), LX.t(`${LX.int(+r.bev)} av ${LX.int(+r.n)} ansökningar`, `${LX.int(+r.bev)} of ${LX.int(+r.n)} applications`)),
      tile('Förväntad beviljandegrad', 'Expected grant rate', LX.pct(+r.forvantat / +r.n), LX.t(`${LX.dec(+r.forvantat, 0)} förväntade beviljade`, `${LX.dec(+r.forvantat, 0)} expected grants`)),
      tile('Faktiskt / förväntat', 'Actual / expected', ratioFmt(+r.kvot), LX.t(`95 % KI ${ratioFmt(+r.kvot_lag)}–${ratioFmt(+r.kvot_hog)}`, `95 % CI ${ratioFmt(+r.kvot_lag)}–${ratioFmt(+r.kvot_hog)}`)),
    );
  });
  dash.draw('uni_trend', (el) => {
    const rows = ueRows();
    if (!rows) { el.replaceChildren(); return; }
    const u = rows.filter((q) => q.larosate === LX.p().uni && q.finansiar === '*' && String(q.ar) !== '*').sort((a, b) => +a.ar - +b.ar);
    LX.lineChart(el, [
      { key: 'act', label: LX.t('Faktisk', 'Actual'), color: dash.colors[0], points: u.map((r) => ({ x: +r.ar, y: +r.bev / +r.n, n: +r.n })) },
      { key: 'exp', label: LX.t('Förväntad', 'Expected'), color: 'var(--cds-chart-muted)', dash: true, points: u.map((r) => ({ x: +r.ar, y: +r.forvantat / +r.n, n: +r.n })) },
    ], { yFmt: (v) => LX.pct(v, 0), band: false });
  });
  dash.draw('uni_oe_fin', (el) => {
    const rows = ueRows();
    if (!rows) { el.replaceChildren(); return; }
    const items = LX.FIN.map((f) => rows.find((q) => q.larosate === LX.p().uni && q.finansiar === f && String(q.ar) === '*')).filter(Boolean).map((r) => ({
      key: r.finansiar, label: LX.FIN_NAME[r.finansiar], v: +r.kvot, lo: +r.kvot_lag, hi: +r.kvot_hog, n: +r.n, color: LX.finColor(r.finansiar),
      tip: [`${LX.t('Faktisk', 'Actual')}: ${LX.pct(+r.bev / +r.n)}, ${LX.t('förväntad', 'expected')}: ${LX.pct(+r.forvantat / +r.n)}`, `${LX.t('Kvot', 'Ratio')}: ${ratioFmt(+r.kvot)} (${ratioFmt(+r.kvot_lag)}–${ratioFmt(+r.kvot_hog)})`],
    }));
    LX.dotChart(el, items, { fmt: ratioFmt, ref: 1, logX: true, rows: 30 });
  });
  const fundsFor = () => {
    const rows = LX.rows('funds');
    return rows ? rows.filter((r) => r.larosate === LX.p().uni) : null;
  };
  dash.draw('uni_funds', (el) => {
    const rows = fundsFor();
    if (!rows) { el.replaceChildren(); return; }
    if (!rows.length) return LX.empty(el, 'Inga beviljade medel registrerade för lärosätet.', 'No granted funds recorded for this university.');
    LX.stackChart(el, d3.range(LX.Y0, LX.Y1() + 1), LX.FIN, (f, y) => {
      const r = rows.find((q) => String(q.ar) === String(y) && q.finansiar === f);
      return r ? LX.num(r.msek) || 0 : 0;
    }, LX.finColor, { yFmt: (x) => LX.int(x), tipFmt: (x) => LX.msek(x), label: (f) => LX.FIN_NAME[f] });
  });
  dash.draw('uni_funds_legend', (el) => {
    const rows = fundsFor();
    if (!rows) { el.replaceChildren(); return; }
    const tot = LX.FIN.map((f) => [f, d3.sum(rows.filter((r) => r.finansiar === f), (r) => LX.num(r.msek) || 0)]);
    const all = d3.sum(tot, (d) => d[1]);
    el.replaceChildren(...tot.map(([f, v]) => {
      const s = document.createElement('span');
      const i = document.createElement('i');
      i.style.background = LX.finColor(f);
      s.append(i, document.createTextNode(`${LX.FIN_NAME[f]} ${LX.msek(v)} (${all ? LX.pct(v / all, 0) : '—'})`));
      return s;
    }));
  });
  dash.draw('uni_area', (el) => {
    if (!LX.index()) { el.replaceChildren(); return; }
    const p = LX.p();
    const items = ['1', '2', '3', '4', '5', '6'].map((a) => {
      const r = LX.mFirst(LX.get(LX.whereOnly({ finansiar: p.fin, larosate: p.uni, omrade: a })));
      const all = LX.mFirst(LX.get(LX.whereOnly({ finansiar: p.fin, omrade: a })));
      if (!r || r.n < 20) return null;
      return { key: a, label: LX.name('omrade', a), v: r.rate, lo: r.lo, hi: r.hi, n: r.n, ring: all ? all.rate : null, color: dash.colors[0],
        tip: [`${LX.t('Lärosätet', 'University')}: ${LX.pct(r.rate)} (${LX.pct(r.lo)}–${LX.pct(r.hi)})`, `${LX.t('Alla', 'All')}: ${all ? LX.pct(all.rate) : '—'}`] };
    }).filter(Boolean);
    LX.dotChart(el, items, { fmt: (v) => LX.pct(v, 0), rows: 30 });
  });
