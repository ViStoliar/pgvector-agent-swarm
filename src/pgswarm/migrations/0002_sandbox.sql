-- Isolated execution of LLM-written SQL. DEVELOPMENT credentials: set your own in production.
CREATE SCHEMA IF NOT EXISTS sandbox;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pgswarm_sandbox') THEN
        CREATE ROLE pgswarm_sandbox LOGIN PASSWORD 'pgswarm_sandbox'
            NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
END
$$;

GRANT USAGE, CREATE ON SCHEMA sandbox TO pgswarm_sandbox;
REVOKE ALL ON documents, chunks FROM pgswarm_sandbox;
ALTER ROLE pgswarm_sandbox SET search_path = sandbox, public;
ALTER ROLE pgswarm_sandbox SET statement_timeout = '3s';
