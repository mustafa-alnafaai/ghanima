# Code signing policy

**Free code signing provided by [SignPath.io](https://signpath.io/), certificate by
[SignPath Foundation](https://signpath.org/).**

This policy describes which Ghanima artifacts are code-signed, how they are built and verified,
who is responsible for them and how privacy is handled.

- Project: **Ghanima (غنيمة)** — <https://github.com/mustafa-alnafaai/ghanima>
- Maintainer / author: **Mustafa Saad Mutashar Al-Nafaai** (Iraq) — GitHub [@mustafa-alnafaai](https://github.com/mustafa-alnafaai)
- License: **GPL-3.0** ([LICENSE](LICENSE))
- Download page: <https://github.com/mustafa-alnafaai/ghanima/releases>
- Privacy policy: [PRIVACY.md](PRIVACY.md)
- Security policy: [SECURITY.md](SECURITY.md)

## Current status

The project prepared its repository and GitHub Actions workflow for the **SignPath Foundation**
open-source signing program and **submitted its application on 2026-12-29**. The application is
pending review; published `Ghanima.exe` builds are **unsigned** until it is approved. Windows will
show "Unknown Publisher" for those builds. This section will be updated when SignPath Foundation
accepts the project and the first signed release is published.

## What is signed

- **`Ghanima.exe`** — the Windows x64 desktop application launcher built from this repository.
  It is the only executable produced by the project.

Not signed:

- the portable ZIP archive itself (its members are covered by signed `Ghanima.exe` and by the
  published SHA-256 checksums);
- helper scripts (`launch.vbs`, `ensure_engine.ps1`, `install.ps1`, `uninstall.ps1`,
  `build.ps1`, `release.ps1`);
- the bundled browser extension's JavaScript, HTML, CSS, icons and locale files;
- source archives and documentation.

The bundled claim engine is a fork of the GPL-3.0 project Free Game Claimer. The signed binary is
Ghanima's own application executable; upstream binaries are not signed or redistributed by this
project. The extension is loaded from the plain files in `extension/` next to the app and is not
an Authenticode-signed PE file.

## Build and signing process

1. A release is triggered by a version tag (`vX.Y.Z`) or a manual workflow run on that tag.
2. GitHub Actions runs on **GitHub-hosted Windows runners** only. It checks out the tagged source,
   builds the bundled extension from `extension-source/`, runs the tests and translation check,
   and runs `build.ps1` (PyInstaller) from source to produce `Ghanima.exe`.
3. The workflow uploads the **unsigned** executable as a GitHub Actions artifact and sends it to
   SignPath only when the SignPath repository configuration is present.
4. **Every signing request requires manual approval** by the project's designated approver in
   SignPath. The workflow waits for the decision. The signing policy is restricted to the
   GitHub.com trusted build system, and the signing request must originate from this repository's
   GitHub Actions workflow.
5. After SignPath returns the signed executable, the workflow verifies the Authenticode signature
   (`Valid`), replaces the unsigned build, and only then packages the portable ZIP and
   `SHA256SUMS.txt`.
6. If signing is not configured, or if SignPath rejects/fails the request, the release is either
   published as clearly marked **unsigned** (when not configured) or the signed release job fails
   and nothing is published (when configured but the request failed). A build is never labelled
   signed unless the signature was actually applied and verified.

The release workflow is [`.github/workflows/release.yml`](.github/workflows/release.yml). The
SignPath artifact configuration is [`.signpath/artifact-configuration.xml`](.signpath/artifact-configuration.xml).
Only the executable built by this workflow from this repository is submitted; binaries built
elsewhere are not signed.

## Signing roles and team

| Role | Person |
|---|---|
| Author, maintainer and release approver | Mustafa Saad Mutashar Al-Nafaai ([@mustafa-alnafaai](https://github.com/mustafa-alnafaai)) |
| Committers | None besides the maintainer at this time |
| Signing service and certificate holder | SignPath Foundation / SignPath.io |

- The maintainer reviews the release commit and tag, starts or approves the release, and is the
  person who approves every SignPath signing request.
- No other person currently has write access to the repository or to the SignPath project.
- **MFA requirement:** every team member (currently only the maintainer) must have multi-factor
  authentication enabled on GitHub and must enable it on SignPath when the account is created
  (required by SignPath Foundation).
- Reviewers from SignPath Foundation are not members of the project team; they act for the
  foundation.

## Privacy and network behaviour of the signed software

Ghanima is a local Windows app. It stores its data on the user's device, contacts only the
official store sites to list offers and claim free games, and sends **no telemetry, analytics or
usage data** to the author or to SignPath. Signing happens at build time and adds no runtime code.
The full policy, including the language cookie and the browser profile, is in
[PRIVACY.md](PRIVACY.md).

## Verify a download

- On Windows PowerShell:

  ```powershell
  Get-AuthenticodeSignature .\Ghanima.exe | Format-List Status, StatusMessage, SignerCertificate
  Get-FileHash .\Ghanima-2.4.0-win64.zip -Algorithm SHA256
  Get-Content .\SHA256SUMS.txt
  ```

- A signed build shows an Authenticode signer certificate issued to **SignPath Foundation** and a
  status of `Valid`. Windows will display **SignPath Foundation** as the publisher, not the
  author's name. This is expected: the certificate belongs to the foundation that vouches for
  the build.
- The ZIP itself is not signed; compare its SHA-256 with `SHA256SUMS.txt` published on the same
  GitHub Release, and compare the SHA-256 of `Ghanima.exe` inside the ZIP with the second line.
- Signing does not immediately remove every SmartScreen warning: reputation is built per
  certificate and file over time.

## SignPath Foundation conditions

The project meets the foundation's conditions to the best of the maintainer's knowledge:

- OSI-approved license (GPL-3.0) with no commercial dual licensing;
- no proprietary components; all source is public in this repository (the claim engine fork's
  corresponding source is in `extension-source/`, under the same GPL-3.0);
- actively maintained and already released in this form (GitHub Releases);
- functionality and download/install instructions are documented in [README.md](README.md);
- no malware or unwanted programs; privacy is documented in [PRIVACY.md](PRIVACY.md);
- an uninstaller is provided ([`uninstall.ps1`](uninstall.ps1) and documented in the README);
- binaries are built from source on GitHub-hosted runners by the release workflow;
- every signing request is approved manually by the maintainer;
- the SignPath artifact configuration enforces the PE metadata restrictions required by the
  foundation: `ProductName=Ghanima` and `ProductVersion`/`FileVersion` equal to the release
  version, which the workflow passes as the `version` parameter;
- the code signing policy is linked from the project's home page and from every release page;
- MFA is required for team members on GitHub and SignPath.

The application steps and the maintainer-side configuration checklist are in
[docs/SIGNPATH.md](docs/SIGNPATH.md).

*Last updated: 2026-12-29 — version 2.4.0. Signing status: SignPath Foundation application
submitted, pending review; releases are unsigned until approval.*
