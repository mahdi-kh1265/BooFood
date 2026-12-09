# Password authentication on the Free runtime

R04 replaces the personal-key sign-in screen with username/password fields, password-manager autocomplete, visibility control, loading state and generic credential failures. Public registration is absent. Two accounts are provisioned administratively and retain independent user IDs.

Password records use random 24-byte salts, PBKDF2-HMAC-SHA256 at 600,000 iterations and 32-byte outputs. Local provisioning uses Python's standard library. Worker verification uses native Web Crypto, with the same parameters and constant-time output comparison. Passwords are sent only in HTTPS request bodies and are never logged or cached. Session tokens are independent random values and only their hashes persist in D1. The Secure HttpOnly SameSite Strict cookie and CSRF/origin checks remain.

Sources: OWASP Password Storage Cheat Sheet (https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) and Cloudflare Web Crypto (https://developers.cloudflare.com/workers/runtime-apis/web-crypto/), checked 2026-12-09. This is standard password hashing, not a new challenge-response protocol. Native crypto support does not prove CPU feasibility: the complete work factor must pass emulator and actual production testing. Do not lower the work factor to fit a quota. Production release remains blocked until authentication security and Free-runtime compatibility are verified.

The legacy random-key login API remains compatible with pre-existing high-entropy keys, but newly provisioned password accounts have no such key. Administrative recovery revokes existing keys and all sessions for the selected users. Ordinary authenticated requests do not repeat expensive password verification.

Run `python backend/password_admin.py --output .private/password-bootstrap` once for a genuinely empty database. Keep passwords.json private and apply the accompanying hashed SQL only to the verified intended database. Never upload passwords.json to CI or a public artifact. Do not rerun empty-database provisioning for existing accounts.

For recovery, provide an existing private account manifest with household_id and two accounts containing id and role, and run `python backend/password_admin.py --existing-accounts PATH --output FRESH_PRIVATE_DIRECTORY`. It generates fresh passwords, updates credential records for the same user IDs and invalidates old sessions/keys. Inspect the intended production household first; output files never overwrite existing credentials. Apply the SQL in one verified atomic administrative operation. No public recovery endpoint exists. Save the new credentials in a password manager and securely remove obsolete local copies manually.

Production passwords have not been generated or applied merely by adding this source code. Emulator tests use independently generated disposable credentials only.
