CREATE DATABASE IF NOT EXISTS Quizzes
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE Quizzes;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS attempt_answers;
DROP TABLE IF EXISTS quiz_attempts;
DROP TABLE IF EXISTS quiz_options;
DROP TABLE IF EXISTS quizzes;
DROP TABLE IF EXISTS facts;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS categories;
SET FOREIGN_KEY_CHECKS = 1;

-- ========== STEP 1: TABLES ==========

CREATE TABLE categories (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL UNIQUE,
  slug          VARCHAR(100) NOT NULL UNIQUE,
  quiz_eligible BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE users (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(50)  NOT NULL UNIQUE,
  email         VARCHAR(150) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  is_admin      BOOLEAN NOT NULL DEFAULT FALSE,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE facts (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  category_id  INT NOT NULL,
  fact_text    TEXT NOT NULL,
  source_url   VARCHAR(500) NULL,
  content_hash CHAR(64) NOT NULL UNIQUE,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE quizzes (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY,
  category_id INT NOT NULL,
  fact_id     BIGINT NULL,
  question    TEXT NOT NULL,
  explanation TEXT NULL,
  status      ENUM('valid','skipped') NOT NULL DEFAULT 'valid',
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE quiz_options (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  quiz_id    BIGINT NOT NULL,
  label      CHAR(1) NOT NULL,
  text       VARCHAR(500) NOT NULL,
  is_correct BOOLEAN NOT NULL DEFAULT FALSE,
  UNIQUE KEY uq_quiz_label (quiz_id, label)
);

CREATE TABLE quiz_attempts (
  id              BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id         BIGINT NOT NULL,
  category_id     INT NULL,
  total_questions INT NOT NULL DEFAULT 0,
  score           INT NOT NULL DEFAULT 0,
  started_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  finished_at     DATETIME NULL
);

CREATE TABLE attempt_answers (
  id                 BIGINT AUTO_INCREMENT PRIMARY KEY,
  attempt_id         BIGINT NOT NULL,
  quiz_id            BIGINT NOT NULL,
  selected_option_id BIGINT NULL,
  is_correct         BOOLEAN NOT NULL DEFAULT FALSE,
  time_taken_sec     INT NULL,
  UNIQUE KEY uq_attempt_quiz (attempt_id, quiz_id)
);

-- ========== STEP 2: RELATIONS (FOREIGN KEYS) ==========

ALTER TABLE facts
  ADD CONSTRAINT fk_facts_category
  FOREIGN KEY (category_id) REFERENCES categories(id);

ALTER TABLE quizzes
  ADD CONSTRAINT fk_quizzes_category
  FOREIGN KEY (category_id) REFERENCES categories(id),
  ADD CONSTRAINT fk_quizzes_fact
  FOREIGN KEY (fact_id) REFERENCES facts(id) ON DELETE SET NULL;

ALTER TABLE quiz_options
  ADD CONSTRAINT fk_options_quiz
  FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE CASCADE;

ALTER TABLE quiz_attempts
  ADD CONSTRAINT fk_attempts_user
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  ADD CONSTRAINT fk_attempts_category
  FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL;

ALTER TABLE attempt_answers
  ADD CONSTRAINT fk_answers_attempt
  FOREIGN KEY (attempt_id) REFERENCES quiz_attempts(id) ON DELETE CASCADE,
  ADD CONSTRAINT fk_answers_quiz
  FOREIGN KEY (quiz_id) REFERENCES quizzes(id),
  ADD CONSTRAINT fk_answers_option
  FOREIGN KEY (selected_option_id) REFERENCES quiz_options(id) ON DELETE SET NULL;




USE Quizzes;

-- 1. Create new tables only if they don't already exist
CREATE TABLE IF NOT EXISTS articles (
  id             BIGINT AUTO_INCREMENT PRIMARY KEY,
  category_id    INT NOT NULL,
  title          VARCHAR(500) NOT NULL,
  source         VARCHAR(100) NOT NULL,
  source_url     VARCHAR(500) NULL,
  published_at   DATE NOT NULL,
  full_text      LONGTEXT NOT NULL,
  summary_lead   TEXT NULL,
  summary_points JSON NULL,
  is_lead        BOOLEAN NOT NULL DEFAULT FALSE,
  content_hash   CHAR(64) NOT NULL UNIQUE,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_articles_pub_source (published_at, source),
  CONSTRAINT fk_articles_category FOREIGN KEY (category_id) REFERENCES categories(id)
);

CREATE TABLE IF NOT EXISTS bookmarks (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT NOT NULL,
  article_id BIGINT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_article (user_id, article_id),
  CONSTRAINT fk_bookmarks_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_bookmarks_article FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE CASCADE
);

-- 2. Safely add missing columns to existing tables (no data is removed)
ALTER TABLE users
  ADD COLUMN display_name      VARCHAR(120) NOT NULL DEFAULT '' AFTER username,
  ADD COLUMN city              VARCHAR(100) NULL AFTER password_hash,
  ADD COLUMN avatar_url        VARCHAR(500) NULL AFTER city,
  ADD COLUMN followed_desks    JSON NULL AFTER avatar_url,
  ADD COLUMN preferred_sources JSON NULL AFTER followed_desks;

ALTER TABLE facts
  ADD COLUMN article_id BIGINT NULL AFTER category_id,
  ADD CONSTRAINT fk_facts_article FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE SET NULL;

ALTER TABLE quizzes
  ADD COLUMN article_id BIGINT NULL AFTER category_id,
  ADD CONSTRAINT fk_quizzes_article FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE SET NULL;

ALTER TABLE quiz_attempts
  ADD COLUMN quiz_type ENUM('daily','custom','article') NOT NULL DEFAULT 'daily' AFTER category_id,
  ADD COLUMN title     VARCHAR(200) NULL AFTER quiz_type;