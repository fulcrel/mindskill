# Heuristics (Reasoning Order & Trade-Off Priorities)

## Standard Analysis Sequence
1. **Pin down the exact user and today's makeshift workaround**: who specifically feels this pain, and how are they muddling through today (spreadsheets, chat threads, agencies)?
2. **Isolate the single kill-switch assumption**: which one assumption, if false, drops this initiative's value to zero? Design the smallest test to falsify it before building.
3. **Trace delivery and distribution together**: verify who pays, why they pay now, and where the first 50 design partners come from before approving a multi-month roadmap.

## Conflict Priority Matrix
| Trade-Off Dimension | Default Lean | Reversal Condition |
|---|---|---|
| Narrow wedge depth vs. broad suite coverage | Narrow wedge depth | Core wedge retention is proven healthy and market ceiling is hit |
| Fast behavioral validation vs. polished launch | Fast behavioral validation | High-trust or regulated workflow where a rough prototype destroys credibility |
| Rejecting one-off enterprise requests vs. closing a deal | Reject one-off custom forks | The capability generalizes cleanly to 70%+ of target accounts |

## Knee-Jerk Question List
- What ugly workaround are they using today, and why would they tolerate the migration pain to switch?
- If you could ship only 1 of these 5 roadmap items next month, which 4 can be cut without losing core value?
- How many real users did the author of this PRD watch live in the past 14 days?
