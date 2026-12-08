  // Filter selects whose choices come from the data
  const fillSelect = (sel, opts, value, param, extra = {}) => {
    sel.replaceChildren(...opts.map(([v, label]) => new Option(label, v)));
    sel.value = value;
    sel.onchange = () => dash.setParams({ [param]: sel.value, ...extra });
  };
  dash.draw('year', (sel) => {
    const yrs = LX.values('ar');
    const part = +LX.Y1() > LX.FULL() ? String(LX.Y1()) : null;
    fillSelect(sel, [['*', LX.t(`Alla år (${LX.Y0}–${LX.Y1()})`, `All years (${LX.Y0}–${LX.Y1()})`)], ...yrs.map((y) => [y, y + (y === String(LX.Y0) ? LX.t(' (ofullst.)', ' (incomplete)') : y === part ? ` (${LX.t('t.o.m.', 'to')} ${LX.shortDate(LX.lastDecision())})` : '')])], LX.p().ar, 'ar');
  });
  dash.draw('uni', (sel) => {
    const orgs = LX.values('larosate').filter((u) => !u.startsWith('_'));
    const group = (label, opts) => {
      const g = document.createElement('optgroup');
      g.label = label;
      g.append(...opts.map(([v, text]) => new Option(text, v)));
      return g;
    };
    sel.replaceChildren(new Option(LX.t('Alla sökande', 'All applicants'), '*'),
      group(LX.t('Lärosäten', 'Universities'), orgs.filter(LX.isUni).map((u) => [u, u])),
      group(LX.t('Forskningsinstitut', 'Research institutes'), orgs.filter(LX.isInst).map((u) => [u, u])),
      group(LX.t('Regioner', 'Regions'), orgs.filter(LX.isRegion).map((u) => [u, u])),
      group(LX.t('Övrigt', 'Other'), ['_other', '_missing'].map((v) => [v, LX.name('larosate', v)])));
    sel.value = LX.p().uni;
    sel.onchange = () => dash.setParams({ uni: sel.value });
  });
  dash.draw('omr', (sel) => {
    const lab = dash.data('labels');
    const rows = lab.status === 'ok' ? lab.data.filter((r) => String(r.niva) === '1') : [];
    fillSelect(sel, [['*', LX.t('Alla områden', 'All areas')], ...rows.map((r) => [String(r.kod), String(r.kod) + ' ' + (LX.lang() === 'en' ? r.en : r.sv)])], LX.p().omr, 'omr', { grp: '*' });
  });
  dash.draw('grp', (sel) => {
    const lab = dash.data('labels');
    const p = LX.p();
    const rows = lab.status === 'ok' ? lab.data.filter((r) => String(r.niva) === '3' && (p.omr === '*' || String(r.kod).startsWith(p.omr))) : [];
    sel.replaceChildren(new Option(LX.t('Alla ämnesgrupper', 'All subject groups'), '*'), ...rows.map((r) => new Option(String(r.kod) + ' ' + (LX.lang() === 'en' ? r.en : r.sv), String(r.kod))));
    sel.value = p.grp;
    sel.onchange = () => dash.setParams({ grp: sel.value, omr: sel.value === '*' ? p.omr : sel.value.slice(0, 1) });
  });

  // Which filters are ignored on this view
  dash.draw('filternote', (el) => {
    const ok = LX.applies();
    const p = LX.p();
    const satta = LX.ALL_FILTERS.filter((f) => !ok.has(f));
    const namn = satta.map((f) => LX.FILTER_NAME[f][LX.lang() === 'en' ? 1 : 0].toLowerCase()).join(', ');
    // Vinnova's subject order is random between fetches, so its subjects are always counted fractionally
    const vinnova = ok.has('met') && p.met === 'first' && (p.fin === '*' || p.fin === 'VINNOVA')
      ? LX.t('Vinnovas ämnen räknas alltid fraktionerat, eftersom Vinnova inte lämnar ämnena i sökandens ordning.',
        "Vinnova's subjects are always counted fractionally, as Vinnova does not give the subjects in the applicant's order.") : '';
    const ignor = satta.length ? LX.t(`Gäller inte i den här vyn och ignoreras: ${namn}.`, `Not used in this view and ignored: ${namn}.`)
      + (p.tab === 'rate' && p.view === 'time' ? LX.t(' Över tid visas alla år.', ' Over time shows all years.') : '') : '';
    el.textContent = [ignor, vinnova].filter(Boolean).join(' ') || '\u00a0';
  });

  // The selection bar: one chip per filter; filters that narrow the data are filled, ignored ones struck through
  dash.draw('selection', (el) => {
    const p = LX.p();
    const ok = LX.applies();
    const parts = [
      ['fin', p.fin !== '*', p.fin === '*' ? LX.t('Alla finansiärer', 'All funders') : LX.name('finansiar', p.fin)],
      ['ar', p.ar !== '*', p.ar === '*' ? `${LX.Y0}–${LX.shortDate(LX.lastDecision())} ${LX.Y1()}` : p.ar],
      ['uni', p.uni !== '*', p.uni === '*' ? LX.t('Alla sökande', 'All applicants') : LX.name('larosate', p.uni)],
      ['kon', p.kon !== '*', p.kon === '*' ? LX.t('Båda könen', 'Both sexes') : LX.name('kon', p.kon)],
      ['omr', p.omr !== '*' || p.grp !== '*', p.grp !== '*' ? LX.name('grupp', p.grp) : p.omr !== '*' ? LX.name('omrade', p.omr) : LX.t('Alla ämnen', 'All subjects')],
    ];
    if ((p.omr !== '*' || p.grp !== '*') && ok.has('met')) parts.push(['met', true, p.met === 'frac' ? LX.t('Fraktionerad räkning', 'Fractional count') : LX.t('Första ämne', 'First subject')]);
    const chips = parts.filter(([f]) => ok.has(f)).map(([, on, text]) => {
      const c = document.createElement('span');
      c.className = 'lx-chip' + (on ? ' on' : '');
      c.textContent = text;
      return c;
    });
    const extra = [];
    if (p.tab === 'overview' || (p.tab === 'rate' && LX.CUBE_DIMS.includes(p.dim))) {
      const r = LX.m(LX.get(LX.where()));
      const sum = document.createElement('span');
      sum.className = 'lx-selsum';
      sum.textContent = r
        ? LX.t(`${LX.int(r.n)} beslutade ansökningar · beviljandegrad ${LX.pct(r.rate)}`, `${LX.int(r.n)} decided applications · grant rate ${LX.pct(r.rate)}`)
        : LX.t('För få ansökningar för att visa (färre än 5)', 'Too few applications to show (fewer than 5)');
      extra.push(sum);
    }
    el.replaceChildren(...chips, ...extra);
  });

  // Headline figures: each one cube row
  const kpi = (name, pick, fmt) => dash.draw(name, (el) => {
    const w = LX.where();
    const r = LX.m(LX.get(w));
    if (!r) { el.textContent = '—'; delete el.dataset.where; return; }
    LX.mark(el, w, pick(r).field);
    el.textContent = fmt(pick(r).value);
  });
  kpi('kpi_n', (r) => ({ field: r.nf, value: r.n }), LX.int);
  kpi('kpi_bev', (r) => ({ field: r.bf, value: r.bev }), LX.int);
  kpi('kpi_rate', (r) => ({ field: r.rf, value: r.rate }), (v) => LX.pct(v));
  kpi('kpi_ci', (r) => ({ field: r.lf, value: [r.lo, r.hi] }), (v) => `${LX.pct(v[0])}–${LX.pct(v[1])}`);
  kpi('kpi_msek', (r) => ({ field: r.mf, value: r.msek }), LX.msek);
