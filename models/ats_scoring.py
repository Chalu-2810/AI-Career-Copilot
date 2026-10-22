"""Rule-based ATS scoring engine."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

# Use try/except to handle both direct execution and package import
try:
    from models.skill_extraction import extract_skills, skill_overlap, _HIGH_WEIGHT
except ImportError:
    from skill_extraction import extract_skills, skill_overlap, _HIGH_WEIGHT

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(\+?\d[\d\-\s().]{7,}\d)")
_YEARS_RE = re.compile(r"(\d+)\+?\s*(?:years|yrs)", re.IGNORECASE)
_SECTION_HEADERS = [
    "experience", "education", "skills", "projects", "summary",
    "certifications", "work history", "professional experience",
]
_BULLET_CHARS = ("-", "*", "•", "▪", "◦")


@dataclass
class ATSResult:
    overall_score: float
    keyword_score: float
    formatting_score: float
    experience_score: float
    matched_skills: List[str] = field(default_factory=list)
    missing_skills: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    high_impact_missing: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "overall_score": self.overall_score,
            "keyword_score": self.keyword_score,
            "formatting_score": self.formatting_score,
            "experience_score": self.experience_score,
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
            "suggestions": self.suggestions,
            "high_impact_missing": self.high_impact_missing,
        }


def _score_keywords(resume_text: str, job_description: str) -> tuple:
    overlap = skill_overlap(resume_text, job_description)
    score = round(overlap["weighted_coverage"] * 100, 1)
    high_impact_missing = [s for s in overlap["missing_skills"] if s in _HIGH_WEIGHT]
    return score, overlap["matched_skills"], overlap["missing_skills"], high_impact_missing


def _score_formatting(resume_text: str) -> tuple:
    suggestions: List[str] = []
    score = 0.0
    text = resume_text or ""
    lower = text.lower()

    has_email = bool(_EMAIL_RE.search(text))
    has_phone = bool(_PHONE_RE.search(text))
    score += 10 if has_email else 0
    score += 10 if has_phone else 0
    if not has_email:
        suggestions.append("Add a professional email address.")
    if not has_phone:
        suggestions.append("Add a phone number.")

    present_sections = [h for h in _SECTION_HEADERS if h in lower]
    section_ratio = len(present_sections) / len(_SECTION_HEADERS)
    score += section_ratio * 40
    if section_ratio < 0.5:
        suggestions.append("Add clear section headers: Experience, Education, Skills, Summary.")

    bullet_lines = sum(1 for line in text.splitlines() if line.strip().startswith(_BULLET_CHARS))
    if bullet_lines >= 5:
        score += 20
    elif bullet_lines >= 2:
        score += 12
        suggestions.append("Add more bullet points to describe achievements quantitatively.")
    elif bullet_lines > 0:
        score += 6
        suggestions.append("Use bullet points to list responsibilities and achievements.")
    else:
        suggestions.append("Use bullet points to list responsibilities and achievements.")

    word_count = len(text.split())
    if 250 <= word_count <= 1200:
        score += 20
    elif 150 <= word_count < 250:
        score += 10
        suggestions.append("Your resume seems short. Aim for 250–1200 words.")
    elif word_count > 1200:
        score += 10
        suggestions.append("Your resume is quite long. Consider trimming to under 1200 words.")
    else:
        suggestions.append("Resume text appears very short or unreadable.")

    seen = set()
    unique_suggestions = [s for s in suggestions if not (s in seen or seen.add(s))]
    return round(min(score, 100.0), 1), unique_suggestions


def _score_experience(resume_text: str, job_description: str) -> float:
    resume_years = [int(y) for y in _YEARS_RE.findall(resume_text or "")]
    job_years = [int(y) for y in _YEARS_RE.findall(job_description or "")]
    if not job_years:
        return 100.0
    required = max(job_years)
    candidate = max(resume_years) if resume_years else 0
    if required == 0:
        return 100.0
    return round(max(0.0, min(candidate / required, 1.0) * 100), 1)


def score_resume(resume_text: str, job_description: str) -> ATSResult:
    resume_text = (resume_text or "").strip()
    job_description = (job_description or "").strip()

    if not resume_text:
        return ATSResult(
            overall_score=0.0, keyword_score=0.0,
            formatting_score=0.0, experience_score=0.0,
            suggestions=["Resume text is empty."]
        )

    keyword_score, matched, missing, high_impact = _score_keywords(resume_text, job_description)
    formatting_score, fmt_suggestions = _score_formatting(resume_text)
    experience_score = _score_experience(resume_text, job_description)

    overall = round(keyword_score * 0.50 + formatting_score * 0.30 + experience_score * 0.20, 1)

    suggestions = list(fmt_suggestions)
    if high_impact:
        suggestions.append("High-impact skills missing: " + ", ".join(high_impact[:6]))
    elif missing:
        suggestions.append("Consider adding these skills if applicable: " + ", ".join(missing[:8]))

    return ATSResult(
        overall_score=overall,
        keyword_score=keyword_score,
        formatting_score=formatting_score,
        experience_score=experience_score,
        matched_skills=matched,
        missing_skills=missing,
        suggestions=suggestions,
        high_impact_missing=high_impact,
    )
