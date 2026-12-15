-- Schema for the News Quiz Generator (MySQL 8.0.16+). Matches the ERD and what the code expects.
-- Safe to run again: it only creates what is missing and never drops data.
-- Then run seed.sql for the 3 categories.
CREATE DATABASE IF NOT EXISTS mydb
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE mydb;

CREATE TABLE IF NOT EXISTS categories (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL UNIQUE,
  slug          VARCHAR(100) NOT NULL UNIQUE,
  quiz_eligible BOOLEAN      NOT NULL DEFAULT TRUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(50)  NOT NULL UNIQUE,
  email         VARCHAR(255) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  is_admin      BOOLEAN      NOT NULL DEFAULT FALSE,
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS articles (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  url          VARCHAR(700) NOT NULL UNIQUE,
  title        VARCHAR(500) NOT NULL,
  content      LONGTEXT     NOT NULL,
  published_at DATETIME     NULL,
  category_id  INT          NOT NULL,
  content_hash CHAR(64)     NOT NULL UNIQUE,
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_articles_published (published_at),
  CONSTRAINT fk_articles_category FOREIGN KEY (category_id) REFERENCES categories(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS facts (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  article_id   BIGINT   NOT NULL,
  category_id  INT      NOT NULL,
  fact_text    TEXT     NOT NULL,
  content_hash CHAR(64) NOT NULL UNIQUE,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_facts_article  FOREIGN KEY (article_id)  REFERENCES articles(id),
  CONSTRAINT fk_facts_category FOREIGN KEY (category_id) REFERENCES categories(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS quizzes (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY,
  fact_id     BIGINT   NOT NULL,
  category_id INT      NOT NULL,
  question    TEXT     NOT NULL,
  explanation TEXT     NULL,
  status      ENUM('draft','published','rejected') NOT NULL DEFAULT 'draft',
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_quizzes_category_status (category_id, status),
  CONSTRAINT fk_quizzes_fact     FOREIGN KEY (fact_id)     REFERENCES facts(id),
  CONSTRAINT fk_quizzes_category FOREIGN KEY (category_id) REFERENCES categories(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS quiz_options (
  id              BIGINT AUTO_INCREMENT PRIMARY KEY,
  quiz_id         BIGINT       NOT NULL,
  label           CHAR(1)      NOT NULL,
  text            VARCHAR(500) NOT NULL,
  is_correct      BOOLEAN      NOT NULL DEFAULT FALSE,
  -- lets MySQL enforce "at most one correct option per quiz"
  correct_quiz_id BIGINT GENERATED ALWAYS AS (IF(is_correct, quiz_id, NULL)) VIRTUAL,
  UNIQUE KEY uq_option_label (quiz_id, label),
  UNIQUE KEY uq_one_correct  (correct_quiz_id),
  UNIQUE KEY uq_option_quiz  (id, quiz_id),
  CONSTRAINT fk_options_quiz FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS quiz_attempts (
  id              BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id         BIGINT   NOT NULL,
  category_id     INT      NULL,
  total_questions INT      NOT NULL DEFAULT 0,
  score           INT      NOT NULL DEFAULT 0,
  started_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  finished_at     DATETIME NULL,
  CONSTRAINT fk_attempts_user     FOREIGN KEY (user_id)     REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_attempts_category FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS attempt_answers (
  id                 BIGINT AUTO_INCREMENT PRIMARY KEY,
  attempt_id         BIGINT  NOT NULL,
  quiz_id            BIGINT  NOT NULL,
  selected_option_id BIGINT  NULL,
  is_correct         BOOLEAN NOT NULL DEFAULT FALSE,
  time_taken_sec     INT     NULL,
  UNIQUE KEY uq_attempt_quiz (attempt_id, quiz_id),
  CONSTRAINT fk_answers_attempt FOREIGN KEY (attempt_id) REFERENCES quiz_attempts(id) ON DELETE CASCADE,
  CONSTRAINT fk_answers_quiz    FOREIGN KEY (quiz_id)    REFERENCES quizzes(id),
  CONSTRAINT fk_answers_option  FOREIGN KEY (selected_option_id, quiz_id) REFERENCES quiz_options(id, quiz_id)
) ENGINE=InnoDB;
