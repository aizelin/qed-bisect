# Security policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | yes       |

## Reporting a vulnerability

Please do not open a public issue. Report it privately through GitHub's
[private vulnerability reporting](https://github.com/aizelin/qed-bisect/security/advisories/new) ("Report a vulnerability" in the
Security tab). You should get a first answer within a week. Once a fix is released, the advisory is
published with credit to the reporter, unless you prefer otherwise.

## Scope

The tool compiles the Rocq file you name, with the options you pass, and writes temporary `qbprobe_*` files next to it (removed afterwards). Only run it on proof files you trust, as you would `rocq c`.

A wrong verdict (a check that passes when it should fail) is a correctness bug: please report it as an
ordinary issue, with the smallest input that shows it.
