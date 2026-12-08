# Security
**Reporting:** open a private security advisory on GitHub.

**In place:** scrypt password hashes; random session tokens stored hashed, 8-hour expiry, HttpOnly
SameSite=Strict cookies; required `X-Patchbay` header on writes; per-user ownership checks (404 for
others); input validation; request, archive, file and chunk limits; in-memory zip reading with path,
secret-file and size filtering; CSP and related headers; auth rate limit; audit log.

**Prompt injection:** excerpts are delimited and the model is told to treat them as data; suspicious text
is flagged. This reduces risk but does not prevent injection. The model has no tools, so the worst case
is a misleading answer.

**Not covered:** no email verification, password reset or MFA; registration reveals whether an email is
taken; rate limits are per process and per direct client IP (behind a proxy all users share one); expired
sessions are not purged; no encryption at rest; secret filtering is by file name only, so secrets pasted
inside source files are stored. Do not upload private code to an instance you do not control. Set
`COOKIE_SECURE=true` behind HTTPS. No independent security review has been done.
