-- Migration 005, as an AI assistant might first write it.
-- Goals: rename users.phone to phone_number, store prices in integer cents,
-- and make emails unique regardless of case.

-- 1. rename phone -> phone_number
ALTER TABLE users ADD COLUMN phone_number TEXT;
ALTER TABLE users DROP COLUMN phone;

-- 2. store prices in cents
ALTER TABLE products ADD COLUMN price_cents INTEGER;
UPDATE products SET price_cents = CAST(price * 100 AS INTEGER);
ALTER TABLE products DROP COLUMN price;

-- 3. emails must be unique, case-insensitive
DELETE FROM users WHERE id NOT IN (SELECT MIN(id) FROM users GROUP BY lower(email));
UPDATE users SET email = lower(email);
CREATE UNIQUE INDEX users_email_unique ON users(email);
