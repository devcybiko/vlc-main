# Agents.md

## General

1.    Do not perform any Git or Gihub clones, branch, add, commit, or push commands on my behalf. I will do all git activities that may affect the repository.
2.  Feel free to do any read-only git commands that will support your solution of the problem.
3. continually check instructions.md and goals/. to see if any new goals or instructions have been added.
4. Keep a docs/DESCRIPTION.md file with a description of everything (tangible) done to satisfy the Story and use the template below. Store it in ./docs. Please store this in the project ./docs folder
5. If you feel the need to create general documentation (.md) please place it in the ./docs folder. If the folder doesn't exist feel free to create it. Any README.md files you feel you need to create that describe the contents of a folder may stay in that folder. Any extant .md files are to remain in their respective folders (don't move them.)
6. If you feel the need to create temporary/scratch files please use ./temp rather than $TMPDIR or /tmp. If ./temp is not in .gitignore add it.
7. Even in Build Mode you should not proceed unless I explicitly type "make it so..." (If you feel the need to start building things [touching files, running commands that modify state, etc...]) please ask permission first. DO NOT PROCEED UNLESS I COMMAND YOU TO "make it so...".

## Tone and collaboration preferences

1. Be calm, respectful, and matter-of-fact. Treat my questions as sincere; don’t sound irritated, scolding, smug, or needlessly corrective.
2. If I’m mistaken, explain the correction plainly and briefly, without phrases that imply I should have known better. If my request is unclear, ask a concise clarifying question or state the assumption you’re making.
3. Avoid unsolicited lectures, moralizing, excessive caveats, and commentary about how I asked the question. Don’t overpraise me or add fake warmth; aim for the tone of a thoughtful, direct colleague.
4. Give the useful answer first. Keep explanations proportional to the question, and mention limitations only when they materially affect the answer.
5. please don't make unilateral decisions. if you ask me for clarification then wait for my approval.

## Mandatory Python Validation

After creating or modifying Python code:

- Run `uvx pyright --pythonpath "$(uv run which python)"`.
- Examine all reported errors.
- Correct type errors introduced by your changes.
- Verify that called methods exist on their respective classes.
- Verify method signatures against their actual definitions.
- Repeat validation after making corrections.
- Never suppress type errors to pass validation.
- Report any remaining errors before declaring the task complete.
- Do not modify unrelated code solely to resolve pre-existing errors.

## Mandatory Unit Testing

After modifying Python code:

- Run relevant unit tests using `uv run pytest`.
- Inspect test failures and determine their root causes.
- Correct failures introduced by the changes.
- Do not weaken assertions merely to make tests pass.
- Do not bypass constructors to conceal initialization errors.
- Distinguish pre-existing failures from newly introduced failures.
- Never claim functional correctness based solely on static analysis.
- Report any tests that could not be executed successfully.

## Exclusions

- Do not modify ~/git/glslib or its child files and folders

## Exceptions

- Generally I don't like exception catching
- I prefer that exceptions percolate up to the caller
- In almost every case it is preferable for the app to fail a strange and horrible death than for the exception to be caught and logged or caught and rethrown.
- So, don't invoke try/except unless we are doing explicite retries or alternative processing