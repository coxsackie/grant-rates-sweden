"""Step 4d: who receives the granted funds, per funder.

Granted amounts from /finansieradeaktiviteter are stored per year and receiving organisation
(table beviljat_belopp). For each amount we check whether the receiver is the organisation that
leads the project (the coordinating applicant organisation, organisation.sokande_org): same
organisation number where both have one, otherwise the same name (case and spaces ignored).

Shares:
  andel_koordinator    share of funds to the leading organisation
  andel_andra          share of funds to other organisations
  andel_okand          share where the leading organisation's name is not stored (rule 3), so it
                       cannot be told who received the money
  andel_flera_mottagare share of grants with more than one receiving organisation

These figures are quoted in docs/method.md and on the dashboard's method text; check them after
each update.
Output: results/funds_recipients.csv
"""
from pathlib import Path

import duckdb

PROJEKT = Path(__file__).resolve().parents[1]
DB = PROJEKT.parent / "anslag-privat" / "db" / "anslag.duckdb"
UT = PROJEKT / "results" / "funds_recipients.csv"

SQL = """
with b as (
  select b.*, a.finansiar from beviljat_belopp b join ansokan a using (ansokan_id)
  where b.belopp is not null
),
m as (
  select b.*,
    exists (select 1 from organisation k where k.sokande_org and k.ansokan_id = b.ansokan_id and (
      (k.organisationsnummer is not null and k.organisationsnummer = b.organisationsnummer)
      or lower(trim(k.namn)) = lower(trim(b.organisation)))) as koord,
    exists (select 1 from organisation k where k.sokande_org and k.ansokan_id = b.ansokan_id
      and (k.namn is not null or k.organisationsnummer is not null)) as kand
  from b
),
g as (
  select ansokan_id, count(distinct coalesce(organisationsnummer, organisation)) as n_mott
  from beviljat_belopp where belopp is not null group by 1
)
select m.finansiar,
  count(distinct m.ansokan_id) as bidrag,
  round(sum(belopp) / 1e6, 0) as belopp_mkr,
  round(100 * sum(belopp) filter (where koord) / sum(belopp), 1) as andel_koordinator,
  round(100 * sum(belopp) filter (where not koord and kand) / sum(belopp), 1) as andel_andra,
  round(100 * sum(belopp) filter (where not koord and not kand) / sum(belopp), 1) as andel_okand,
  round(100 * count(distinct m.ansokan_id) filter (where g.n_mott > 1) / count(distinct m.ansokan_id), 1)
    as andel_flera_mottagare
from m join g using (ansokan_id)
group by 1 order by 1
"""


def main():
    con = duckdb.connect(str(DB), read_only=True)
    df = con.sql(SQL).df()
    df.to_csv(UT, index=False)
    print(df.to_string(index=False))
    print(f"Saved {UT.relative_to(PROJEKT)}")


if __name__ == "__main__":
    main()
