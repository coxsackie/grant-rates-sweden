  // 3. The money
  LX.bn = (x) => LX.loc[LX.lang()].format(',.1f')(x);
  const fundsTime = (matt) => {
    const rows = LX.rows('funds_time');
    if (!rows) return null;
    const kol = LX.p().pris === 'lopande' ? 'lopande' : 'fast';
    const m = new Map(rows.filter((r) => r.matt === matt).map((r) => [r.finansiar + '|' + r.ar, LX.num(r[kol])]));
    return (f, y) => m.get(f + '|' + y);
  };
  const fundsStack = (matt, years) => (el) => {
    const v = fundsTime(matt);
    if (!v) { el.replaceChildren(); return; }
    LX.stackChart(el, years(), LX.fins(), (f, y) => (v(f, y) || 0) / 1000, LX.finColor,
      { yFmt: (x) => LX.bn(x), tipFmt: (x) => LX.bn(x) + LX.t(' mdkr', ' bn SEK'), label: (f) => LX.FIN_NAME[f] });
  };
  dash.draw('f_committed', fundsStack('committed', () => d3.range(LX.Y0, LX.Y1() + 1)));
  dash.draw('f_paid', fundsStack('paid', () => d3.range(LX.Y0, LX.FULL() + 1)));
  const grantLines = (matt, kol) => (el) => {
    const rows = LX.rows('funds_time');
    if (!rows) { el.replaceChildren(); return; }
    const k = kol || (LX.p().pris === 'lopande' ? 'lopande' : 'fast');
    const series = LX.fins().map((f) => ({
      key: f, label: LX.FIN_NAME[f], color: LX.finColor(f),
      points: rows.filter((r) => r.matt === matt && r.finansiar === f && LX.num(r[k]) != null)
        .map((r) => ({ x: +r.ar, y: LX.num(r[k]), n: LX.num(r.n) })),
    }));
    LX.lineChart(el, series, { yFmt: (v) => LX.loc[LX.lang()].format(',.1f')(v), band: false, zero: true });
  };
  dash.draw('f_grant', grantLines('median_grant'));
  dash.draw('f_grant_year', grantLines('median_grant_year', 'fast'));

  // Funds against prices: three-year moving averages (big calls come every other year), indexed to 2017–2019 = 100
  const indexSeries = () => {
    const rows = LX.rows('funds_time');
    if (!rows) return null;
    const fins = LX.fins();
    const funds = new Map(d3.range(2017, LX.FULL() + 1).map((y) => [y, d3.sum(rows.filter((r) => r.matt === 'committed' && +r.ar === y && fins.includes(r.finansiar)), (r) => LX.num(r.lopande))]));
    const kpi = new Map(rows.filter((r) => r.matt === 'kpi').map((r) => [+r.ar, LX.num(r.lopande)]));
    const mv = (m, y) => d3.mean([y - 2, y - 1, y], (t) => m.get(t));
    const yrs = d3.range(2019, LX.FULL() + 1).filter((y) => [y - 2, y - 1, y].every((t) => funds.get(t) > 0 && kpi.get(t)));
    if (!yrs.length) return null;
    const f0 = mv(funds, 2019), k0 = mv(kpi, 2019);
    return {
      funds: yrs.map((y) => ({ x: y, y: (mv(funds, y) / f0) * 100 })),
      kpi: yrs.map((y) => ({ x: y, y: (mv(kpi, y) / k0) * 100 })),
    };
  };
  dash.draw('f_index', (el) => {
    const s = indexSeries();
    if (!s) { el.replaceChildren(); return; }
    LX.lineChart(el, [
      { key: 'funds', label: LX.t('Beviljade medel', 'Funds granted'), color: dash.colors[0], points: s.funds },
      { key: 'kpi', label: LX.t('Priser (KPI)', 'Prices (CPI)'), color: 'var(--cds-chart-muted)', dash: true, points: s.kpi },
    ], { yFmt: (v) => LX.int(v), band: false, refY: 100 });
  });
  dash.draw('index_headline', (el) => {
    const s = indexSeries();
    if (!s || !s.funds.length) { el.textContent = '—'; return; }
    const at = (arr, y) => (arr.find((p) => p.x === y) || {}).y;
    // Last point (the last three full years) against the first (2017–2019), deflated by the price index
    const F = LX.FULL();
    const real = at(s.funds, F) / at(s.kpi, F) - 1;
    if (isNaN(real)) { el.textContent = '—'; return; }
    LX.sentence(el, LX.lang() === 'en'
      ? [`Adjusted for prices, the funds granted per year in ${F - 2}–${F} were `, [LX.pct(Math.abs(real), 0)], real < 0 ? ' lower' : ' higher', ' than in 2017–2019', LX.p().fin === '*' ? ' (all four funders).' : ` (${LX.FIN_NAME[LX.p().fin]}).`]
      : [`Räknat i fast pris var de beviljade medlen per år ${F - 2}–${F} `, [LX.pct(Math.abs(real), 0)], real < 0 ? ' lägre' : ' högre', ' än 2017–2019', LX.p().fin === '*' ? ' (alla fyra finansiärer).' : ` (${LX.FIN_NAME[LX.p().fin]}).`]);
  });

  // Where the money goes: 20 universities, share per funder (or amount for one funder)
  const uniMix = () => {
    const rows = LX.rows('funds');
    if (!rows) return null;
    const fins = LX.fins();
    const m = d3.rollup(rows.filter((r) => fins.includes(r.finansiar)), (v) => d3.sum(v, (r) => LX.num(r.msek) || 0), (r) => r.larosate, (r) => r.finansiar);
    return [...m].map(([u, byF]) => ({ u, byF, tot: d3.sum([...byF.values()]) })).sort((a, b) => b.tot - a.tot).slice(0, 20);
  };
  dash.draw('uni_mix', (el) => {
    const data = uniMix();
    el.replaceChildren();
    if (!data) return;
    const fins = LX.fins();
    const share = fins.length > 1;
    const W = Math.max(280, el.clientWidth), rowH = 22, H = data.length * rowH + 30;
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const labW = Math.min(W * 0.42, Math.max(...data.map((d) => LX.textWidth(svg, d.u))) + 10);
    const totW = Math.max(...data.map((d) => LX.textWidth(svg, LX.msek(d.tot)))) + 10;
    const x = d3.scaleLinear([0, share ? 1 : d3.max(data, (d) => d.tot)], [labW, W - totW - 4]);
    const tip = LX.tip(el);
    data.forEach((d, i) => {
      const y = 4 + i * rowH;
      svg.append('text').attr('x', labW - 8).attr('y', y + rowH / 2 + 4).attr('text-anchor', 'end').text(d.u);
      let acc = 0;
      for (const f of fins) {
        const v = d.byF.get(f) || 0;
        const w = share ? v / d.tot : v;
        svg.append('rect').attr('x', x(acc)).attr('y', y + 3).attr('height', rowH - 6).attr('width', Math.max(0, x(acc + w) - x(acc) - (share ? 1 : 0)))
          .attr('fill', LX.finColor(f))
          .on('pointermove', (event) => tip.show(event, [d.u, ...fins.map((g) => `${LX.FIN_NAME[g]}: ${LX.msek(d.byF.get(g) || 0)} (${LX.pct((d.byF.get(g) || 0) / d.tot, 0)})`)]))
          .on('pointerleave', () => tip.hide());
        acc += w;
      }
      svg.append('text').attr('x', W - 2).attr('y', y + rowH / 2 + 4).attr('text-anchor', 'end').text(LX.msek(d.tot));
    });
    LX.clean(svg.append('g').attr('transform', `translate(0,${H - 24})`).call(d3.axisBottom(x).ticks(5).tickFormat(share ? (v) => LX.pct(v, 0) : (v) => LX.msek(v)).tickSize(0).tickPadding(8)))
      .call((g) => g.select('.domain').attr('stroke', 'var(--cds-chart-axis)'));
  });
  dash.draw('uni_mix_legend', (el) => {
    if (!LX.rows('funds')) { el.replaceChildren(); return; }
    el.replaceChildren(...LX.fins().map((f) => {
      const s = document.createElement('span');
      const i = document.createElement('i');
      i.style.background = LX.finColor(f);
      s.append(i, document.createTextNode(LX.FIN_NAME[f]));
      return s;
    }));
  });
