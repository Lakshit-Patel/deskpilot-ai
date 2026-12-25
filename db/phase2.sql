\getenv password APP_PASSWORD
BEGIN;
CREATE ROLE desk_reader LOGIN PASSWORD :'password' CONNECTION LIMIT 12;
REVOKE ALL ON DATABASE deskpilot FROM PUBLIC;
GRANT CONNECT ON DATABASE deskpilot TO desk_reader;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO desk_reader;
CREATE TABLE employees (employee_id integer PRIMARY KEY CHECK(employee_id > 0));
CREATE TABLE balances (
 employee_id integer REFERENCES employees,
 category text NOT NULL,
 days integer NOT NULL CHECK(days >= 0),
 PRIMARY KEY(employee_id, category)
);
CREATE TABLE assets (
 tag text PRIMARY KEY,
 employee_id integer NOT NULL REFERENCES employees,
 kind text NOT NULL
);
CREATE TABLE tickets (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 employee_id integer NOT NULL REFERENCES employees,
 summary text NOT NULL CHECK(length(trim(summary)) BETWEEN 1 AND 200),
 status text NOT NULL DEFAULT 'open' CHECK(status IN ('open','closed','pending'))
);
INSERT INTO employees SELECT generate_series(1,5);
INSERT INTO balances SELECT employee_id, 'annual', 10 + employee_id FROM employees;
INSERT INTO assets SELECT 'LT-' || employee_id, employee_id, 'laptop' FROM employees;
INSERT INTO tickets(employee_id,summary,status)
 SELECT employee_id,'Printer setup',CASE WHEN employee_id=2 THEN 'closed' ELSE 'open' END
 FROM employees ORDER BY employee_id;
GRANT SELECT ON balances, assets TO desk_reader;
GRANT SELECT(id,status,employee_id), INSERT(employee_id,summary) ON tickets TO desk_reader;
COMMIT;
