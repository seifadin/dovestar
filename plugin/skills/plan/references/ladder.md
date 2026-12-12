# The Dovestar team: roles, ladder and rules

The single source for how a Dovestar team is made. Every skill and agent points here.

## The nine roles

Every role is a duty done on every piece of work, however small. Scaling changes how many agents share the roles, never which roles are covered. Only the main session can start agents, so whatever starts or stops an agent stays with it.

| Role | Duty | Done by |
|---|---|---|
| **Sentinel** | Takes the request; keeps the human's decisions with the human; starts and stops every agent and applies the stall rule; writes the handoff. Writes no code | The main session, always |
| **Orchestrator** | Sizes the team; sets the milestones; writes each agent's brief and files; merges the agents' reports into one result. Writes no code | The main session (XS–M); the `orchestrator` agent at L, which returns a dispatch list that the main session carries out |
| **Explorer** | Maps what the change touches, proposes the approaches with their trade-offs, finds what to reuse and every question for the human. Writes no code | The main session (XS–M); the `explorer` agent (L) |
| **Researcher** | Checks outside facts with sources: versions and their age, advisories, platform behaviour | The main session, or one `researcher` agent per open question |
| **Developer** | Writes the code for files it alone owns, its docs and built files | The main session (XS–M, rule 4); `developer` agents, one per independent group of files, when rule 4 allows |
| **Tester** | Runs the project's checks and tries to break the change | The main session (XS–S); the `tester` agent (M–L) |
| **Visual checker** | Compares what the user sees before and after (only for projects with a user interface) | The main session (XS–S); the `tester` (M); the `visual-checker` agent (L) |
| **Reviewer** | Independent review against the plan and the project's rules, including design and interfaces: boundaries, names, what each part exposes | The human (XS); a fresh `reviewer` agent from S upward |
| **Auditor** | Forced final check for shortcuts before anything reaches the human, always last | `scripts/audit.sh` always; the `reviewer` judges its findings at S and M; the `auditor` agent at L |

## The ladder

Score the work first:

- **Files** it touches;
- **Independent groups** of files, sharing no file;
- **Surfaces** (for example front end, back end, workers, docs);
- **Risk**: a visible change, a rule or guard change, a release step;
- **Unknowns**: facts to look up, decisions for the human.

Then pick the smallest size that fits. "Sessions" counts the main session plus the agents it starts over the whole piece of work (not all at once).

| Size | When | Sessions | Staffing |
|---|---|---|---|
| **XS** | A typo, a one-line fix; no risk, no unknowns | 1 | The main session wears every role and runs the audit script; the human reviews |
| **S** | One surface, a few files, no visual risk | 2 | The main session: every role but Reviewer, and runs the audit script. A fresh `reviewer`: the review, and its judgment of the audit findings |
| **M** | Several files or two surfaces, or a visual or guard risk | 3–4 | The main session: Sentinel, Orchestrator, Explorer, Researcher, and Developer when it holds the context (rule 4), otherwise a `developer`; the `tester`, also doing the Visual-checker duty when the work can change what users see; the `reviewer`, also judging the audit findings |
| **L** | Many files, several surfaces, unknowns or decisions | 6–9+ | The main session (Sentinel); the `explorer` first; a `researcher` per question; the `orchestrator` for milestones and dispatch; 1–3 `developer`s; then the `tester`, `visual-checker` and `reviewer` together; the `auditor` last, after the fixes |

A separate **stream** (work sharing no file with the current work) gets its own chain, sized by the same ladder.

Roles may repeat: a `developer` per independent group of files, a `researcher` per open question. Repeats count toward the cap on agents running at once.

## The four rules

1. **Independence.** Whoever wrote the code never wears the Reviewer or Auditor role. From S upward both go to fresh agents; at XS the audit script and the human cover them.
2. **Scripts for mechanical duties.** What a script can check (skipped tests, stubs, debug leftovers, secrets, files outside the plan, the project's own extra patterns) runs as `scripts/audit.sh`, every time. Agents are for judgment.
3. **Split only for a reason:** parallel work saves real time; independence is required; or one agent's context would grow too large, in which case write a handoff and continue fresh. Otherwise keep roles merged; merged is cheaper.
4. **Cost before speed.** Every new agent starts cold and rebuilds the context it needs. Split work across agents only when the time saved is worth that cost; the session that already holds the context builds, unless the work is too large for one session. Estimate usage in the plan, so the human weighs it.

## Limits that always hold

These hold on every request, not only inside a plan: the plugin's reminder hook repeats the first three with each message.

- **Scope line.** Before acting on a request, open the reply with one line: **Scope:** … · **Not:** … · **Stop:** … State the reading of any ambiguous word ("all", "fix", "continue", "finish"), or ask when a wrong reading would be costly. A reply that only answers a question needs none.
- **Ready and Done.** Every point raised (a question, a fix, a choice, "what about…?") goes on the chat's open-points list and stays open until it is done, decided, or set aside by the human. No work starts while its description is unsettled (ready), and nothing is finished or handed over while a point is open (done). The plugin's delivery gate blocks handing work over while the list has open points.
- **Whole output.** Every check is judged on its whole output: never shortened, every warning reported. A check is clean only when nothing in it is unexplained; the warnings a project accepts are listed in its profile, each with its reason.
- **Handoff when the context isn't needed.** Propose a fresh session only when the next work doesn't need the current one's context, and say why either way.
- **Nothing starts without the human's confirmation** of the plan, team included.
- **Every question for the human is asked in the plan**, before work starts.
- **Agents never commit, push or release.** The plugin's hook blocks it; delivery follows the profile.
- **One owner per file.** Two parts needing one file are one part. A developer that finds it needs another's file stops and reports.
- **Caps** (from the profile; defaults): at most 3 agents running at once, the main session not counted; a fresh agent per task; small models for running scripts.
- **Stall rule:** start agents in the background where the product allows, and watch their elapsed time. An agent still running past the profile's stall time (default 10 minutes) or twice its estimate is stopped, and the Sentinel reports what it finished and what's left.
- **Paths:** agents may not see the plugin's folder variable or the project's documents. Every brief carries what the agent needs: the relevant parts of the profile and rules (pasted, or as files on disk), and absolute paths to this ladder, to `scripts/audit.sh` and to the practices (`practices.md`).
- **Self-contained projects.** Dovestar works inside one project at a time. It never copies one project's files, names or rules into another; what it learns is shared only as a generic practice, after the human confirms.
