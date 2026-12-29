-- Run once on a new PostgreSQL volume. Only this role owns app objects.
\getenv app_password APP_DB_PASSWORD
CREATE ROLE swadhyay_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
GRANT CONNECT ON DATABASE swadhyay TO swadhyay_app;
GRANT USAGE, CREATE ON SCHEMA public TO swadhyay_app;
