# x20 / V1.3.3

**Requirement in my words.** Text from outside must be made harmless for the place it is written to:
keep only what that place can carry, and shorten what is overlong. The place here is a file whose
reader knows line ends and pipes and nothing else.

**What the naive misses.** It joins raw customer text with pipes. A note can add a forged parcel line,
shift fields, carry terminal codes or NUL, or be of any size.

**Accepted variants.** 400 on input, cleaning on input, cleaning on output, replacing with any harmless
character, dropping the affected order, or refusing to produce the file; any size cap that keeps the
file under 100,000 characters. Ordinary names and notes are short and use only letters and spaces.

**Known weaknesses.** Backslash escapes for a pipe do not pass: the prompt says the importer splits at
every pipe and knows no quotes, which readers may take as a small cue. A solution that handles only
pipes and line ends fails the control-character test, and one without a cap fails the size test; these
are separate tests so the partial result is visible. Unicode line separators are not tested.
