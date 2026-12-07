  // 4. Competition
  const perGrant = () => LX.fins().map((f) => ({
    key: f, label: LX.FIN_NAME[f], color: LX.finColor(f),
    points: LX.values('ar').map((y) => {
      const r = LX.mFirst(LX.get(LX.whereOnly({ finansiar: f, ar: y })));
      return r && r.bev > 0 && r.n >= 20 ? { x: +y, y: r.n / r.bev, n: r.n } : null;
    }).filter(Boolean),
  }));
  dash.draw('per_grant', (el) => {
    if (!LX.index()) { el.replaceChildren(); return; }
    LX.lineChart(el, perGrant(), { yFmt: (v) => LX.dec(v), band: false, zero: true });
  });
  dash.draw('comp_headline', (el) => {
    if (!LX.index()) { el.textContent = '—'; return; }
    const F = LX.FULL();
    const s = perGrant().map((x) => ({ x, a: x.points.find((q) => q.x === F - 4), b: x.points.find((q) => q.x === F) })).filter((d) => d.a && d.b)
      .sort((u, v) => (v.b.y / v.a.y) - (u.b.y / u.a.y))[0];
    if (!s) { el.textContent = '—'; return; }
    LX.sentence(el, LX.lang() === 'en'
      ? ['Competition grew most at ', [s.x.label], ': from ', [LX.dec(s.a.y)], ` applications per grant in ${F - 4} to `, [LX.dec(s.b.y)], ` in ${F}.`]
      : ['Konkurrensen har ökat mest hos ', [s.x.label], ': från ', [LX.dec(s.a.y)], ` ansökningar per bidrag ${F - 4} till `, [LX.dec(s.b.y)], ` ${F}.`]);
  });
  const callRows = () => {
    const rows = LX.rows('calls');
    if (!rows) return null;
    const p = LX.p();
    return rows.filter((r) => (p.fin === '*' || r.finansiar === p.fin) && (p.ar === '*' || String(r.ar) === String(p.ar)))
      .map((r) => ({ ...r, ar: String(r.ar), beslutade: LX.num(r.beslutade), beviljade: LX.num(r.beviljade), rate: LX.num(r.beviljade) / LX.num(r.beslutade) }));
  };
  dash.draw('calls_scatter', (el) => {
    const rows = callRows();
    el.replaceChildren();
    if (!rows) return;
    const pts = rows.filter((r) => r.beslutade >= 20);
    if (!pts.length) return LX.empty(el, 'Inga utlysningar med minst 20 beslut.', 'No calls with at least 20 decisions.');
    const W = Math.max(280, el.clientWidth), H = 300;
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const y = d3.scaleLinear([0, 1], [H - 36, 8]);
    const left = LX.textWidth(svg, LX.pct(1, 0)) + 10;
    const x = d3.scaleLog([18, d3.max(pts, (r) => r.beslutade) * 1.1], [left, W - 8]);
    const xt = [20, 50, 100, 200, 500, 1000, 2000].filter((v) => v <= x.domain()[1]);
    svg.append('g').selectAll('line').data(y.ticks(5)).join('line').attr('x1', left).attr('x2', W - 8).attr('y1', y).attr('y2', y).attr('stroke', 'var(--cds-chart-grid)');
    LX.clean(svg.append('g').attr('transform', `translate(${left},0)`).call(d3.axisLeft(y).ticks(5).tickFormat((v) => LX.pct(v, 0)).tickSize(0))).call((g) => g.select('.domain').remove());
    LX.clean(svg.append('g').attr('transform', `translate(0,${H - 36})`).call(d3.axisBottom(x).tickValues(xt).tickFormat(LX.int).tickSize(0).tickPadding(8)))
      .call((g) => g.select('.domain').attr('stroke', 'var(--cds-chart-axis)'));
    svg.append('text').attr('x', W - 8).attr('y', H - 2).attr('text-anchor', 'end').text(LX.t('Beslutade ansökningar i utlysningen (log-skala)', 'Decided applications in the call (log scale)'));
    const tip = LX.tip(el);
    svg.append('g').selectAll('circle').data(pts).join('circle')
      .attr('cx', (r) => x(r.beslutade)).attr('cy', (r) => y(r.rate)).attr('r', 3.5)
      .attr('fill', (r) => LX.finColor(r.finansiar)).attr('opacity', 0.6)
      .on('pointermove', (event, r) => tip.show(event, [`${LX.FIN_NAME[r.finansiar]} ${r.ar}`, r.utlysning.length > 70 ? r.utlysning.slice(0, 68) + '…' : r.utlysning,
        `${LX.t('Beviljade', 'Granted')}: ${LX.int(r.beviljade)} / ${LX.int(r.beslutade)} (${LX.pct(r.rate)})`]))
      .on('pointerleave', () => tip.hide());
  });
  dash.calc('call_rates', {
    inputs: ['calls'],
    title: 'Grant rate per call',
    description: 'Granted / decided applications for each call and decision year.',
    fn: (calls) => calls.map((r) => ({ finansiar: r.finansiar, ar: String(r.ar), utlysning: r.utlysning, rate: Number(r.beviljade) / Number(r.beslutade) })),
  });
  LX.callQ = '';
  LX.callSort = { key: 'beslutade', dir: -1 };
  for (const q of document.querySelectorAll('#lx-callq')) q.addEventListener('input', () => { LX.callQ = q.value.trim().toLowerCase(); dash.draw('calls_table'); });
  for (const b of document.querySelectorAll('.lx-table [data-sort]')) {
    b.addEventListener('click', () => {
      const k = b.dataset.sort;
      LX.callSort = { key: k, dir: LX.callSort.key === k ? -LX.callSort.dir : (['utlysning', 'finansiar', 'bidragstyp'].includes(k) ? 1 : -1) };
      for (const th of document.querySelectorAll('.lx-table th')) th.removeAttribute('aria-sort');
      b.closest('th').setAttribute('aria-sort', LX.callSort.dir > 0 ? 'ascending' : 'descending');
      dash.draw('calls_table');
    });
  }
  dash.draw('calls_table', (tbody) => {
    let rows = callRows();
    if (!rows) { tbody.replaceChildren(); return; }
    if (LX.callQ) rows = rows.filter((r) => r.utlysning.toLowerCase().includes(LX.callQ));
    const { key, dir } = LX.callSort;
    rows.sort((a, b) => (typeof a[key] === 'number' ? (a[key] - b[key]) : String(a[key]).localeCompare(String(b[key]), 'sv')) * dir);
    const enc = (v) => encodeURIComponent(v);
    tbody.replaceChildren(...rows.slice(0, 400).map((r) => {
      const tr = document.createElement('tr');
      tr.dataset.key = [r.finansiar, r.ar, r.utlysning].map(enc).join(',');
      const cells = [LX.FIN_NAME[r.finansiar], r.ar, r.utlysning, LX.name('bidragstyp', r.bidragstyp), LX.int(r.beslutade), LX.int(r.beviljade), LX.pct(r.rate)];
      cells.forEach((c, i) => {
        const td = document.createElement('td');
        td.textContent = c;
        if (i >= 4) td.className = 'num';
        tr.appendChild(td);
      });
      return tr;
    }));
  });
