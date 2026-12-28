-- =====================================================================================================
-- AI-Based Autism Support Web Application: main SQL queries (SQLite)
--
-- The app runs these queries from its Python files. Each one is copied from the code; the comment above it
-- gives the file and line. A "?" is a value the app fills in when it runs the query (for example the child's
-- id). Values are always passed this way, never joined into the SQL text, which prevents SQL injection.
--
-- The tables are in schema.sql.
-- =====================================================================================================


-- =====================================================================================================
-- 1. CREATING THE DATABASE (App/python/database.py)
-- =====================================================================================================

-- Is this the first start? (no child yet)                                          database.py line 165
SELECT COUNT(*) FROM learner;

-- Add a child (a parent on My children, or the first start)                        database.py line 210
INSERT INTO learner (display_name, parent_id) VALUES (?, ?);

-- The picture cards of the new child's communication board                          database.py line 212
INSERT INTO board_cards (learner_id, category, label_en, label_ar, image, sort_order) VALUES (?, ?, ?, ?, ?, ?);

-- Add every game question (questions that already exist are skipped)               database.py line 204
INSERT OR IGNORE INTO activities (activity_type, skill, item_id, difficulty_level, item_rating) VALUES (?, ?, ?, ?, ?);


-- =====================================================================================================
-- 2. THE CHILD PLAYS (App/python/learner_pages.py)
-- =====================================================================================================

-- Show the visible cards on the communication board                            learner_pages.py line 113
SELECT * FROM board_cards WHERE learner_id = ? AND is_visible = 1 ORDER BY sort_order;

-- Save a tap on a board card                                                   learner_pages.py line 172
INSERT INTO communication_log (learner_id, card_id) VALUES (?, ?);

-- Save an answer (the ratings stored are the ones from BEFORE the answer)      learner_pages.py line 293
INSERT INTO attempts (learner_id, activity_id, learner_rating, item_rating, correct, score, response_time_ms, hints_used, session_minute, recent_accuracy, language, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);

-- Update the child's Elo score in the skill after the answer                   learner_pages.py line 299
UPDATE skill_ratings SET elo_rating = ?, attempt_count = attempt_count + 1, updated_at = datetime('now', 'localtime') WHERE learner_id = ? AND skill = ?;

-- Update the question's difficulty after the answer                            learner_pages.py line 301
UPDATE activities SET item_rating = ?, answer_count = answer_count + 1 WHERE activity_id = ?;

-- Save a break suggestion                                                      learner_pages.py line 247
INSERT INTO break_events (learner_id, reason, session_minute) VALUES (?, ?, ?);

-- Stars today: correct answers given today                                     learner_pages.py line 57
SELECT COUNT(*) FROM attempts WHERE learner_id = ? AND correct = 1 AND date(timestamp) = ?;

-- "Continue" button: the last activity the AI chose inside a game              learner_pages.py lines 68-74
SELECT a.* FROM recommendations r JOIN activities a ON a.activity_id = r.activity_id WHERE r.learner_id = ? AND r.reason IN ('level_up', 'same', 'easier') ORDER BY r.rec_id DESC LIMIT 1;


-- =====================================================================================================
-- 3. THE PARENT AREA (App/python/parent_pages.py)
-- =====================================================================================================

-- Dashboard totals: number of answers, share correct, days played              parent_pages.py line 67
SELECT COUNT(*) AS answers, COALESCE(AVG(correct), 0) AS accuracy, COUNT(DISTINCT date(timestamp)) AS days FROM attempts WHERE learner_id = ?;

-- Dashboard: the 3 most used board cards in the last 7 days                    parent_pages.py line 76
SELECT c.image, c.label_en, COUNT(*) AS taps FROM communication_log l JOIN board_cards c ON c.card_id = l.card_id WHERE l.learner_id = ? AND l.created_at >= date('now', 'localtime', '-7 days') GROUP BY c.card_id ORDER BY taps DESC LIMIT 3;

-- Save the child's settings                                                    parent_pages.py line 131
UPDATE learner SET display_name = ?, language = ?, preferred_activities = ?, calm_mode = ?, picture_style = ? WHERE learner_id = ?;

-- Show or hide a board card                                                    parent_pages.py line 147
UPDATE board_cards SET is_visible = 1 - is_visible WHERE card_id = ? AND learner_id = ?;

-- Add a new board card at the end of the board                                parent_pages.py line 171
INSERT INTO board_cards (learner_id, category, label_en, label_ar, image, sort_order) VALUES (?, ?, ?, ?, ?, ?);

-- Delete a board card: first its taps (they link to it), then the card       parent_pages.py lines 188-189
DELETE FROM communication_log WHERE card_id = ?;
DELETE FROM board_cards WHERE card_id = ?;

-- Export every answer as a CSV file                                            parent_pages.py line 224
SELECT a.*, t.activity_type, t.skill, t.item_id, t.difficulty_level FROM attempts a JOIN activities t ON t.activity_id = a.activity_id ORDER BY a.attempt_id;


-- =====================================================================================================
-- 4. THE AI (App/python/ai_model.py, ai_insights.py, ai_board.py)
-- =====================================================================================================

-- Read the real answers to train the model (scripted demo answers are left out)        ai_model.py line 72
SELECT 'real-' || a.learner_id AS learner_key, a.timestamp, a.learner_rating, a.item_rating, a.correct, a.response_time_ms, a.hints_used, a.session_minute, t.activity_type, t.skill FROM attempts a JOIN activities t ON t.activity_id = a.activity_id WHERE a.source = 'real' ORDER BY a.attempt_id;

