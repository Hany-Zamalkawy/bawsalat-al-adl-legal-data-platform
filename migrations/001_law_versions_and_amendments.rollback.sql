-- Rollback for 001_law_versions_and_amendments.sql
-- Drops only additive version/amendment tables; base laws/articles remain untouched.
BEGIN;
DROP TABLE IF EXISTS law_amendments CASCADE;
DROP TABLE IF EXISTS law_versions CASCADE;
DELETE FROM schema_migrations WHERE version = '001_law_versions_and_amendments';
COMMIT;
