-- Run once, only if these are missing (check: SHOW COLUMNS FROM users; SHOW TABLES;)
ALTER TABLE users
  ADD COLUMN display_name      VARCHAR(120) NOT NULL DEFAULT '',
  ADD COLUMN city              VARCHAR(100) NULL,
  ADD COLUMN followed_desks    JSON NULL,
  ADD COLUMN preferred_sources JSON NULL;

CREATE TABLE IF NOT EXISTS bookmarks (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT NOT NULL,
  article_id BIGINT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_article (user_id, article_id),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE CASCADE
);
