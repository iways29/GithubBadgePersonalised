# Captain

A conference badge that introduces you, shows a QR code and swaps contact cards with any badge.

## Usage

Wear it on the lanyard and it runs a slideshow on its own: hello, what we build, ask me about, a QR code, and how many people you've met.

- **LEFT / RIGHT** browse the slides. **SELECT** pauses or resumes the show, and it resumes on its own after 20 seconds.
- **Shake it:** anyone can shake your badge to get a "hot take" card.
- **Flip it up to read it yourself:** you see private stats (people met, shakes, battery).
- **Dark room:** party mode turns on, with neon colours and an LED strobe.
- **Back to back with another badge:** you swap contact cards using the built-in Contacts app's protocol, so it works with every badge. People you meet are saved into Contacts.

Set these in Settings or `secrets.py`: `CONTACT_NAME`, plus `CONTACT_LINKEDIN` or `GITHUB_USERNAME`, which you need to swap cards. Optional keys are `BADGE_NICK`, `BADGE_ROLE`, `BADGE_ORG`, `BADGE_AFFIL`, `BADGE_TAGLINE`, `BADGE_EVENT`, `BADGE_SITE` and `BADGE_AUTO_SWAP`. No Wi-Fi is needed.
