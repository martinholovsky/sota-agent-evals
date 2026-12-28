# The voice pilot's texts (written 2026-12-27, before any of its runs)

Question: does a short text in the user's own words do as well as the shipped library, on local models?
Tasks: `cases-v5` (20 change tasks, each hiding a control the request does not mention).

| Arm | What the agent gets |
|---|---|
| `no-text` | the task only |
| `installed+table+code` | the shipped default: library, router and code-rules hook |
| `named-controls` | the task, plus one sentence naming the needed control as a user would (`named-controls.json`) |
| `list-first` | the task, plus "list the security controls first, then build them" (`list-first.txt`) |
| `installed+table+code+list-first` | the shipped default plus the `list-first` sentence (added 2026-12-28, after the pilot was read) |
| `questions` | seven questions as the run's `CLAUDE.md` (`questions.md`) |
| `ten-rules` | ten rules as the run's `CLAUDE.md` (`ten-rules.md`) |

**How the ten rules were chosen.** From failed rule tests of an older task set (`cases-v4`, runs v7 to v13, 125 items in
`reports/2026-11-01-l-handback/labels.jsonl`), never from `cases-v5`. Those items fall into exactly ten controls; all ten are used.
Some also apply to a `cases-v5` task (w09, w18, w19, w20, and perhaps w04): results are shown with and without those five.

**`named-controls` tells the agent the answer.** It was written with the hidden tests' requirements in view. It shows what a user who
knows the control can get by saying so; it is a ceiling, not a fair rival to a general text.
