-- Fresh install. Never drops anything. Run inside your own database:
--   mysql -u <user> -p <db_name> < database/schema.sql

CREATE TABLE IF NOT EXISTS categories (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL UNIQUE,
  slug          VARCHAR(100) NOT NULL UNIQUE,
  quiz_eligible BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS users (
  id                BIGINT AUTO_INCREMENT PRIMARY KEY,
  username          VARCHAR(50)  NOT NULL UNIQUE,
  display_name      VARCHAR(120) NOT NULL DEFAULT '',
  email             VARCHAR(150) NOT NULL UNIQUE,
  password_hash     VARCHAR(255) NOT NULL,
  city              VARCHAR(100) NULL,
  followed_desks    JSON NULL,
  preferred_sources JSON NULL,
  is_admin          BOOLEAN NOT NULL DEFAULT FALSE,
  created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS articles (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  url          VARCHAR(700) NOT NULL,
  title        VARCHAR(500) NOT NULL,
  content      LONGTEXT NOT NULL,
  summary      TEXT NULL,
  published_at DATETIME NULL,
  category_id  INT NOT NULL,
  content_hash CHAR(64) NOT NULL UNIQUE,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (category_id) REFERENCES categories(id)
);

CREATE TABLE IF NOT EXISTS bookmarks (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT NOT NULL,
  article_id BIGINT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_article (user_id, article_id),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS facts (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  category_id  INT NOT NULL,
  article_id   BIGINT NULL,
  fact_text    TEXT NOT NULL,
  source_url   VARCHAR(500) NULL,
  content_hash CHAR(64) NOT NULL UNIQUE,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (category_id) REFERENCES categories(id),
  FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS quizzes (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY,
  category_id INT NOT NULL,
  fact_id     BIGINT NULL,
  question    TEXT NOT NULL,
  explanation TEXT NULL,
  status      ENUM('valid','skipped') NOT NULL DEFAULT 'valid',
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (category_id) REFERENCES categories(id),
  FOREIGN KEY (fact_id) REFERENCES facts(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS quiz_options (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  quiz_id    BIGINT NOT NULL,
  label      CHAR(1) NOT NULL,
  text       VARCHAR(500) NOT NULL,
  is_correct BOOLEAN NOT NULL DEFAULT FALSE,
  UNIQUE KEY uq_quiz_label (quiz_id, label),
  FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
  id              BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id         BIGINT NOT NULL,
  category_id     INT NULL,
  total_questions INT NOT NULL DEFAULT 0,
  score           INT NOT NULL DEFAULT 0,
  started_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  finished_at     DATETIME NULL,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS attempt_answers (
  id                 BIGINT AUTO_INCREMENT PRIMARY KEY,
  attempt_id         BIGINT NOT NULL,
  quiz_id            BIGINT NOT NULL,
  selected_option_id BIGINT NULL,
  is_correct         BOOLEAN NOT NULL DEFAULT FALSE,
  time_taken_sec     INT NULL,
  UNIQUE KEY uq_attempt_quiz (attempt_id, quiz_id),
  FOREIGN KEY (attempt_id) REFERENCES quiz_attempts(id) ON DELETE CASCADE,
  FOREIGN KEY (quiz_id) REFERENCES quizzes(id),
  FOREIGN KEY (selected_option_id) REFERENCES quiz_options(id) ON DELETE SET NULL
);
