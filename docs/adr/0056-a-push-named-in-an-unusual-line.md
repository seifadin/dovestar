# 0056. A push named in an unusual line is stopped

- **Date:** 2026-12-26
- **Status:** Accepted
- **Topic:** plugin

## Context

The release guard reads a command line as bash would. Bash allows more forms than the reader knows (`cat <<E"OF"`, `[[ -v 'a[$(…)]' ]]`, `${x:- #}`), and where the two disagree a push can pass as harmless text. Of 1,929 collected lines, run in real bash with a harmless marker in place of git, 224 got a push past the guard of 0.10.2. Teaching the reader each form was tried in six rounds; each round found new ones, and some lines the old reader stopped passed the new one.

## Decision

- **The reader stays as it is, and a second barrier comes after it.** It can only stop more, never less.
- **It stops a line that isn't written plainly when its text gives git a push.** Plainly is the rule of [0053](0053-reading-starts-no-guards.md), with output to a file written out allowed; `[[`, a word's subscript and a git option that names a program (`--upload-pack=`) count as not plain.
- **Gives git a push:** `push` (or `send-pack`, `http-push`, and the like) stands as git's own command, quotes left out: between them only options, their values, redirections, brackets and variables. The word push elsewhere, as in a file's name, stops nothing; after a value given to `-C` or `-c` in such a line, every later word is looked at.
- **What bash can read in one way alone goes on:** a comment with only plain words before it; a here-document after plain commands, for `cat`, `tee`, `git`, `gh`, `python` or `node`, its marker one word, and nothing in it that the shell would work out unless the marker is quoted; and quoted words where everything before them is plain, for programs that run nothing they are given (`git`, `gh`, `grep`, `echo` and a few more), a message as `"$(cat <<'EOF' … EOF)"` included. Code for `python` or `node` counts only when nothing in it can start a program.
- The user is asked nothing: Claude is told to write the line plainly.

The owner chose this over the reader's rework (12-26).

## Where

`plugin/scripts/push_barrier.py`, `plugin/scripts/release_guard.py`, `plugin/scripts/shell_commands.py` (`written_plainly`), `tests/release-guard.test.js`.

## Alternatives

- Teach the reader every form of bash: tried, see above.
- Stop every unusual line that has the words git and push anywhere: it stopped everyday lines, such as a commit whose message has the word push.
- Ask the user: a question he can't judge better than the guard, at a line Claude can simply write again.

## Consequences

- **What it is for: honest mistakes, not disguise** (the owner, 12-26, after the second round of independent checks). It holds a push written out in the line in the ways Claude normally writes one, and the 1,929 collected lines. Bash has no end of ways to disguise a word, so no reading of a text can promise them all; each round of checks found new ones, and looking for more was stopped on purpose. Against a push that is hidden on purpose stand git's own setting ("pushes are off" in a chat's shell commands) and an access token that only reads code.
- **Known to pass,** as in 0.10.2: a push in a script file that an unusual line runs, in a file the line itself writes first, in a variable, or in a command that a line puts together (`printf '%s ' git push | sh`); a program the reader doesn't know that starts another, here or on another computer (`ssh me@host 'git push'`, `unshare`, `docker run`, `fish -c`, `make --eval`); and nested or escaped values in a line that is odd already (`git --git-dir="a'b c" push`, `git $( (true) ) push`).
- A harmless line that spells out a push in an unusual form is stopped (`echo "Next: git push -u origin $(git branch --show-current)"`, `npx jest -t 'blocks git push (agents)'`, `awk '/git push/' notes.md`, `find … -exec grep 'git push' {} +`), and so is `git -C "$(…)" stash push`; Claude writes it another way.
