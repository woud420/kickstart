-- MySQL starter schema. Review and evolve this user-owned seed explicitly.
CREATE TABLE IF NOT EXISTS example_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
