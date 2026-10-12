# How to publish JustRain to Google Play

Releases go to Google Play from CI. Nobody uploads AABs by hand. This file
covers the flow, the one-time setup it needs, and what is still manual.

## The flow

```
merge to main
   │
   ▼
.tools/tag_and_push.sh minor "what changed (≤500 chars, shown in Play + F-Droid)"
   │  annotated tag <shortsha>.MM.mm on a commit that is on main
   ▼
GitHub Actions: Android (.github/workflows/android.yml)
   ├─ build      signed APK + AAB, versionCode = commit count of the tag
   │             release notes = tag body (fallback: commits since previous tag)
   │             → GitHub Release (APK), AAB artifact, F-Droid changelog commit
   └─ play       tag on main? secret set?  → upload AAB to the Play track
                 (default: internal testing) with the release notes
   ▼
Testers on the internal track get it within minutes
   │
   ▼
Actions → "Play promote" → Run workflow (internal → production, optional staged %)
   │  waits for approval (environment: google-play-production)
   ▼
Production rollout. Google's review starts automatically.
```

- **Branch pushes** still build a signed prerelease APK and AAB artifact. They
  never go to Play.
- **A tag on a commit that isn't on main** builds as usual, but the `play` job
  skips with a warning.
- **Before the secret exists**, the `play` job skips with a warning, so tagging
  works as it does today.
- **To turn Play uploads off temporarily**, set the repo variable
  `PLAY_PUBLISH=false`.

## One-time setup (owner, about 15 minutes)

### 1. Service account for the Play Developer API

1. In Google Cloud Console, pick or create a project and go to **APIs & Services
   → Library**. Enable **Google Play Android Developer API**.
2. Go to **IAM & Admin → Service accounts → Create service account**, for
   example `justrain-ci`. It needs no Cloud roles.
3. Open the service account, then **Keys → Add key → JSON**, and download the
   file. Treat it like a password.
4. In Play Console, go to **Users and permissions → Invite new users**. Enter
   the service account's email (`…@….iam.gserviceaccount.com`), go to **App
   permissions → JustRain**, and grant:
   - *Release apps to testing tracks*
   - *Release to production, exclude devices, and use Play App Signing*
     (only needed for the promote workflow)
   - *Manage store presence* (only if you later automate listings or
     in-app products)

   New permissions can take a few minutes, occasionally up to 24h, before the
   API accepts them.

### 2. GitHub environments and secrets

Repo → **Settings → Environments**:

| Environment | Used by | Recommended protection |
|---|---|---|
| `google-play` | `play` job (tag → internal) | Deployment branches and tags: tags `*.*.*` only |
| `google-play-production` | `Play promote` workflow | **Required reviewers: you**. Deployment branches: `main` only |

Add the secret to **both** environments. Environment secrets aren't shared
between environments, and keeping the secret out of the repository-wide scope
means no other workflow can read it.

| Secret | Value |
|---|---|
| `PLAY_SERVICE_ACCOUNT_JSON` | The entire contents of the JSON key file |

From the CLI:

```bash
gh secret set PLAY_SERVICE_ACCOUNT_JSON --env google-play < key.json
gh secret set PLAY_SERVICE_ACCOUNT_JSON --env google-play-production < key.json
shred -u key.json   # don't leave the key lying around
```

The signing secrets the build already uses (`ANDROID_KEYSTORE_BASE64`,
`ANDROID_SIGNING_*`) stay as they are. They hold the **upload key**, and Play
App Signing re-signs with the app key.

### 3. Optional repository variables (Settings → Variables → Actions)

| Variable | Default | Meaning |
|---|---|---|
| `PLAY_TRACK` | `internal` | Track tags upload to: `internal`, `alpha` (closed), `beta` (open), `production` |
| `PLAY_RELEASE_STATUS` | `completed` | `completed` = roll out on that track. `draft` = upload only and finish in Play Console. **Draft is required while the app has never been published** (Play rejects other statuses for draft apps). |
| `PLAY_PUBLISH` | *(unset)* | Set to `false` to skip the Play upload entirely |

