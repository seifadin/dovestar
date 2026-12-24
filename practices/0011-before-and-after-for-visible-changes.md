# 0011. Visible changes are compared before and after

- **Priority:** Situational
- **Category:** review
- **Source:** Visual regression testing
- **Applies to:** whoever makes the change and whoever reviews it
- **Applies when:** a change can alter what users see
- **Applies where:** the interface, in every language and text direction the project supports
- **Status:** Accepted
- **Enforced by:** ui_comparison (delivery, block)

## Practice

- **compared:** Before delivering a change that can alter what users see, compare screenshots or rendered states before and after, in every language and text direction the project supports, and explain every difference. *(checked by `ui_comparison`; judgment: whether every language was compared and every difference explained)*

## Why

Visual regressions pass every test that checks logic, and appear first on a user's screen.

## How to check

The project has a comparison tool or routine, and each visible change's review shows its result. A check at hand-over blocks when files the profile lists as the user interface changed and no comparison is recorded. Whether the comparison explains every difference stays judgment.
