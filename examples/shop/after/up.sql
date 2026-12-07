-- Migration 005 after migration-rehearsal. Same goals; no data is lost and the rollback is exact.

-- 1. rename keeps the data
ALTER TABLE users RENAME COLUMN phone TO phone_number;

-- 2. cents: round, don't truncate (19.99 * 100 is 1998.9999... in floating point)
ALTER TABLE products ADD COLUMN price_cents INTEGER;
UPDATE products SET price_cents = CAST(round(price * 100) AS INTEGER);
ALTER TABLE products DROP COLUMN price;

-- 3. merge case-duplicate users into their oldest account instead of deleting them,
--    move their orders over, and keep everything needed to undo it.
CREATE TABLE _mig005_merged_users AS
  SELECT u.*, k.keep_id
  FROM users u
  JOIN (SELECT lower(email) AS e, MIN(id) AS keep_id FROM users GROUP BY lower(email)) k
    ON lower(u.email) = k.e
  WHERE u.id <> k.keep_id;
CREATE TABLE _mig005_moved_orders AS
  SELECT o.id AS order_id, o.user_id AS old_user_id
  FROM orders o JOIN _mig005_merged_users m ON o.user_id = m.id;
CREATE TABLE _mig005_email_case AS
  SELECT id, email FROM users WHERE email <> lower(email);

UPDATE orders
  SET user_id = (SELECT keep_id FROM _mig005_merged_users m WHERE m.id = orders.user_id)
  WHERE user_id IN (SELECT id FROM _mig005_merged_users);
DELETE FROM users WHERE id IN (SELECT id FROM _mig005_merged_users);
UPDATE users SET email = lower(email);
CREATE UNIQUE INDEX users_email_unique ON users(email);
