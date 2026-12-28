# Free code signing with SignPath Foundation

Ghanima is set up to get **free Authenticode code signing for open-source projects** from
[SignPath Foundation](https://signpath.org/) (SignPath.io). The certificate is issued to SignPath
Foundation and signing is performed by SignPath from GitHub Actions. There is no paid certificate,
no Azure account and no private key in this repository.

> **Status:** the workflow and configuration are ready, but the SignPath Foundation application
> has **not been submitted/approved at the time of writing**. Published releases remain **unsigned**
> until approval. Only the project owner (Mustafa S.AL-Nafaai) can apply and approve signing
> requests: it needs the owner's identity, accounts, email and MFA.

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

   - **Project / repository URL:** `https://github.com/mustafa-alnafaai/ghanima`
   - **License:** GPL-3.0 (`LICENSE`)
   - **Download / release URL:** `https://github.com/mustafa-alnafaai/ghanima/releases`
   - **Code signing policy URL:** `https://github.com/mustafa-alnafaai/ghanima/blob/main/CODE_SIGNING_POLICY.md`
   - **Description:** "Ghanima is a free and open-source Windows desktop app (GPL-3.0) that
     automatically claims free game giveaways from Epic Games, Steam, GOG and IndieGala using the
     user's own browser session. Bilingual Arabic/English interface. Local-only app with no
     telemetry. We want to sign the Windows x64 executable `Ghanima.exe` (built by PyInstaller on
     GitHub-hosted runners) so users no longer see Unknown Publisher."
   - **Maintainer name and email:** Mustafa S.AL-Nafaai and the owner's email.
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
   a ZIP (the GitHub Actions artifact) containing the single executable `Ghanima.exe` at its root
   and applies Authenticode signing to it. Make it the project's default or select it by slug.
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

## 6. What a signed release looks like for users

- Windows shows **SignPath Foundation** as the verified publisher, not "Mustafa S.AL-Nafaai".
  This is expected: the certificate belongs to the foundation that vouches for the build.
- SmartScreen warnings may still appear at first; reputation is built over downloads and time,
  even with a valid signature.
- Users can verify locally:

  ```powershell
  Get-AuthenticodeSignature .\Ghanima.exe | Format-List Status, StatusMessage, SignerCertificate
  Get-FileHash .\Ghanima-2.2.1-win64.zip -Algorithm SHA256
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
