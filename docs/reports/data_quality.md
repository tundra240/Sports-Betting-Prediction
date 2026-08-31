# Data quality report (P1-06)

Total matches loaded: 66860

| Check | Count | Examples |
|---|---|---|
| negative_goals | 0 | - |
| result_inconsistent_with_goals | 0 | - |
| shots_on_target_exceed_shots | 16 | E0-0001-2001-04-13-Bradford-Charlton; E1-2425-2024-11-10-Burnley-Swansea; EC-1415-2015-01-24-Barnet-Southport; EC-1516-2015-08-22-Halifax-Bromley; E3-0001-2001-02-10-Kidderminster-Barnet |
| halftime_goals_exceed_fulltime | 0 | - |
| non_positive_decimal_odds | 6 | E3-1213-2013-01-12-Chesterfield-Northampton; E1-1819-2019-02-02-Brentford-Blackburn; E1-1213-2013-04-27-Blackpool-Derby; E2-1415-2015-03-28-Sheffield United-Crewe; E2-1819-2019-02-19-Portsmouth-Bristol Rvs |
| duplicate_fixtures | 0 | - |
| unexpected_match_count | 9 | E0/2627: 10 matches, 20 teams, expected 380; E1/2627: 24 matches, 24 teams, expected 552; E2/1920: 400 matches, 23 teams, expected 506; E2/2627: 24 matches, 24 teams, expected 552; E3/1920: 440 matches, 24 teams, expected 552; E3/2627: 24 matches, 24 teams, expected 552; EC/1920: 451 matches, 24 teams, expected 552; EC/2021: 477 matches, 23 teams, expected 506; EC/2627: 48 matches, 24 teams, expected 552 |
| season_boundary_errors | 0 | - |

## Notes

- **shots_on_target_exceed_shots** (16 rows): (home_shots IS NOT NULL AND home_shots_on_target IS NOT NULL AND home_shots_on_target > home_shots) OR (away_shots IS NOT NULL AND away_shots_on_target IS NOT NULL AND away_shots_on_target > away_shots)
- **non_positive_decimal_odds** (6 rows): bet365_home <= 1.0 OR bet365_draw <= 1.0 OR bet365_away <= 1.0 OR pinnacle_close_home <= 1.0 OR pinnacle_close_draw <= 1.0 OR pinnacle_close_away <= 1.0
- **unexpected_match_count** (9 rows): actual match count differs from n_teams*(n_teams-1) by more than 2 (round-robin assumption — a genuinely disrupted season, e.g. COVID-shortened, or an in-progress current season, will legitimately trip this)
