# NewsPrep — Backend API Contract

This document defines the REST API endpoints, query parameters, and JSON payloads needed to connect the **NewsPrep** frontend screens to a Python (FastAPI / Flask), Gemini, and RAG backend.

All endpoints use `/api/v1` as the base prefix and exchange `application/json`. Authenticated endpoints expect either an HTTP-only session cookie or `Authorization: Bearer <token>`.

---

## 1. Articles, Search & Popups
**Screens:** Editorial Front Page, Search & Filter Results (Latest / Category Views), Reader Profile (Read modal)

### `GET /api/v1/articles`
Returns paginated articles for the front page and filtered category/search views.

- **Query Parameters:**
  - `category` (optional): `all` | `Current Affairs` | `Political` | `International` | `Economy`
  - `q` (optional): keyword search string
  - `source` (optional): `Express Tribune` | `Dawn` | `Reuters`
  - `limit` (optional, default `20`): number of items
- **Response (`200 OK`):**
```json
{
  "items": [
    {
      "id": "a1",
      "category": "Current Affairs",
      "title": "SBP receives $1.2 billion from IMF",
      "source": "Express Tribune",
      "publishedAt": "2026-12-16",
      "displayDate": "16 December 2026",
      "isLead": true,
      "isBookmarked": true
    }
  ],
  "total": 6
}
```

### `GET /api/v1/articles/{articleId}`
Used when the user clicks **Read** / **Read story** to populate the Full Article popup modal.

- **Response (`200 OK`):**
```json
{
  "id": "a1",
  "category": "Current Affairs",
  "title": "SBP receives $1.2 billion from IMF",
  "source": "Express Tribune",
  "displayDate": "16 December 2026",
  "paragraphs": [
    "ISLAMABAD: The State Bank of Pakistan (SBP) on Tuesday received a $1.2 billion tranche...",
    "The disbursement follows the IMF Executive Board's completion of its latest programme review..."
  ]
}
```

### `GET /api/v1/articles/{articleId}/summary`
Used when the user clicks **Summarise** to populate the Summary popup modal (generated or cached by Gemini).

- **Response (`200 OK`):**
```json
{
  "id": "a1",
  "category": "Current Affairs",
  "title": "SBP receives $1.2 billion from IMF",
  "source": "Express Tribune · 16 December 2026",
  "lead": "The State Bank of Pakistan received a $1.2 billion tranche from the IMF...",
  "points": [
    "The disbursement follows the IMF Executive Board completing its latest programme review.",
    "Gross central bank reserves are projected to stay above two months of import cover.",
    "Treasury officials noted that fiscal discipline and energy tariff reforms remain key benchmarks."
  ]
}
```

---

## 2. Quizzes & Scoring
**Screens:** Today's Quiz, Take a Quiz, Front Page & Search Quick Quiz Modal, Quiz Report

### `GET /api/v1/quizzes/daily`
Fetches today's 6-question edition for **Today's Quiz** and the front-page teaser stats.

- **Response (`200 OK`):**
```json
{
  "quizId": "daily-2026-12-17",
  "date": "2026-12-17",
  "questionCount": 6,
  "userStats": {
    "attempts": 3,
    "averagePercent": 70
  },
  "questions": [
    {
      "id": "q1",
      "articleId": "a1",
      "category": "Current Affairs",
      "prompt": "How much did the State Bank of Pakistan receive from the IMF in this tranche?",
      "options": ["$800 million", "$1.2 billion", "$2.4 billion"]
    }
  ]
}
```

### `GET /api/v1/quizzes/custom`
Fetches filtered questions for **Take a Quiz** (by date range, source, and category) or an article-specific **Quick Quiz** modal (`articleId`).

- **Query Parameters:**
  - `dateFrom` (optional): `YYYY-MM-DD`
  - `dateTo` (optional): `YYYY-MM-DD`
  - `source` (optional): `all` | `Express Tribune` | `Dawn` | `Reuters`
  - `category` (optional): `all` | `Current Affairs` | `Political` | `International` | `Economy`
  - `articleId` (optional): e.g. `a1` (returns 2 questions for the inline article modal)
- **Response (`200 OK`):** Same `questions` array shape as `/quizzes/daily`.

### `POST /api/v1/quizzes/{quizId}/submit`
Grades submitted answers, stores the attempt in the database, and returns per-question feedback.

- **Request Body:**
```json
{
  "answers": {
    "q1": 1,
    "q2": 0
  }
}
```
- **Response (`200 OK`):**
```json
{
  "attemptId": "att_9042",
  "score": 5,
  "total": 6,
  "percent": 83,
  "results": [
    {
      "questionId": "q1",
      "selectedIndex": 1,
      "correctIndex": 1,
      "isCorrect": true,
      "explanation": "SBP received $1.2 billion on 15 December."
    }
  ]
}
```

