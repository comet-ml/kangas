# Security Policy

## Supported versions

Security fixes go into the latest release of Kangas. Please upgrade with
`pip install -U kangas` before reporting, and check whether the issue
still exists.

| Version          | Supported |
| ---------------- | --------- |
| Latest (2.4.x)   | Yes       |
| Older            | No        |

## Reporting a vulnerability

**Please do not report security vulnerabilities in public GitHub issues,
discussions, or pull requests.**

Report them privately through GitHub instead:

1. Go to the [Security tab](https://github.com/comet-ml/kangas/security)
   of this repository.
2. Click **Report a vulnerability**.
3. Fill in the form. Only the maintainers can see it.

Please include:

- the affected version(s) and how Kangas was run (`kangas server`,
  notebook, hosted, etc.)
- steps to reproduce, ideally with a minimal DataGrid or script
- the impact you expect (for example, code execution or file access)
- a suggested fix, if you have one

## What to expect

- We will acknowledge your report within **5 business days**.
- We will work with you on a fix and keep you updated on progress.
- When a fix is released, we will publish a GitHub security advisory
  and, where appropriate, request a CVE. We will credit you unless you
  ask us not to.

Please give us a reasonable amount of time to release a fix before
disclosing the issue publicly. We aim for **90 days** or less.

## Scope

Kangas runs a local web server and opens DataGrid files, which are
SQLite databases that may come from untrusted sources. Of particular
interest are:

- code execution or file access triggered by opening or viewing a
  DataGrid
- code execution through filters, sorting, computed columns, or other
  query input
- unauthenticated access to the Kangas server from other machines

Only open DataGrids from sources you trust, and do not expose the Kangas
server to untrusted networks.
