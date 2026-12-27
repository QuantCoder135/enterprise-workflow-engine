# Security

Passwords are hashed with Argon2. JWT validation restricts decoding to the configured algorithm and checks expiration. Tokens and password data are not included in API user schemas or audit metadata. Production settings reject the development JWT key, default database password, and debug mode.

Protected routes use the authenticated user dependency. Queries for templates, instances, approval tasks, and audit records join organization membership. Template mutation roles are OWNER, ADMIN, and MANAGER. Approval uses the exact stage role and blocks self-approval; there is no administrative override.

Audit records are created transactionally for successful business mutations and exposed read-only through membership-scoped routes. The application provides no update or delete audit endpoint. Request IDs are propagated through a context variable and response header.

No permissive CORS policy is configured. Before deployment, configure TLS termination, secret rotation/storage, rate limiting, database least privilege, backup/restore, monitoring, and any required origin allowlist. SQLite cannot validate PostgreSQL row-lock concurrency. The development environment should not be treated as a production security assessment.
