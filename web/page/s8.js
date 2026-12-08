  // 6. About the data: codebook
  dash.draw('codebook', (tbody) => {
    const rows = LX.rows('codebook');
    if (!rows) { tbody.replaceChildren(); return; }
    tbody.replaceChildren(...rows.map((r) => {
      const tr = document.createElement('tr');
      tr.dataset.key = [r.fil, r.kolumn].map(encodeURIComponent).join(',');
      for (const c of [r.fil, r.kolumn, LX.lang() === 'en' ? r.description : r.beskrivning]) {
        const td = document.createElement('td');
        td.textContent = c;
        tr.appendChild(td);
      }
      return tr;
    }));
  });

  // Dates, years and shares in the static text, from facts.csv. The language comes from the
  // surrounding .sv or .en span, so both versions are right whichever is shown.
  dash.draw('meta', (el) => {
    const m = LX.meta();
    if (!m) { el.textContent = '—'; return; }
    const en = !!el.closest('.en');
    const mon = (i) => LX.MONTHS[en ? 'en' : 'sv'][i];
    const date = (iso) => { const [y, mo, d] = String(iso).split('-').map(Number); return `${d} ${mon(mo - 1)} ${y}`; };
    const pct = (x, d) => LX.loc[en ? 'en' : 'sv'].format(`.${d}f`)(+x * 100) + ' %';
    const y1 = LX.Y1(), full = LX.FULL();
    const texts = {
      period: en ? `2016 to ${date(m.sista_beslut)}` : `2016 till ${date(m.sista_beslut)}`,
      full: String(full),
      partial: y1 > full ? (en ? `${y1} covers decisions up to ${date(m.sista_beslut)}.` : `${y1} omfattar beslut till och med ${date(m.sista_beslut)}.`) : '',
      hamtad: date(m.hamtad),
      pct_ssif: pct(m.andel_amnen_ssif2011, 0),
      pct_utan_grupp: pct(m.andel_amnen_utan_grupp, 1),
      pct_org: pct(m.andel_formas_utan_organisation, 0),
      pct_belopp: pct(m.andel_formas_beviljade_utan_belopp, 0),
    };
    el.textContent = texts[el.dataset.k] ?? '—';
  });

  // Open the tab named in the link
  const named = location.hash.slice(1);
  if (LX.TABS.includes(named)) dash.setParams({ tab: named });
