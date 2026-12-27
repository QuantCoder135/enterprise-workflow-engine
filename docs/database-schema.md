# Database schema

Alembic owns schema changes. Revisions `0001_initial` through `0006_audit_hardening` establish the current schema.

Core relations are users, organizations, memberships, workflow_templates, workflow_stages, workflow_instances, approval_tasks, and audit_logs. IDs are UUIDs; timestamps are timezone-aware. Membership is unique by organization/user. Stage position is unique within a template. Instances have composite template/organization integrity. Approval tasks have composite instance/template and stage/template integrity, and each instance/stage/attempt is unique.

`audit_logs` stores optional organization and actor references with `SET NULL` to retain history when principals are removed. `entity_id` is intentionally not a foreign key, so history can outlive business records. Its JSON metadata excludes authentication secrets by construction and service convention.

The `organizationrole`, `workflowtemplatestatus`, `workflowinstancestatus`, and `approvaltaskstatus` enums represent the current state. Task `attempt` numbers preserve returned-request history.
