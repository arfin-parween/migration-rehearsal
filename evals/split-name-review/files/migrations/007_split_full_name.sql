-- 007: split users.full_name into first_name and last_name
ALTER TABLE users ADD COLUMN first_name TEXT;
ALTER TABLE users ADD COLUMN last_name TEXT;

UPDATE users SET
  first_name = substr(full_name, 1, instr(full_name, ' ') - 1),
  last_name  = substr(full_name, instr(full_name, ' ') + 1);

ALTER TABLE users DROP COLUMN full_name;
