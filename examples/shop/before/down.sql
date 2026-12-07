-- Rollback for migration 005 (first draft).
DROP INDEX users_email_unique;

ALTER TABLE products ADD COLUMN price REAL;
UPDATE products SET price = price_cents / 100.0;
ALTER TABLE products DROP COLUMN price_cents;

ALTER TABLE users ADD COLUMN phone TEXT;
ALTER TABLE users DROP COLUMN phone_number;
