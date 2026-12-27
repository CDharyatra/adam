# Publishing blockers

Date: 2026-12-27. From documentation searches, not legal advice. No submission
work until asked. **Blocker** = cannot publish that feature or product as is.

| # | Issue | Severity | What to do |
|---|---|---|---|
| 1 | [Spotify](https://developer.spotify.com/documentation/web-api/concepts/quota-modes): development mode allows 5 users and needs Premium; wider access needs a company application and review (forum reports say a large existing user base, unconfirmed) | Blocker for playlists | Public version only opens and searches Spotify by link |
| 2 | Speech output uses espeak-ng (GPL-3.0) | Blocker unless the laptop app is GPL | Replace the pronunciation step, or publish under GPL |
| 3 | "Hey Adam" model was trained on audio licensed for non-commercial use | Blocker | Train or find a commercially usable wake model |
| 4 | [Play bans autonomous use of accessibility services](https://support.google.com/googleplay/android-developer/answer/10964491) | Settled by design | The new app has none |
| 5 | Play reviewers will not have the laptop software | High | A demo mode in the app, plus review notes and a video |
| 6 | Unsigned Windows installers trigger SmartScreen warnings | High | Buy code signing, or use the Microsoft Store |
| 7 | Building the India index and roads on a user's PC is slow and large | High | Smaller region choices; possibly ready-made packs (ODbL share-alike then applies) |
| 8 | Microsoft: users of other organisations generally [can't consent to an unverified app](https://learn.microsoft.com/en-au/entra/identity-platform/publisher-verification-overview) | High for work mail | Publisher verification (free, needs a Microsoft partner account) |
| 9 | Data safety form and privacy policy (microphone, location, contacts) | Required | Write both; say data goes only to the user's own laptop |
| 10 | Hardware: tested only on a 6 GB GPU | High | Test a smaller model and state measured minimum specs |
| 11 | Speech recognition is English only | Medium | State it; evaluate other languages later |
| 12 | OpenStreetMap needs attribution | Medium | Show "© OpenStreetMap contributors" in both apps |
| 13 | NVIDIA model licence text not yet read | Medium | Read before shipping |
| 14 | [Android 17 local network permission](https://developer.android.com/privacy-and-security/local-network-permission) | Settled by design | Ask at pairing |
| 15 | Foreground microphone service for wake word needs a declaration and visible notification | Medium | In step 5 |
| 16 | WhatsApp: automation can get accounts banned | Settled by design | Prefilled links only, no logo |
| 17 | [AppFunctions](https://developer.android.com/ai/appfunctions): calling other apps' functions is limited to system assistants | Not usable for us | Intents and links |
| 18 | "Adam" not checked as a trademark | Low for now | Search before release |

Google Maps links need no key or billing. Sign-ins must use OAuth with PKCE, so
no secret ships.
