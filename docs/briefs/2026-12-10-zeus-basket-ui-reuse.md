# Brief from Zeus: what to reuse from the old basket UI

Date: 2026-12-10. From: Zeus (zeus-0812), on the owner's request. This brief is a relay, not an approval.

## Owner's decision and request

- Keep the old basket UI ("Monitorul Prețurilor", planned address `monitorulpreturilor.gov2.ro`). Do not delete it.
- Explore what the current dashboard (`analytics/site/`, alimente.gov2.ro) can use from it.
- Models: the Fable session oversees and designs only. Opus and Sonnet agents do the implementation.

## Facts (Zeus, read on 2026-12-10)

- The built site is on the branch `origin/gh-pages` (`bb86dfd`, 2026-09-04; its last edition is 3 September 2026). The generators are in `main`: `generate_site.py` and the `build_*.py` files in the root.
- `site/` on the Mac is ignored by git and older (June). Use the branch.
- The site is not online. The host name does not resolve, and GitHub Pages serves `main:/docs`, so it answers 404. The owner did not ask to put it back online.
- To see it, in a temporary folder outside the repository:
  `git archive origin/gh-pages | tar -x -C <dir>`, then `python3 -m http.server 8843 --bind 127.0.0.1 -d <dir>`.

Old pages that have no page of the same name in the dashboard (from the titles only; Zeus did not compare the content):

| Page | Title |
|---|---|
| `cos.html` | Coșul de Cămară (the basket) |
| `aproape.html`, `stores_map.html`, `harta.html` | Aproape de tine, Hartă Magazine, Harta Costurilor |
| `compare.html`, `anomalii.html` | Comparare, Anomalii de preț |
| `inflatie.html`, `price-index.html`, `trends.html` | Indice Inflație Civică, Index Prețuri, Tendințe |
| `fuel.html`, `gas_map.html` | Carburanți, Hartă Stații Carburanți |
| `povesti.html`, `date-deschise.html`, `categorii.html` | Povești cu Date, Date Deschise, Explorator Categorii |

## Check before you reuse a number

The old generators have their own calculations. Your files report problems with some of them: the price index with no date filter (activity log), the CPI basket coverage before 2026-09-28 and the upstream outage since 2026-11-06 (backlog). Reuse an idea or a view first; take the figures from the dashboard's methods (`docs/analytics-methods.md`).

## Done when

1. A short proposal in `docs/` compares the old pages with the dashboard: for each idea, reuse, rework or leave, with the reason, the data that it needs and the size of the work.
2. The backlog has an item for each idea that you propose.
3. The owner sees the proposal before the build starts.

Push, deploy and any change to GitHub Pages or DNS need the owner's yes in your session. Commit this brief with the work.

## Report to Zeus (zeus-0812)

The proposal's path, the ideas that you recommend (at most 5 lines), and what waits for the owner.
