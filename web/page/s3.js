  // 1. Overview: key findings in words, small charts per funder, volume per year
  LX.go = (params) => () => { dash.setParams(params); if (params.tab) dash.setLink(params.tab); window.scrollTo({ top: 0 }); };
  dash.draw('headlines', (ul) => {
    if (!LX.index()) { ul.replaceChildren(); return; }
    const items = [];
    const add = (parts, label, params) => items.push({ parts, label, params });
    const F = LX.FULL(), F4 = String(F - 4), FS = String(F);
    const rate = (f, y) => LX.mFirst(LX.get(LX.whereOnly({ finansiar: f, ar: y })));
    // 1: the funder whose grant rate changed most over the last four full years
    const ch = LX.FIN.map((f) => ({ f, a: rate(f, F4), b: rate(f, FS) })).filter((d) => d.a && d.b)
      .sort((x, y) => Math.abs(y.b.rate - y.a.rate) - Math.abs(x.b.rate - x.a.rate))[0];
    if (ch) add(LX.lang() === 'en'
      ? [`At ${LX.FIN_NAME[ch.f]} the grant rate went from `, [LX.pct(ch.a.rate)], ` in ${F4} to `, [LX.pct(ch.b.rate)], ` in ${FS}, the largest change among the four funders.`]
      : [`Hos ${LX.FIN_NAME[ch.f]} gick beviljandegraden från `, [LX.pct(ch.a.rate)], ` ${F4} till `, [LX.pct(ch.b.rate)], ` ${FS}, den största förändringen bland de fyra finansiärerna.`],
    LX.t('Se beviljandegrad', 'See grant rates'), { tab: 'rate', dim: 'finansiar', view: 'time', tvals: [] });
    // 2: applications per grant, all funders
    const a = rate('*', F4), b = rate('*', FS);
    if (a && b) add(LX.lang() === 'en'
      ? ['It took ', [LX.dec(b.n / b.bev)], ` applications per grant in ${FS}, against `, [LX.dec(a.n / a.bev)], ` in ${F4}.`]
      : ['Det gick ', [LX.dec(b.n / b.bev)], ` ansökningar på varje beviljat bidrag ${FS}, mot `, [LX.dec(a.n / a.bev)], ` ${F4}.`],
    LX.t('Se konkurrensen', 'See competition'), { tab: 'competition' });
    // 3: funds in fixed prices, 2017–2019 against the last three full years
    const ft = LX.rows('funds_time');
    if (ft) {
      const sum = (years) => d3.sum(ft.filter((r) => r.matt === 'committed' && years.includes(+r.ar)), (r) => LX.num(r.fast)) / years.length;
      const f1 = sum([2017, 2018, 2019]), f2 = sum([F - 2, F - 1, F]);
      const kpi = new Map(ft.filter((r) => r.matt === 'kpi').map((r) => [+r.ar, LX.num(r.lopande)]));
      if (f1 && f2 && kpi.get(2018) && kpi.get(F - 1)) add(LX.lang() === 'en'
        ? ['Measured in fixed prices, the funds granted per year were ', [LX.pct(Math.abs(f2 / f1 - 1), 0)], f2 < f1 ? ' lower' : ' higher', ` in ${F - 2}–${F} than in 2017–2019, while prices rose `, [LX.pct(kpi.get(F - 1) / kpi.get(2018) - 1, 0)], '.']
        : ['I fast pris var de beviljade medlen per år ', [LX.pct(Math.abs(f2 / f1 - 1), 0)], f2 < f1 ? ' lägre' : ' högre', ` ${F - 2}–${F} än 2017–2019, medan priserna steg `, [LX.pct(kpi.get(F - 1) / kpi.get(2018) - 1, 0)], '.'],
      LX.t('Se pengarna', 'See the money'), { tab: 'money' });
    }
    // 4: sex at VR, crude against within call
    const so = LX.rows('sex_or');
    if (so) {
      const g = (m) => so.find((r) => r.finansiar === 'VR' && r.omrade === '*' && r.metod === m);
      const c = g('crude'), w = g('within_call');
      // Areas where the within-call odds ratio is clearly below or above 1 (95 % interval not covering 1)
      const omr = so.filter((r) => r.finansiar === 'VR' && r.omrade !== '*' && r.metod === 'within_call');
      const namn = (rs) => rs.sort((a, b) => +a.or - +b.or).map((r) => LX.name('omrade', String(r.omrade)).toLowerCase());
      const lista = (xs) => xs.length < 2 ? xs.join('') : xs.slice(0, -1).join(', ') + LX.t(' samt ', ' as well as ') + xs[xs.length - 1];  // area names contain 'och'/'and'
      const lag = namn(omr.filter((r) => +r.hog < 1)), hog = namn(omr.filter((r) => +r.lag > 1));
      const riktning = lag.length && hog.length
        ? LX.t(`, men det döljer skillnader åt olika håll: kvinnor beviljas mer sällan inom ${lista(lag)} och oftare inom ${lista(hog)}.`,
          `, but this hides differences in both directions: women are granted less often in ${lista(lag)} and more often in ${lista(hog)}.`)
        : '.';
      if (c && w) add(LX.lang() === 'en'
        ? ['At VR women are granted less often overall (odds ratio ', [LX.dec(+c.or, 2)], '). Within the same call the difference disappears on average (', [LX.dec(+w.or, 2)], ')' + riktning]
        : ['Hos VR beviljas kvinnor mer sällan totalt (oddskvot ', [LX.dec(+c.or, 2)], '). Inom samma utlysning är skillnaden i genomsnitt borta (', [LX.dec(+w.or, 2)], ')' + riktning],
      LX.t('Se kön', 'See sex'), { tab: 'rate', dim: 'kon', view: 'rank' });
    }
    // 5: universities against expected
    const ue = LX.rows('university_expected');
    if (ue) {
      const u = ue.filter((r) => r.finansiar === '*' && String(r.ar) === '*' && +r.n >= 300 && !LX.isInst(r.larosate));
      const over = u.filter((r) => +r.kvot_lag > 1).length, under = u.filter((r) => +r.kvot_hog < 1).length;
      add(LX.lang() === 'en'
        ? ['Of ', [String(u.length)], ' universities with at least 300 applications, ', [String(over)], ' are granted clearly more often than expected from the calls they apply to, and ', [String(under)], ' clearly less often.']
        : ['Av ', [String(u.length)], ' lärosäten med minst 300 ansökningar beviljas ', [String(over)], ' tydligt oftare än väntat utifrån de utlysningar de söker i, och ', [String(under)], ' tydligt mer sällan.'],
      LX.t('Se lärosätena', 'See universities'), { tab: 'university', uni: '*' });
    }
    ul.replaceChildren(...items.map((it) => {
      const li = document.createElement('li');
      li.className = 'lx-hl';
      const p = document.createElement('p');
      LX.sentence(p, it.parts);
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'lx-go';
      b.textContent = it.label + ' →';
      b.onclick = LX.go(it.params);
      li.append(p, b);
      return li;
    }));
  });

  dash.draw('sparks', (el) => {
    if (!LX.index()) { el.replaceChildren(); return; }
    el.replaceChildren(...LX.FIN.map((f) => {
      const box = document.createElement('div');
      box.className = 'lx-spark';
      const pts = d3.range(LX.Y0, LX.Y1() + 1).map((y) => {
        const r = LX.mFirst(LX.get(LX.whereOnly({ finansiar: f, ar: String(y) })));
        return r ? { x: y, y: r.rate } : null;
      }).filter(Boolean);
      const W = 220, H = 96;
      const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
      const x = d3.scaleLinear([LX.Y0, LX.Y1()], [6, W - 44]);
      const y = d3.scaleLinear([0, Math.max(0.5, d3.max(pts, (p) => p.y) * 1.1)], [H - 18, 20]);
      svg.append('text').attr('class', 'strong').attr('x', 0).attr('y', 12).text(LX.FIN_NAME[f]);
      svg.append('line').attr('x1', 6).attr('x2', W - 44).attr('y1', H - 18).attr('y2', H - 18).attr('stroke', 'var(--cds-chart-axis)');
      svg.append('path').datum(pts).attr('d', d3.line().x((p) => x(p.x)).y((p) => y(p.y))).attr('fill', 'none')
        .attr('stroke', LX.finColor(f)).attr('stroke-width', 2).attr('stroke-linejoin', 'round').attr('stroke-linecap', 'round');
      const last = pts.at(-1), first = pts.find((p) => p.x === 2017) || pts[0];
      for (const p of [first, last]) svg.append('circle').attr('cx', x(p.x)).attr('cy', y(p.y)).attr('r', 3).attr('fill', LX.finColor(f));
      svg.append('text').attr('class', 'strong').attr('x', x(last.x) + 6).attr('y', y(last.y) + 4).text(LX.pct(last.y, 0));
      svg.append('text').attr('x', x(first.x)).attr('y', y(first.y) - 7).attr('text-anchor', 'middle').text(LX.pct(first.y, 0));
      svg.append('text').attr('x', 6).attr('y', H - 4).text(String(LX.Y0));
      svg.append('text').attr('x', W - 44).attr('y', H - 4).attr('text-anchor', 'end').text(String(LX.Y1()));
      return box;
    }));
  });

  dash.draw('ov_volume', (el) => {
    if (!LX.index()) { el.replaceChildren(); return; }
    const data = LX.values('ar').map((y) => ({ y, r: LX.m(LX.get(LX.where({ ar: y }))) })).filter((d) => d.r);
    el.replaceChildren();
    if (!data.length) return LX.empty(el, 'Inga data för det här urvalet.', 'No data for this selection.');
    const W = Math.max(280, el.clientWidth), H = 300;
    const svg = d3.select(el).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`);
    const y = d3.scaleLinear([0, d3.max(data, (d) => d.r.n)], [H - 24, 8]).nice();
    const left = Math.max(...y.ticks(5).map((v) => LX.textWidth(svg, LX.int(v)))) + 10;
    const x = d3.scaleBand(LX.values('ar'), [left, W - 4]).padding(0.25);
    svg.append('g').selectAll('line').data(y.ticks(5)).join('line').attr('x1', left).attr('x2', W - 4).attr('y1', y).attr('y2', y).attr('stroke', 'var(--cds-chart-grid)');
    LX.clean(svg.append('g').attr('transform', `translate(${left},0)`).call(d3.axisLeft(y).ticks(5).tickFormat(LX.int).tickSize(0))).call((g) => g.select('.domain').remove());
    LX.clean(svg.append('g').attr('transform', `translate(0,${H - 24})`).call(d3.axisBottom(x).tickValues(LX.values('ar').filter((v, i) => W >= 480 || i % 2 === 0)).tickSize(0).tickPadding(8)))
      .call((g) => g.select('.domain').attr('stroke', 'var(--cds-chart-axis)'));
    const color = LX.p().fin === '*' ? dash.colors[0] : LX.finColor(LX.p().fin);
    const tip = LX.tip(el);
    const g = svg.append('g').selectAll('g').data(data).join('g');
    g.append('rect').attr('x', (d) => x(d.y)).attr('width', x.bandwidth()).attr('y', (d) => y(d.r.n)).attr('height', (d) => y(0) - y(d.r.n))
      .attr('fill', color).attr('opacity', 0.3).attr('rx', 2);
    g.append('rect').attr('x', (d) => x(d.y)).attr('width', x.bandwidth()).attr('y', (d) => y(d.r.bev)).attr('height', (d) => y(0) - y(d.r.bev))
      .attr('fill', color).attr('rx', 2);
    g.on('pointermove', (event, d) => tip.show(event, [d.y, `${LX.t('Beslutade', 'Decided')}: ${LX.int(d.r.n)}`, `${LX.t('Beviljade', 'Granted')}: ${LX.int(d.r.bev)}`, `${LX.t('Beviljandegrad', 'Grant rate')}: ${LX.pct(d.r.rate)}`]))
      .on('pointerleave', () => tip.hide());
  });
