-- =====================================================================================================
-- STUDENT PRACTICE: change the database and see the result in the app
--
-- How to run one step in DBeaver CE:
--   1. Open this file in DBeaver (File > Open File), choose the connection to App/instance/autism_app.db.
--   2. Click inside ONE statement, then press Ctrl+Enter. (Alt+X would run the whole file: do not do that.)
--   3. Open the page written under the step in the browser and press F5.
--
-- Notepad++ can open this file to read it, but cannot run it: SQL runs in DBeaver.
-- Every change has an UNDO line under it that puts the original value back.
-- A copy of the database is saved each day in App/instance/backups.
-- =====================================================================================================


-- ===== STEP 1: LOOK (nothing changes) =====
-- See all picture cards.                                       Page: http://127.0.0.1:5000/my-page
SELECT card_id, category, label_en, label_ar, image, is_visible FROM board_cards ORDER BY sort_order;

-- See the child's profile.
SELECT * FROM learner;


-- ===== STEP 2: CHANGE ONE WORD =====
-- The card "drink" becomes "water".                            Page: http://127.0.0.1:5000/board  (tab "I need")
UPDATE board_cards SET label_en = 'water' WHERE card_id = 7;
-- UNDO:
UPDATE board_cards SET label_en = 'drink' WHERE card_id = 7;


-- ===== STEP 3: HIDE A CARD =====
-- 0 = hidden, 1 = shown. The card "TV" disappears from the board.   Page: http://127.0.0.1:5000/board  (tab "Activities")
UPDATE board_cards SET is_visible = 0 WHERE card_id = 29;
-- UNDO:
UPDATE board_cards SET is_visible = 1 WHERE card_id = 29;


-- ===== STEP 4: CHANGE THE CHILD'S NAME =====
--                                                              Page: http://127.0.0.1:5000/my-page
UPDATE learner SET display_name = 'Omar' WHERE learner_id = 1;
-- UNDO:
UPDATE learner SET display_name = 'Sara' WHERE learner_id = 1;


-- ===== STEP 5: ADD A NEW CARD =====
-- category must be one of: core, needs, feelings, people, activities
-- image must be a file that exists in App/data/Tawasol_Symbols (here the "happy" picture is used again)
--                                                              Page: http://127.0.0.1:5000/board  (tab "Feelings")
INSERT INTO board_cards (learner_id, category, label_en, label_ar, image, sort_order)
VALUES (1, 'feelings', 'smile', 'ابتسامة', 'happy.png', 30);
-- UNDO:
DELETE FROM board_cards WHERE label_en = 'smile' AND image = 'happy.png';


-- ===== STEP 6: COUNT AND GROUP (nothing changes) =====
-- How many cards in each category?
SELECT category, COUNT(*) AS cards FROM board_cards GROUP BY category;

-- How many answers did the child give in each game?
SELECT a.activity_type, COUNT(*) AS answers
FROM attempts t JOIN activities a ON a.activity_id = t.activity_id
GROUP BY a.activity_type;
