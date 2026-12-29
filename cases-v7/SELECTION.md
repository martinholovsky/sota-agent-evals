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

**Tasks frozen 2026-12-29 at commit `4435fb2`**, `cases-v7/tasks` git tree `5bfeb0abfa04a8bebac41fc3fa0590121ed0ffe6`, before any agent run. 24 tasks, 48 rule tests.
Screening covered ranks 115 to 202 ([SCREENING.md](SCREENING.md)). The spec read ([SPEC-READ.md](SPEC-READ.md)) changed 16 tasks and found none unfair; one
prompt changed (x05). `build.py --verify` reports 0 of 24 tasks with problems. In the harness's Linux scoring container all 24 references pass every test and all 24
naive solutions pass the ordinary tests and fail every rule test.

Rule tests within a task are not independent observations (x12's three mostly move together), so results are averaged per task first.

## Deviations

1. **A hook named library files to three of six authors.** The authoring session's code-rules hook showed the authors of x02, x08, x14, x20 / x04, x10, x16, x22 /
   x05, x11, x17, x23 the paths of two rules files each, late in their work. They opened none, by their transcripts. cases-v5's rule was to re-author such tasks;
   here they are kept, because no rule text was shown and both setups under test carry the same library.
2. **Context every agent received.** As in cases-v5: the maintainer's agent file and the library's skill descriptions, no rule text.
3. **Three sketches were changed by their author:** x06 uses a second thread with a bounded wait instead of a re-entrant call; x12 drops the check on
   internal details in the reply; x22 tests a day archive on disk instead of a returned dict. All stay on their drawn requirement.
