# 0023. Known vulnerabilities are checked before hand-over

- **Priority:** Core
- **Category:** security
- **Source:** NIST SP 800-218, Secure Software Development Framework (SSDF) 1.1, PW.4 (reuse existing, well-secured software) and RV.1 (identify vulnerabilities on an ongoing basis); OWASP Top 10, vulnerable and outdated components; the levels are FIRST's Qualitative Severity Rating Scale for CVSS
- **Applies to:** whoever adds or updates a package, and the work owner who accepts a risk
- **Applies when:** a change adds a package or moves one to another version
- **Applies where:** the project's lock files, before the work is handed over
- **Status:** Accepted
- **Enforced by:** vulnerabilities_checked (delivery, block)

## Practice

- **looked-up:** The packages of a changed lock file are looked up in a public list of known vulnerabilities, in the versions that are handed over. Exceptions: the work owner turned the check off; a package that isn't shown to come from a public registry, whose name stays private; a kind of lock file the check doesn't read, whose ecosystem's own check is named where it has one; no service that could be reached, which is said. *(checked by `vulnerabilities_checked`; judgment: a package named in no lock file)*
- **serious-is-decided:** A vulnerability of level High or Critical, or malware, that the change itself adds is removed, or the work owner accepts it, having seen it named. *(checked by `vulnerabilities_checked`)*
- **rest-is-reported:** What was there before the change, what has a lower or no level, and what could not be looked up is told to the work owner and doesn't stop the work. *(judgment: whether it was told)*

## Why

Most of a program is code somebody else wrote. A package with a published fault is the easiest way in, since the fault and often the way to use it are public. The cheapest moment to choose another version is before the package is relied on. Stopping for old faults as well would block every change for something it didn't cause, and people learn to wave such a stop through.

## How to check

Compare the lock files with those before the change, and look up what is new. The result names each vulnerability with its identifier and level, what was not looked up, and why. A service that can't be reached is said to be so; no answer is never read as none found. A list knows only what was published: a clean result is no proof that a package is safe.
