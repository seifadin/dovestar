# 0018. Guards check themselves

- **Priority:** Core
- **Category:** tooling
- **Source:** Learned in project work
- **Applies to:** whoever builds or updates a project's guards, and the tools that run them
- **Applies when:** a project's guards are run by hooks of a tool that can change underneath them
- **Applies where:** the start of a session, and the hooks the guards run from
- **Status:** Accepted
- **Enforced by:** guard_data_protected (write, block)
- **Enforced by:** guard_data_protected_shell (shell, block)
- **Enforced by:** self_integrity (session-start, warn)
- **Enforced by:** fixed_clock (session-start, warn)
- **Enforced by:** session_settings (session-start, warn)
- **Enforced by:** settings_not_loosened (config-change, warn)

## Practice

A guard that silently stops working is worse than none, so the guards check themselves.

- **wired:** At the start of a session a check confirms that the guards are wired and that the values they read are present, and saves a fingerprint of what it checked: the guards' own version, the list of the guards, the data files they read (hook wiring, stages, defaults, secret patterns), and the version of the tool that runs the session and fires the hooks. It runs again only when one of those changes. *(checked by `self_integrity`, `fixed_clock`, `session_settings`; judgment: a start the host never ran)*
- **first-use:** A value that appears only when it is used (for example, the role of an agent) is checked on its first use, once. *(judgment: each check that reads such a value does this itself)*
- **fails-closed:** A guard whose failure would let a release or a hand-over through blocks when a value it needs is missing, and so does a gate that can't read its conditions; every other guard lets the work go on and warns. Exception: the hand-over decision as a whole runs on every action, so if it fails to run, the work goes on rather than stopping everything. *(judgment: which guards fail closed is named where they are registered, and tested in Dovestar's repository)*
- **records-protected:** The folder the guards keep their state in (the plans, the state and the fingerprint) is protected from the assistant, so a guard's own record can't be rewritten to let work through: an edit there is denied, and so is a shell command that names the folder. Exceptions: a command that runs the plugin's own tools from the plugin's scripts folder, only reads, or keeps the open-points list or the error log by a path named in full; a script with a pattern that could stand for the folder, when the human answers yes to the question about it. *(checked by `guard_data_protected`, `guard_data_protected_shell`; judgment: a path built out of sight)*
- **settings-kept:** A settings file that starts to loosen the guards during a session is reported. *(checked by `settings_not_loosened`)*
- **mode-as-written:** A guard acts as its card says: one marked block stops the action, or asks where the human decides; one marked warn reports. Exception: the project's owner sets another mode for it. *(judgment: tested in Dovestar's repository)*

## Why

Guards sit between a mistake and its cost, and they depend on things the project does not control: the tool's hook fields, its version, its settings. When one changes, a guard can fail without a sound, and the rule it enforced goes back to depending on recall, with nobody told.

## How to check

The session start reports a missing hook or value as a warning; the fingerprint is saved and read again at the next start, and the check does not repeat while it is unchanged. Which guards fail closed and which fail open is named where the guards are registered. The protection sees edit-tool writes and shell commands that name the folder, by path, variable, link or pattern; an interpreter's code is read where the command gives it or names its file; a path built up from other variables, a loop that reads names from a pipe, or code loaded by that code, is not seen. A settings file that starts to loosen the guards during a session is reported; its reload is stopped only where the project's owner asks for that. A change to a guard's own wiring that no check can see stays judgment, for the reviewer.
