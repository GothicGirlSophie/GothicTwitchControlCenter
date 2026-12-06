# Roadmap

This roadmap separates currently implemented functionality from planned work. It is not a guarantee of release dates.

## Implemented foundation

- [x] Initial repository and Python project structure
- [x] PySide6 desktop application shell
- [x] Dashboard and navigation pages
- [x] FastAPI backend and health endpoint
- [x] Twitch OAuth Authorization Code Flow with PKCE
- [x] Twitch token validation and user lookup
- [x] Credential storage through `keyring`
- [x] Dashboard connection status and account metadata

## Next: Twitch Manager

- [ ] Dedicated Twitch Manager page
- [ ] Account cards with profile images
- [ ] Multi-account selection and management
- [ ] Connect and disconnect controls
- [ ] Token refresh lifecycle and expiry handling
- [ ] Clear connection/error states

## Planned integrations

- [ ] OBS connection and status
- [ ] Stream and channel information
- [ ] Viewer and follower statistics
- [ ] Overlay management
- [ ] Alerts and notifications
- [ ] Chat management
- [ ] Stream scheduling

## Engineering and quality

- [ ] Automated tests for PKCE and OAuth helpers
- [ ] API tests for health and account status
- [ ] Structured application logging with secret redaction
- [ ] Backend lifecycle management from the desktop app
- [ ] User-facing configuration and diagnostics
- [ ] Expanded developer documentation

## Roadmap policy

A feature should be marked complete only after it exists in the codebase and has been tested. Placeholder navigation pages are not completed integrations.
