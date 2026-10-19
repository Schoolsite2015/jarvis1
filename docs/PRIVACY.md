# JARVIS Privacy & Data Retention Policy

## 1. Local-First Tenet
JARVIS operates strictly on the user's local machine:
- The backend listens solely on loopback interface (`127.0.0.1`).
- Zero telemetry, usage analytics, or external crash reports are collected or transmitted.
- No network requests are initiated without an explicit user-configured external integration.

## 2. Sensitive Data Redaction
The system enforces automated regex and pattern scrubbing before logging or passing strings into reasoning contexts:
- Passwords and secret keys (`sk-...`, JWTs, private keys, authorization headers)
- Credit card / debit card numbers
- Government identification numbers (Aadhaar, SSN, PAN, Passport numbers)
- One-Time Passwords (OTPs) and 2FA tokens

## 3. Storage Locations
- **Database**: `data/jarvis.db` (local SQLite file)
- **Logs**: `logs/jarvis.log` (local structured log files, rotated with size limits)
- **Backups**: `data/backups/`
- **Cache**: `data/cache/`

## 4. Right to Forget
The user maintains full sovereignty over all stored data:
- Individual memory items can be reviewed, edited, or purged through the UI.
- A "Purge All Data" command deletes the SQLite database, vector embeddings, and temporary files irreversibly.