### `GET /api/v1/quizzes/report`
Populates **Quiz Report** with overall accuracy, daily streak, category breakdown, 7-day trend chart, and recent attempts.

- **Response (`200 OK`):**
```json
{
  "readerName": "ATIQ UR REHMAN",
  "period": "December 2026",
  "summary": {
    "totalAttempts": 12,
    "averageAccuracy": 78,
    "dailyStreak": 7,
    "bestCategory": "Current Affairs"
  },
  "byCategory": [
    { "category": "Current Affairs", "accuracy": 85, "attempts": 5 },
    { "category": "Political", "accuracy": 72, "attempts": 4 },
    { "category": "International", "accuracy": 75, "attempts": 3 }
  ],
  "dailyTrend": [
    { "date": "2026-12-11", "percent": 67, "score": 4, "total": 6 },
    { "date": "2026-12-12", "percent": 83, "score": 5, "total": 6 },
    { "date": "2026-12-17", "percent": 83, "score": 5, "total": 6 }
  ],
  "recentAttempts": [
    {
      "attemptId": "att_9042",
      "title": "Daily Quiz — 17 December 2026",
      "score": 5,
      "total": 6,
      "percent": 83,
      "completedAt": "2026-12-17T09:15:00Z"
    }
  ]
}
```

---

## 3. News Assistant (Gemini + RAG Q&A)
**Screens:** News Assistant, Front Page Ask Input

### `POST /api/v1/assistant/ask`
Sends a natural-language question (or one of the preset prompt buttons: *Latest news*, *Summarise this week*, *Political affairs*) to the Python + Gemini RAG pipeline and returns a grounded answer with article citations.

- **Request Body:**
```json
{
  "question": "What did the State Bank decide this month?"
}
```
- **Response (`200 OK`):**
```json
{
  "question": "What did the State Bank decide this month?",
  "answer": "State Bank of Pakistan (SBP) Governor Jameel Ahmad announced on Monday that the monetary policy would be maintained at the current level of 10.5% for the next one and a half months.",
  "citations": [
    {
      "articleId": "a1",
      "label": "Source 1",
      "source": "Express Tribune",
      "displayDate": "17 Dec 2026",
      "headline": "SBP keeps policy rate unchanged at 10.5%"
    }
  ]
}
```

---

## 4. Reader Profile, Preferences & Bookmarks
**Screen:** Reader Profile

### `GET /api/v1/profile`
Loads the signed-in reader's identity, followed desks, preferred sources, and saved bookmarks.

- **Response (`200 OK`):**
```json
{
  "displayName": "ATIQ UR REHMAN",
  "handle": "@imatiq",
  "email": "imatiq@gmail.com",
  "city": "Islamabad",
  "memberSince": "October 2026",
  "avatarUrl": "/uploads/1000158274-ae138d.png",
  "followedDesks": ["Current Affairs", "International Affairs"],
  "preferredSources": ["Express Tribune", "Dawn"],
  "bookmarks": [
    {
      "articleId": "a1",
      "category": "Current Affairs",
      "title": "SBP receives $1.2 billion from IMF",
      "source": "Express Tribune",
      "displayDate": "16 December 2026"
    }
  ]
}
```

### `PATCH /api/v1/profile`
Updates display name, city, followed desks, or preferred sources from the inline **Edit profile** form and preference chips.

- **Request Body (partial updates supported):**
```json
{
  "displayName": "ATIQ UR REHMAN",
  "city": "Islamabad",
  "followedDesks": ["Current Affairs", "Political Affairs"],
  "preferredSources": ["Express Tribune", "Dawn"]
}
```
- **Response (`200 OK`):** Updated profile object.

### `POST /api/v1/bookmarks/{articleId}` & `DELETE /api/v1/bookmarks/{articleId}`
Adds or removes a saved article from the reader's bookmarks.

- **Response (`200 OK`):**
```json
{
  "articleId": "a1",
  "bookmarked": true,
  "totalBookmarks": 4
}
```

---

## 5. Authentication
**Screens:** Login / Auth, Profile Sign Out

- `POST /api/v1/auth/login` — Body: `{ "email": "...", "password": "..." }` → sets session cookie / returns JWT.
- `POST /api/v1/auth/register` — Body: `{ "displayName": "...", "email": "...", "password": "..." }` → creates reader account.
- `POST /api/v1/auth/logout` — Clears session cookie / invalidates token.
