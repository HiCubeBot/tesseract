# Documentation

[Deutsch](../README.md) · **English**

All documents about Tesseract. Menu and field names match the English web interface.

**For operators**

| Document | Content |
|---|---|
| [installation.md](installation.md) | installation step by step, first steps, troubleshooting |
| [deployment.md](deployment.md) | Docker images, Compose stack, optional services, environment variables |
| [operations.md](operations.md) | operations: updating, backup, restore, CA, monitoring, maintenance |
| [agent.md](agent.md) | Tesseract agent: adding nodes, joining, drift, settings, updates |

**Sign-in and security**

| Document | Content |
|---|---|
| [anmeldung.md](anmeldung.md) | admin sign-in with passkeys and SSO (OIDC), LDAP sync |
| [host-anmeldung.md](host-anmeldung.md) | protect hosts with password, TOTP and passkey (built-in host sign-in) |
| [standorte.md](standorte.md) | locations per person, warning about unusual location changes, suspension |
| [datenschutz.md](datenschutz.md) | privacy: stored data, time limits, data export and erasure |
| [security.md](security.md) | attack surface, hardening, secrets |

**Overview and development**

| Document | Content |
|---|---|
| [features.md](features.md) | complete feature list |
| [architecture.md](architecture.md) | components, data flow, security model, decisions |
| [backend.md](backend.md) | FastAPI controller: structure, uv, configuration, tests |
| [frontend.md](frontend.md) | Svelte UI: structure, components, screens, routes, translations |
| [contributing.md](contributing.md) | Git workflow, development, documentation in two languages |

Changes per version: [changelog](../../CHANGELOG.md)

**Only available in German:** [roadmap](../roadmap.md) and
[security audit 11/2026](../security-audit-2026-11.md).
