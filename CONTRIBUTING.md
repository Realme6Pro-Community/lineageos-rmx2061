# Contributing

Use `main` as the base once the community repository is published. Use a short-lived branch for one change. Send changes to the build kit; keep the upstream mirrors pristine.

Write commit subjects and bodies for readers who have no project history. Name the component and the change, for example `RMX2061: Preserve clock clearance around the dual camera cutout`. Keep private test numbers, machine names and local paths out of commit messages. Use a public tag or a reachable commit when a reference is necessary.

1. Reproduce the issue on the exact [pinned sources](docs/SOURCES.md). Record the build ID, observed result and a regression test. Report security issues [privately](SECURITY.md).
2. Prefer device configuration changes. Explain why a platform change is essential if one is proposed. Keep diagnostic code opt-in.
3. In a separate working checkout, prepare a focused Git diff relative to that project after its prior patches. Put it under `patches/<Android project path>/`, add its filename to `series`, and explain the change and test in [the patch index](patches/README.md). Preserve authorship, SPDX notices and source links. Credit upstream and AI assistance accurately. Never sign off for someone else.
4. Validate on a fresh checkout. Run `python3 scripts/patches.py validate`, `python3 -m unittest discover -s tests -v`, and the [forward/reverse checks](patches/README.md). Compare the resulting tree to the intended baseline. When deliberately changing it, explain any new expected hashes in review; never silently update a failing test.
5. Include only code, patches and documentation in the PR. Keep generated and proprietary files, signing material, raw logs and device identifiers out of Git and issue attachments.

Use an `Assisted-by: LLM` trailer on AI-assisted commits. For a future upstream submission review the [LineageOS charter](https://github.com/LineageOS/charter/blob/main/device-support-requirements.md) and [maintainer expectations](https://wiki.lineageos.org/submission_expectations.html). Maintainership requires human ownership, understanding and direct communication. This project's existing development history includes AI-assisted work predating the trailer convention.
