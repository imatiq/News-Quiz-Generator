-- Pipeline tracking tables. Safe to run more than once; existing tables are not touched.
-- Run:  mysql -u <user> -p <your_db> < scripts/pipeline_tracking.sql
use Quizzes;
-- one row per scraped article (replaces scrapped/classified/verified_articles.jsonl)
CREATE TABLE IF NOT EXISTS pipeline_articles (
  id             BIGINT AUTO_INCREMENT PRIMARY KEY,
  url            VARCHAR(500) NOT NULL UNIQUE,
  title          VARCHAR(500) NOT NULL,
  content        MEDIUMTEXT   NOT NULL,
  published_at   DATETIME     NULL,              -- UTC
  category       VARCHAR(100) NULL,              -- from classifier (Llama)
  confidence     FLOAT        NULL,
  final_category VARCHAR(100) NULL,              -- from verifier (Gemini)
  scraped_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) CHARACTER SET utf8mb4;

-- progress of every article in every step (replaces the last_*_id files)
CREATE TABLE IF NOT EXISTS article_stages (
  article_id BIGINT NOT NULL,
  stage      ENUM('classify','verify','quiz','embed') NOT NULL,
  status     ENUM('done','skipped','failed') NOT NULL,
  attempts   INT NOT NULL DEFAULT 1,
  note       VARCHAR(500) NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (article_id, stage),
  KEY ix_stage_status (stage, status),
  CONSTRAINT fk_stage_article FOREIGN KEY (article_id)
    REFERENCES pipeline_articles(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4;
