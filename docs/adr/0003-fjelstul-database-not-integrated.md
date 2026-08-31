# ADR-0003: Fjelstul English Football Database not integrated (for now)

## Status

Accepted

## Context

The Fjelstul English Football Database extends English league coverage
back to 1888 and was flagged in the roadmap (P1-05) as a possible source
of longer-run team-strength priors than football-data.co.uk alone
provides.

The archive already built in P1-01/P1-02 covers:
- Premier League (E0): 33 seasons, 1993-94 onward
- Championship/League One/League Two (E1-E3): 26 seasons each, 2000-01 onward
- National League (EC): 21 seasons, 2005-06 onward

That's 66,860 matches already loaded — enough for stable empirical-Bayes
shrinkage priors (the roadmap's target sample size is 300-600 possessions
per team, and a single top-flight season alone gives ~38 matches per
team with far more than that in aggregated shots/events).

## Decision

Do not integrate the Fjelstul database at this stage.

Reasons:
1. **Diminishing returns.** The existing archive is already deep enough
   for the Phase 1/2 modelling this project needs right now; extending
   priors back to 1888 mostly adds data from an era with a completely
   different game (different tactics, offside rules, ball, pitch
   conditions) that a shrinkage prior would arguably want to *down*-weight
   anyway.
2. **Licensing.** Fjelstul is CC BY-SA 4.0 — share-alike. If this
   project's outputs are ever shared with friends (per the Module 6
   plan) or the repo itself is shared, anything built on share-alike data
   carries an obligation to license derived work the same way. That's a
   real constraint worth avoiding until there's a concrete reason to
   accept it.
3. **Integration cost.** Fjelstul uses its own schema and its own team
   identifiers, which would need a second canonicalisation pass on top
   of the one already built for football-data.co.uk (`club_alias`,
   P1-04) — non-trivial effort for data that mostly predates any
   betting market this project could ever compare against anyway
   (bookmaker closing odds, the actual benchmark, don't exist for 1920s
   fixtures).

## Consequences

- Phase 1/2 priors are built from football-data.co.uk alone. If a
  team-strength prior turns out to be poorly estimated for a club with a
  short top-flight history, that's a real limitation to note in the
  Phase 1/2 gate reports, not a silently accepted gap.
- This decision can be revisited if a concrete need for longer-run
  history emerges (e.g. a specific club's short recent sample is
  demonstrably hurting calibration) — at that point, re-evaluate the
  licensing trade-off against whatever the project's sharing plans look
  like then.
