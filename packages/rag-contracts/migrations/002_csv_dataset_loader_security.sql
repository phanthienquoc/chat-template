-- CSV dataset loader hardening. Run as the database migration owner.
-- The local Compose login is created as a PostgreSQL superuser by the image;
-- it must not bypass the tenant RLS policies used by the loader and masked views.
GRANT CREATE ON SCHEMA public TO rag;
GRANT USAGE ON SCHEMA public TO rag_readonly;
ALTER ROLE rag NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