-- Save a newly trained model and its results                                           ai_model.py line 145
INSERT INTO model_versions (rows_used, learners, auc, log_loss, brier, baseline_auc, baseline_log_loss, baseline_brier, band_rows, band_success, training_data, file_path, is_active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?);

-- Load the model in use                                                                ai_model.py line 176
SELECT * FROM model_versions WHERE is_active = 1 ORDER BY model_id DESC LIMIT 1;

-- How often the child played each activity                                             ai_model.py line 238
SELECT activity_id, COUNT(*) AS n FROM attempts WHERE learner_id = ? GROUP BY activity_id;

-- Save the AI's choice of the next activity                                            ai_model.py line 254
INSERT INTO recommendations (learner_id, activity_id, predicted_p, method, model_id, reason, elo_p) VALUES (?, ?, ?, ?, ?, ?, ?);

-- Parent report: how many times the AI made the game harder, easier or kept it      ai_insights.py line 27
SELECT reason, COUNT(*) FROM recommendations WHERE learner_id = ? GROUP BY reason;

-- Parent report: the child's current level in each skill (subquery)                 ai_insights.py line 30
SELECT t.skill, t.activity_type, t.difficulty_level FROM attempts a JOIN activities t ON t.activity_id = a.activity_id WHERE a.attempt_id IN (SELECT MAX(a2.attempt_id) FROM attempts a2 JOIN activities t2 ON t2.activity_id = a2.activity_id WHERE a2.learner_id = ? GROUP BY t2.skill) ORDER BY t.skill;

-- Parent report: first rating in the period and number of answers (window function) ai_insights.py line 45
SELECT a.learner_rating, COUNT(*) OVER () FROM attempts a JOIN activities t ON t.activity_id = a.activity_id WHERE a.learner_id = ? AND t.skill = ? AND a.timestamp >= ? ORDER BY a.attempt_id LIMIT 1;

-- Parent report: days played, answers, average time and share correct               ai_insights.py line 68
SELECT COUNT(DISTINCT date(timestamp)), COUNT(*), AVG(response_time_ms), AVG(correct) FROM attempts WHERE learner_id = ? AND timestamp >= ?;

-- Board suggestions: every tap of the child, in order                                  ai_board.py line 39
SELECT card_id, created_at FROM communication_log WHERE learner_id = ? ORDER BY created_at, log_id;


-- =====================================================================================================
-- 5. RESET PROGRESS (App/python/database.py, parent page "Reset progress")
-- =====================================================================================================

-- Start every skill again at 1200                                              database.py line 254
UPDATE skill_ratings SET elo_rating = ?, attempt_count = 0 WHERE learner_id = ?;

-- Put every question back to its starting difficulty (only when the app has one child) database.py line 256
UPDATE activities SET item_rating = ? + ? * (difficulty_level - 1), answer_count = 0;

-- Forget the AI's past choices                                                 database.py line 258
DELETE FROM recommendations WHERE learner_id = ?;

-- Only when "delete everything" is chosen: delete answers, taps and breaks     database.py line 261
DELETE FROM attempts WHERE learner_id = ?;
DELETE FROM communication_log WHERE learner_id = ?;
DELETE FROM break_events WHERE learner_id = ?;


-- =====================================================================================================
-- 6. USER ACCOUNTS AND LEVELS (App/python/users.py, admin page "Users")
-- =====================================================================================================

-- Log in: find the account by its name (passwords are checked as hashes, in Python)   users.py line 38
SELECT * FROM users WHERE username = ?;

-- Save the time of the last login                                              users.py line 72
UPDATE users SET last_login = datetime('now', 'localtime') WHERE user_id = ?;

-- The Users page: every account, the main admin first                          users.py line 46
SELECT * FROM users WHERE is_approved = 1 ORDER BY is_main DESC, role, username;

-- The Users page: registered accounts that wait for approval                   users.py line 55
SELECT * FROM users WHERE is_approved = 0 ORDER BY created_at, user_id;

-- Create account page: a person registers with an email and waits for approval users.py line 134
INSERT INTO users (username, email, password_hash, role, is_approved) VALUES (?, ?, ?, ?, 0);

-- The admin approves a waiting account and chooses its level                   users.py line 163
UPDATE users SET is_approved = 1, role = ? WHERE user_id = ?;

-- Add an account (the password is stored as a hash, never as text)             users.py line 146
INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?);

-- Change the level of an account, or stop it from logging in                   users.py line 187
UPDATE users SET role = ?, is_active = ? WHERE user_id = ?;

-- Give an account a new password                                               users.py line 191
UPDATE users SET password_hash = ? WHERE user_id = ?;

-- Delete an account                                                            users.py line 204
DELETE FROM users WHERE user_id = ?;


-- =====================================================================================================
-- 7. PARENTS AND CHILDREN (App/python/children.py, page "My children" / "Children")
-- =====================================================================================================

-- A parent: only their own children                                            children.py line 27
SELECT * FROM learner WHERE parent_id = ? ORDER BY learner_id;

-- The admin: every child                                                       children.py line 25
SELECT * FROM learner ORDER BY learner_id;

-- A child account: the one child it opens                                      children.py line 28
SELECT * FROM learner WHERE learner_id = ?;

-- The admin gives a child to a parent account                                  children.py line 74
UPDATE learner SET parent_id = ? WHERE learner_id = ?;

-- The admin chooses which child a child account opens                          users.py line 172
UPDATE users SET learner_id = CASE WHEN role = 'child' THEN ? END WHERE user_id = ?;

-- An account that is no longer a parent: the children wait for another parent  users.py line 189
UPDATE learner SET parent_id = NULL WHERE parent_id = ?;
