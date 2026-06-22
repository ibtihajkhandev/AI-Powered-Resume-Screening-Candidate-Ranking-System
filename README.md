# 🤖 AI-Powered Resume Screening & Candidate Ranking System

**Task ID:** AI-2
**Internship:** Teyzix Core — June Batch 2026
**Domain:** Artificial Intelligence
**Assigned:** 20th June 2026 | **Deadline:** 29th June 2026

---

## 📌 Overview

This project is an AI-powered resume screening system that automatically processes PDF resumes, extracts candidate information, and ranks applicants against a given job description. It reduces the manual effort of reviewing hundreds of resumes by using NLP and machine learning techniques to score and shortlist candidates.

---

## 🎯 Objectives

- Upload and process multiple PDF resumes
- Extract key candidate information (name, email, phone, skills, education, experience)
- Analyze job descriptions to identify required qualifications
- Score and rank candidates based on their match with the job description
- Display results in a clean dashboard and export to CSV

---

## 🛠️ Tech Stack

| Component | Library / Tool |
|---|---|
| Language | Python 3.x |
| PDF Text Extraction | `pypdf` |
| NLP / NER | `spaCy` (en_core_web_sm) |
| Semantic Matching | `scikit-learn` (TF-IDF + Cosine Similarity) |
| Data Handling | `pandas` |
| Table Display | `tabulate` |
| Environment | Google Colab |

---

## 📁 Project Structure

```
AI-2-Resume-Screening/
│
├── resume_screening.ipynb     # Main Google Colab notebook (12 cells)
├── README.md                  # Project documentation (this file)
├── SUMMARY.txt                # Brief project summary
├── ranked_candidates.csv      # Exported results (generated at runtime)
│
└── resumes/                   # Folder where uploaded PDFs are saved
    ├── candidate1.pdf
    ├── candidate2.pdf
    └── ...
```

---

## ⚙️ How It Works

### Pipeline Flow

```
PDF Resumes
    ↓
Text Extraction (pypdf)
    ↓
Information Extraction (spaCy + Regex)
    → Name, Email, Phone, Skills, Education, Experience
    ↓
Job Description Analysis (TF-IDF + Skill Keywords)
    ↓
Candidate Scoring
    → Semantic Score (TF-IDF Cosine Similarity) — 60%
    → Skill Match Score (Keyword Overlap)       — 40%
    ↓
Ranked Output + CSV Export
```

### Scoring Methodology

The final score is a **weighted combination** of two scores:

| Score Component | Weight | Method |
|---|---|---|
| Semantic Similarity | 60% | TF-IDF Cosine Similarity between resume and JD |
| Skill Match | 40% | Direct keyword overlap between skills lists |

**Formula:**
```
Final Score = (TF-IDF Score × 0.60) + (Skill Match Score × 0.40)
```

This approach ensures both overall textual relevance and specific skill alignment are rewarded.

---

## 🚀 How to Run

### Step 1 — Open in Google Colab
Upload `resume_screening.ipynb` to [Google Colab](https://colab.research.google.com) and open it.

### Step 2 — Run Setup Cells
Run **Cells 1 through 9** in order to install libraries and define all functions.

### Step 3A — Run with Real PDF Resumes
Run **Cell 10**: A file picker will appear. Select your PDF resume files. Then paste your job description in the `JOB_DESCRIPTION` variable.

### Step 3B — Run with Sample Test Data (No PDFs needed)
Run **Cell 12** to test the system with 3 built-in sample candidate profiles.

### Step 4 — Export Results
Run **Cell 11** to download the ranked results as `ranked_candidates.csv`.

---

## 📊 Output

### Ranking Table (printed in Colab)
```
╒══════╤════════════╤═════════════╤══════════════╤════════════╤══════════════╕
│ Rank │ Name       │ Final Score │ Semantic     │ Skill Match│ Skill Gaps   │
╞══════╪════════════╪═════════════╪══════════════╪════════════╪══════════════╡
│  1   │ Ali Hassan │   72.50%    │   68.30%     │   80.00%   │     1        │
│  2   │ Sara Khan  │   55.20%    │   50.10%     │   63.00%   │     3        │
│  3   │ Bilal Ahmed│   21.40%    │   18.20%     │   26.00%   │     5        │
╘══════╧════════════╧═════════════╧══════════════╧════════════╧══════════════╛
```

### Per-Candidate Detail Card
- Name, Email, Phone
- Matched skills (strengths)
- Missing skills (gaps)
- Extra/bonus skills
- Education and experience indicators

### CSV Export
All results are saved to `ranked_candidates.csv` with all fields for further review.

---

## 🔍 Features Implemented

- [x] PDF text extraction (multi-page support)
- [x] Named Entity Recognition for candidate name (spaCy)
- [x] Regex-based email and phone extraction
- [x] Skill keyword matching (40+ tech skills)
- [x] Education and experience detection
- [x] TF-IDF semantic similarity scoring
- [x] Weighted final scoring with explainable methodology
- [x] Strengths and skill gap identification
- [x] Ranked leaderboard dashboard
- [x] CSV export
- [x] Sample test mode (no PDFs required)

---

## ⚠️ Limitations

- Name extraction depends on spaCy NER and may miss names in uncommon formats
- Works best with text-based PDFs; scanned/image PDFs are not supported
- Skill list is predefined — very niche skills may not be detected
- Phone number regex covers common formats but may miss unusual ones

---

## 👤 Author

**Ibtihaj Ahmed Khan**
BS Artificial Intelligence — Benazir Bhutto Shaheed University Liyari, Karachi
GitHub: [ibtihajkhandev](https://github.com/ibtihajkhandev)
Kaggle: [ibtihajahmedkhan](https://www.kaggle.com/ibtihajahmedkhan)
Hugging Face: [Ibtihajkhan20](https://huggingface.co/Ibtihajkhan20)
LinkedIn: [ibtihaj-ahmed-khan](https://www.linkedin.com/in/ibtihaj-ahmed-khan)

---

## 🏢 Organization

**Teyzix Core** — June Batch 2026 Internship
Task: AI-2 | Domain: Artificial Intelligence
