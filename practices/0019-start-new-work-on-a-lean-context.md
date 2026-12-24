# 0019. Start new work on a lean context

- **Priority:** Core
- **Category:** process
- **Source:** Learned in project work
- **Applies to:** the session that plans and leads the work, and the work owner who decides
- **Applies when:** a new piece of work is about to start in a session that already holds a long conversation
- **Applies where:** the point where the new work's plan is written
- **Status:** Accepted
- **Enforced by:** handoff_before_new_work (shell, block)

## Practice

Every turn of a conversation carries the whole of it again, so a long conversation makes each later turn cost more, and a model's context window sets a hard end to it.

- **weighed:** Before a new piece of work starts, the session weighs two costs for that work: going on here (its estimated turns, each carrying the context it holds now) against a handoff (writing a short handoff, then the same turns in a fresh session that starts from the handoff). It also checks whether the context, growing at its own rate, would pass the model's window before the work ends. When a handoff is cheaper, or the window would be passed, the session says so, with its figures, and the human chooses before the work starts here. Exceptions: rewriting the work already in hand starts no new work; a figure that can't be read means nothing is said. *(checked by `handoff_before_new_work`)*
- **real-figures:** The figures come from the session itself, the model's prices and window as the vendor publishes them, and the new work's estimate, never from a fixed size. *(checked by `handoff_before_new_work`; judgment: whether the estimate is a good one)*
- **evidence-stays:** A follow-up that needs this conversation's evidence stays, whatever the figures say. *(judgment: what a follow-up needs is a matter of reading it)*

## Why

A context only grows. Without a check, new work is started wherever the conversation happens to be, and the cost of carrying everything before it is paid on every turn, unseen; near the window, the tool starts dropping earlier context on its own. A fixed threshold is wrong for most models, prices and pieces of work.

## How to check

When a new plan is written, the session's context, the model's prices and window and the plan's turns estimate are read, and the two costs compared. Where any of them can't be read (no record of the session's usage, a model missing from the price table), the check says nothing and lets the work go on: the comparison needs every figure, and a guess would be a false alarm (card 0021). Whether the next work needs this conversation's evidence stays judgment.
