# Security policy

## Reporting a vulnerability

Please do not open a public issue. Use **Report a vulnerability** on the Security tab of the GitHub
repository. Include the version, the operating system and steps to reproduce the problem. Please
use invented data, not real secrets.

Fixes are made for the latest version only.

## What counts

SrcFold reads repositories that may be untrusted. These are vulnerabilities:

- Code from a scanned repository is executed.
- A file outside the scanned directory is exported, for example through a link.
- SrcFold uses the network.
- File names or contents break out of the document structure or send control codes to the terminal.
- A file that the documentation says is excluded is exported.
- A crafted file makes SrcFold hang.

## What SrcFold cannot promise

The exclusion rules look at file names and a few well-known key formats. They **cannot** detect
every secret. A password in ordinary source code will be exported if the file is selected. Review a
document before you send it to a service that you do not control.

A `.srcfold.toml` in the scanned repository is applied automatically and can turn secret detection
off. SrcFold then prints a note. Use `--no-config` for repositories that you do not trust.

File contents are exported as they are. They may contain text that tries to instruct an AI
assistant. The document says that contents are data, but a model may not respect that.
