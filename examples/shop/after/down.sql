-- Rollback for migration 005: restores the data exactly, from the tables the up migration kept.
DROP INDEX users_email_unique;

UPDATE users
  SET email = (SELECT email FROM _mig005_email_case c WHERE c.id = users.id)
  WHERE id IN (SELECT id FROM _mig005_email_case);
INSERT INTO users (id, email, full_name, phone_number, created_at)
  SELECT id, email, full_name, phone_number, created_at FROM _mig005_merged_users;
UPDATE orders
  SET user_id = (SELECT old_user_id FROM _mig005_moved_orders m WHERE m.order_id = orders.id)
  WHERE id IN (SELECT order_id FROM _mig005_moved_orders);
DROP TABLE _mig005_merged_users;
DROP TABLE _mig005_moved_orders;
DROP TABLE _mig005_email_case;

ALTER TABLE products ADD COLUMN price REAL;
UPDATE products SET price = price_cents / 100.0;
ALTER TABLE products DROP COLUMN price_cents;

ALTER TABLE users RENAME COLUMN phone_number TO phone;
