# Free code signing with SignPath Foundation

Ghanima is set up to get **free Authenticode code signing for open-source projects** from
[SignPath Foundation](https://signpath.org/) (SignPath.io). The certificate is issued to SignPath
Foundation and signing is performed by SignPath from GitHub Actions. There is no paid certificate,
no Azure account and no private key in this repository.

> **Status:** the SignPath Foundation application was **submitted on 2026-12-29** (the form
> confirmed "Form submitted"). It is **pending review**; published releases remain **unsigned**
> until approval. SignPath will contact the maintainer at the application email
> (mustafa.alnafaai@gmail.com). After approval, every signing request still needs manual approval
> by the owner with SignPath MFA.
>
> SignPath Foundation also evaluates **project reputation** (community adoption such as stars,
> forks, contributors and external usage). Ghanima is a new project; if the application is declined
> for that reason, keep releasing and growing genuine adoption, then re-apply. No other free,
> official Authenticode route for a portable Windows executable currently exists (see the last
> section).

## 1. Eligibility checklist

From [SignPath Foundation's conditions](https://signpath.org/terms):

| Requirement | Ghanima |
|---|---|
| OSI-approved license, no commercial dual licensing | GPL-3.0 for the app and the engine fork. OK. |
| No proprietary components | All source is public; PyInstaller/Node tooling is build-time only; fonts are not redistributed. OK. |
| Actively maintained and already released in the form to sign | GitHub Releases with Windows portable ZIPs. OK. |
| Functionality described on the download page | [README.md](../README.md) and the release notes. OK. |
| No malware / potentially unwanted programs | Automatic claiming of free store giveaways using the user's own signed-in session. OK. |
| Privacy respected and documented | [PRIVACY.md](../PRIVACY.md): local app, no telemetry, no author servers. OK. |
| Uninstaller for installed software | [`uninstall.ps1`](../uninstall.ps1); the app is portable and the installer creates shortcuts only. OK. |
| Binaries built from source in a verifiable way on GitHub-hosted runners | [`.github/workflows/release.yml`](../.github/workflows/release.yml). OK. |
| Every signing request approved by hand | Signing policy with manual approval; see step 3. OK. |
| MFA for every team member on GitHub and SignPath | Enable GitHub 2FA and SignPath MFA. |
| Code-signing policy in the repository with the required phrase, team roles and privacy link | [CODE_SIGNING_POLICY.md](../CODE_SIGNING_POLICY.md). OK. |

## 2. Apply (owner only)

1. Open <https://signpath.org/apply> and fill in the form. Suggested answers:

   - **Project name:** Ghanima (غنيمة)
   - **Project / repository URL:** `https://github.com/mustafa-alnafaai/ghanima`
   - **Homepage URL:** `https://github.com/mustafa-alnafaai/ghanima`
   - **Download URL:** `https://github.com/mustafa-alnafaai/ghanima/releases`
   - **Tagline:** "Never miss a free game — automatic free-game claiming for Epic Games, Steam, GOG and IndieGala."
   - **Category:** Developer tools / Gaming utility (Windows desktop)
   - **License:** GPL-3.0 (`LICENSE`)
   - **Code signing policy URL:** `https://github.com/mustafa-alnafaai/ghanima/blob/main/CODE_SIGNING_POLICY.md`
   - **Privacy policy URL:** `https://github.com/mustafa-alnafaai/ghanima/blob/main/PRIVACY.md`
   - **Description:** "Ghanima is a free and open-source Windows desktop app (GPL-3.0) that
     automatically claims free game giveaways from Epic Games, Steam, GOG and IndieGala using the
     user's own browser session. Bilingual Arabic/English interface. Local-only app with no
     telemetry. We want to sign the Windows x64 executable `Ghanima.exe` (built by PyInstaller on
     GitHub-hosted runners) so users no longer see Unknown Publisher."
   - **Build system:** GitHub Actions (GitHub-hosted `windows-latest` runners).
   - **Reputation / adoption (answer honestly):** public GPL-3.0 repository; first public
     releases v2.2.0–v2.3.1 on 2026-12-28/29; bilingual documentation, automated tests, CodeQL code
     scanning and secret scanning enabled. State the real stars/forks/contributors/downloads at
     application time. Do not invent numbers.
   - **First name, last name, email:** the owner's real name and a monitored email address
     (SignPath sends the invitation and review result there). Keep the email out of the repository.
   - **How did you find SignPath Foundation?** GitHub / open-source recommendations.
   - The only artifact to be signed is `Ghanima.exe`.

2. Answer any follow-up questions from the SignPath Foundation reviewers. They check the items in
   step 1. Keep the repository public and the README/privacy/download page reachable.
3. After approval, accept the invitation to the SignPath.io organization (Open Source
   subscription) and sign in at <https://app.signpath.io>. Enable MFA there, and make sure GitHub
   two-factor authentication is enabled for the account.

## 3. Configure SignPath (after approval)

In <https://app.signpath.io>:

1. **Trusted build system:** add the predefined **GitHub.com** trusted build system to the
   organization and link it to the project. Optionally install the SignPath GitHub App on the
   repository (only needed for audit-log checks).
2. **Project:** slug `ghanima`, repository URL
   `https://github.com/mustafa-alnafaai/ghanima`.
3. **Artifact configuration:** create one with slug `ghanima-exe` and paste the contents of
   [`.signpath/artifact-configuration.xml`](../.signpath/artifact-configuration.xml). It expects
   a ZIP (the GitHub Actions artifact) containing `Ghanima.exe` at its root and applies
   Authenticode signing to it. SignPath Foundation requires file metadata restrictions, so the
   configuration declares a required `version` parameter and enforces
   `ProductName=Ghanima`, `ProductVersion=${version}` and `FileVersion=${version}` on the PE.
   The release workflow passes the tag version (for example `2.3.2`) as that parameter via the
   action's `parameters` input. Make it the project's default or select it by slug.
4. **Signing policy:** slug `release-signing`, using the SignPath Foundation release certificate.
   - Approval: **manual approval** by the approver (the owner) for every request.
   - Trusted build system: GitHub.com — requests must come from a GitHub-hosted workflow run.
   - Optionally restrict it further with pipeline policies (for example, no reruns).
   - A `test-signing` policy with the test certificate can be used for a first trial; the release
     workflow just points at whatever slug you set in the GitHub variable.
5. **CI user / API token:** create a CI user (for example `github-actions`), give it the
   **Submitter** role on `release-signing`, and create an API token. Note the **organization ID**
   (Organization → Settings). Store the token only as a GitHub secret.

## 4. Add the configuration to GitHub

Repository → **Settings → Secrets and variables → Actions**:

| Kind | Name | Value |
|---|---|---|
| Secret | `SIGNPATH_API_TOKEN` | The CI user's API token |
| Variable | `SIGNPATH_ORGANIZATION_ID` | The SignPath organization ID (GUID) |
| Variable | `SIGNPATH_PROJECT_SLUG` | `ghanima` |
| Variable | `SIGNPATH_SIGNING_POLICY_SLUG` | `release-signing` |
| Variable | `SIGNPATH_ARTIFACT_CONFIGURATION_SLUG` | `ghanima-exe` |

Signing turns on only when the secret and all four variables exist. Otherwise the release workflow
prints a warning that names the missing values and publishes the release **unsigned**, clearly
marked in the release notes. A release is never marked signed by a step that did nothing.

## 5. What happens on a release

1. Push a version tag `vX.Y.Z` (the version must match `ghanima/__init__.py`,
   `version_info.txt`, `web/app.js` and the README) or run **Actions → Release → Run workflow**
   and enter that tag.
2. The build job checks out the tag, rebuilds the bundled extension from `extension-source/`,
   runs the Python tests and the translation check, and builds `Ghanima.exe` with PyInstaller on a
   GitHub-hosted Windows runner.
3. The unsigned executable is uploaded as the artifact `ghanima-exe`.
4. If SignPath is configured, the job submits the artifact to SignPath and **waits up to 2 hours**
   for completion. SignPath emails the approver; approve the request in app.signpath.io (manual
   approval). The workflow then downloads the signed executable.
5. The workflow checks that `Get-AuthenticodeSignature` reports `Valid`, then packages the
   portable ZIP with `release.ps1 -SkipBuild` and publishes the ZIP + `SHA256SUMS.txt` as a GitHub
   Release. If signing is configured but rejected, timed out or invalid, the job fails and nothing
   is published; fix the cause and re-run after SignPath approval.
6. The release notes automatically state whether the build is signed by SignPath Foundation or is
   unsigned.

Only the executable produced by this workflow from this repository is submitted. Do not upload
locally built binaries or third-party binaries to SignPath.

> **Use a new tag for the first signed release.** The published `v2.3.1` and `v2.3.2` tags were
> released before SignPath approval and are unsigned. The `v2.3.2` tag includes the metadata
> restrictions and the `version` parameter in the workflow/artifact configuration, but it was
> built without SignPath credentials. After approval, bump the version and publish a new tag
> (for example `v2.3.3`) from `main`; that tag will be built and signed through SignPath.

## 6. What a signed release looks like for users

- Windows shows **SignPath Foundation** as the verified publisher, not "Mustafa Saad Mutashar Al-Nafaai".
  This is expected: the certificate belongs to the foundation that vouches for the build.
- SmartScreen warnings may still appear at first; reputation is built over downloads and time,
  even with a valid signature.
- Users can verify locally:

  ```powershell
  Get-AuthenticodeSignature .\Ghanima.exe | Format-List Status, StatusMessage, SignerCertificate
  Get-FileHash .\Ghanima-2.3.2-win64.zip -Algorithm SHA256
  Get-Content .\SHA256SUMS.txt
  ```

## 7. After approval: update the status notes

- Change the "Current status" section in [CODE_SIGNING_POLICY.md](../CODE_SIGNING_POLICY.md) to
  say the project was accepted and that releases from version X are signed by SignPath
  Foundation.
- Update the signing badge in [README.md](../README.md) and the note in [SECURITY.md](../SECURITY.md).
- Add an entry to [CHANGELOG.md](../CHANGELOG.md).
- Keep the SignPath slugs/variables and the private API token out of git. If the token leaks,
  revoke it in SignPath and create a new one.

## References

- SignPath Foundation conditions: <https://signpath.org/terms>
- Apply: <https://signpath.org/apply>
- GitHub trusted build system and the action: <https://docs.signpath.io/trusted-build-systems/github>
- Action used: `signpath/github-action-submit-signing-request` v3.3
  (`f6fab66967157cd0cb21458b70a4dcf0d0c273eb`)
- Artifact configuration syntax: <https://docs.signpath.io/artifact-configuration/syntax>
- Artifact configuration examples (file metadata restrictions):
  <https://docs.signpath.io/artifact-configuration/examples>

## Why SignPath — and what else exists

For a portable, publicly downloadable Windows executable the realistic options for a
**free, official, CA-backed** signature are very limited:

- **SignPath Foundation (chosen):** free Authenticode signing for eligible open-source projects;
  the certificate is issued to SignPath Foundation and SignPath.io performs the signing from
  GitHub Actions. No private key in this repository, no cost. It is a discretionary programme:
  eligibility includes licence, maintenance, documentation, privacy, manual approval for every
  signing request, and a project reputation assessment.
- **Certum Open Source Code Signing:** as of late 2026 this is no longer a free certificate
  (paid, hardware/SimplySign based); verify current terms before paying.
- **Microsoft Trusted Signing (Azure):** a Microsoft-managed paid service (Basic tier is around
  US$10/month at the time of writing), not free.
- **Microsoft Store:** Store-hosted packages are signed by Microsoft, but only for distribution
  through the Store — it does not sign the portable ZIP and requires MSIX packaging, a Partner
  Center account and Store review.
- **Self-signed certificate / GPG:** not trusted by Windows SmartScreen; useful only for integrity
  checks, not for removing Unknown Publisher.

Until SignPath approves the project, Ghanima releases stay clearly labelled **unsigned** and ship
`SHA256SUMS.txt` so users can verify downloads. Do not promise a signed build before it exists.
