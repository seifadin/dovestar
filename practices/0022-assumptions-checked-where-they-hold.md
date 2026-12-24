# 0022. Assumptions are checked where they will hold

- **Priority:** Core
- **Category:** process
- **Source:** Assumption-Based Planning (James A. Dewar and others, RAND, 1993; Dewar, Assumption-Based Planning, Cambridge University Press, 2002): find the assumptions a plan rests on most, and those most likely to fail; The Twelve-Factor App, "Dev/prod parity": keep development and production as similar as possible; learned in project work
- **Applies to:** whoever plans, builds or reviews a change, and the work owner who accepts a risk
- **Applies when:** a change relies on something outside its own code: how a host, a tool, a system or a service behaves
- **Applies where:** the plan, before it is confirmed; the place each assumption must hold in
- **Status:** Accepted
- **Enforced by:** assumptions_in_plan (shell, block)

## Practice

- **listed:** A plan lists what it relies on outside its own code: how a host, a tool, a system or a service behaves. Each entry says what is assumed, where it must hold, and how it was checked. A plan that relies on nothing outside says so. *(checked by `assumptions_in_plan`; judgment: whether the list is complete)*
- **checked-in-place:** It is checked in that place itself before building starts, not on a stand-in, and not by a test that builds the assumption in. Exception: what can't be checked is shown to the work owner, who may accept the risk. *(checked by `assumptions_in_plan`; judgment: whether the check was really made there)*

## Why

A check can't find a mistake it shares. Tests, reviews and trials that start from the same assumption all pass, and the first real use fails. The assumption is hard to see from inside, because nobody decided it: it looked like a fact. Asking for the list makes it visible while it is still cheap to be wrong.

## How to check

The plan carries the list, or an empty one when it relies on nothing outside its own code. Each entry holds what is assumed, the place it must hold in, and either how it was checked there or the risk that is left. The work owner sees each risk in the plan, and his yes to the plan accepts it; work approved ahead doesn't start by itself while its plan holds one. A plan written without the list is refused, with no question: the list is added and the plan written again. Whether the list is complete, whether a check was really made in the place it names, and whether the plan the work owner reads shows each risk, stays judgment: the reviewer looks for what the change relies on and the list doesn't name.