## Before the first automated release

- [ ] **Merge `ci/play-aab` (and `ci/play-publish`) into `main`.** The billing
  code, Billing Library 8, the tray UI, and this pipeline only exist on those
  branches.
- [ ] **versionCode must be higher than anything already in Play.** It's the
  commit count (`git rev-list --count <tag>`). Bundles up to versionCode 32+
  were uploaded by hand from `ci/play-aab`. `main` was at 28, so a tag on
  today's `main` would be **rejected**. Once `ci/play-aab` is merged
  (fast-forward), the count is higher and stays increasing. Never rewrite
  `main` history: that can lower the count.
- [ ] Do steps 1–2 above. Then tag (`.tools/tag_and_push.sh minor "…"`) and
  watch the `play` job.
- [ ] If the app was never published and Play complains about a draft app, set
  `PLAY_RELEASE_STATUS=draft` and finish that first release in Play Console.
  Remove the variable afterwards.

## Testing the pipeline

1. **Check the key without changing anything.** Go to Actions → **Play promote**
   → Run workflow (branch `main`), with `internal` → `production` and **dry run
   ticked** (the default). Approve the environment prompt. A green run printing
   `[dry run] would promote …` proves the key, the API, the Play permissions,
   and that the internal track has a release. The edit is deleted and nothing
   changes. This needs at least one release already on the internal track.
2. **Test the upload end to end.** Run `.tools/tag_and_push.sh minor "…"` on
   `main`. The `play` job should upload the bundle to the internal track. It
   shows up in Play Console → Testing → Internal testing, and testers get it
   within minutes.
   - To upload without rolling out, set `PLAY_RELEASE_STATUS=draft` first.
     Then review and roll out the draft in Play Console.
   - A tag is a real release: it also creates a GitHub Release and an F-Droid
     changelog commit, so tag something worth shipping.
3. **Promote for real.** Run Play promote again with dry run unticked, and
   optionally with a `user_fraction` such as `0.2`.

## Still manual (Play Console only, or not worth automating)

- **License testers** (Settings → License testing). Required for testing the
  tip without being charged. Done once.
- **Tester lists** for the internal and closed tracks. Done once.
- **The `support_justrain` in-app product** (€1 one-time tip). This can be
  done via the API (`monetization.onetimeproducts`) with the same service
  account, but it's a one-off, so creating it in Play Console → Monetize →
  Products is simpler.
- **Policy forms**: Data safety, content rating, target audience, ads
  declaration. Play asks for these when policies change, and there's no API.
- **Google's review.** It starts automatically once a release is committed.
  Watch Play Console or email for rejections.

## Possible later improvements

- **Native debug symbols.** Play warns that the Rust `.so` libraries have no
  symbols. Zip the unstripped libs and pass `debugSymbols:` to the upload step
  for readable native crash stacks.
- **Store listing from `fastlane/metadata`.** The same folder that F-Droid
  reads could be pushed to Play with `fastlane supply`, so both listings stay
  in sync.
- **Halt or resume a staged rollout.** Add a `--halt` option to
  `.github/scripts/play_promote.py` (set the release `status` to `halted`).

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `The caller does not have permission` | Service account not invited in Play Console (step 1.4), or permissions not yet propagated. |
| `Google Play Android Developer API has not been used in project …` | API not enabled in that Cloud project (step 1.1). |
| `APK specifies a version code that has already been used` | versionCode ≤ an existing upload. See the versionCode item above. |
| `Only releases with status draft may be created on draft app` | App never published. Set `PLAY_RELEASE_STATUS=draft`. |
| `play` job skipped with a "not on main" warning | You tagged a branch commit. Merge to main and tag there. |
| Billing / policy rejection (e.g. old Billing Library) | Fix in code and tag again. The upload is otherwise fine. |
