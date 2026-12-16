USE Quizzes;

-- Purani non-relevant categories hata dein
DELETE FROM categories WHERE slug IN ('ads', 'irrelevant');

INSERT INTO categories (name, slug, quiz_eligible) VALUES
  ('Political Affairs of Pakistan', 'political', TRUE),
  ('Current Affairs of Pakistan', 'current-affairs-pk', TRUE),
  ('International Affairs', 'international', TRUE)
ON DUPLICATE KEY UPDATE
  name = VALUES(name),
  quiz_eligible = VALUES(quiz_eligible);