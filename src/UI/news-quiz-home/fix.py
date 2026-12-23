import os

mapping = {
    "news_quiz_editorial_front_page": ("news-quiz-home", "NewsQuizFrontPage.html"),
    "news_quiz_search_filter_results": ("search-filter-results", "SearchFilterResults.html"),
    "news_quiz_today_s_quiz": ("todays-quiz", "TodaysQuiz.html"),
    "news_quiz_take_a_quiz": ("take-a-quiz", "TakeAQuiz.html"),
    "news_quiz_ask_the_news": ("ask-the-news", "AskTheNews.html"),
    "news_quiz_quiz_report": ("quiz-report", "QuizReport.html"),
    "news_quiz_reader_profile_redesigned": ("user-profile-bookmarks", "UserProfileRedesign.html"),
}

for root, dirs, _ in os.walk(".."):
    for old_dir in list(dirs):
        if old_dir in mapping:
            new_dir, new_file = mapping[old_dir]
            old_path = os.path.join(root, old_dir)
            new_path = os.path.join(root, new_dir)
            old_html = os.path.join(old_path, "code.html")
            if os.path.exists(old_html):
                os.rename(old_html, os.path.join(old_path, new_file))
            os.rename(old_path, new_path)
            print(f"Renamed {old_dir} -> {new_dir}/{new_file}")