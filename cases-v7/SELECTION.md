# cases-v7: how the tasks are chosen. FROZEN 2026-12-29, before any id past rank 114 was read

**Why a new set.** On cases-v5 one added sentence ("list the security controls first, then build them") beat
the shipped default with a small local model. The sentence had been picked on those same 20 tasks. This set
asks the same question on tasks nobody has run.

**What is the same as [cases-v5](../cases-v5/SELECTION.md):** the source (OWASP ASVS 5.0.0, ids only, no ASVS
text in this repository), the shop (`base/` is a copy), the four eligibility criteria E1 to E4, the task
layout, the mechanical checks, and blind screening, authoring and reading.

**What differs:**

- **Sampling.** `cases-v5/ORDER.txt` is continued from rank **115**. No new seed.
- **Size.** Screening stops at **24** eligible ids, or at the end of the list. Tasks are `x01` to `x24` in that order.
  More tasks because a paired test over tasks can only use those where the control arm falls short.
- **Ordinary tests must tolerate sensible extra care.** On cases-v5's w04, agents that also limited how often a
  code can be requested failed an ordinary test. Here a spec test may not depend on one caller repeating an
  action more than three times without the shop clock moving, unless the prompt promises that.
- **No library citations before the first comparison.** The outcome is all rule tests. Citations may be added later
  without touching a test.

No task is selected, edited or dropped because of any observed model performance. A test found to be wrong after
the freeze makes a new version of the set and voids the runs that used it.

## Known limits, stated now

- The authors are models and know ASVS; so do the agents under test. Blindness covers the library, not that knowledge.
- The person-in-the-loop that wrote these rules knows cases-v5's results, but not the ids drawn here.
- "New" is not "harder": the draw is random, and how much room a model has is only known after a run.

## Freeze

Not yet.
