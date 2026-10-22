"""Skill extraction module.

Extracts a normalized set of technical/professional skills from free text
using a curated skill taxonomy + keyword/phrase matching.

Improvements (v2):
- Expanded taxonomy (added common modern skills)
- Multi-word skill matching uses word-boundary approach to avoid false submatches
- Added more aliases
- skill_overlap returns weighted coverage (skills have soft weights)
"""
from __future__ import annotations

import re
from typing import Dict, List, Set

# Expanded taxonomy
SKILL_TAXONOMY: Set[str] = {
    # Languages
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust",
    "scala", "kotlin", "swift", "r", "matlab", "perl", "ruby", "php", "bash",
    # Databases
    "sql", "nosql", "postgresql", "mysql", "mongodb", "redis", "elasticsearch",
    "cassandra", "dynamodb", "bigquery", "snowflake",
    # Cloud & Infra
    "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "linux",
    "ansible", "jenkins", "github actions", "circleci",
    # Web
    "react", "angular", "vue", "node.js", "django", "flask", "fastapi",
    "spring boot", "html", "css", "graphql", "rest api",
    # ML / Data
    "machine learning", "deep learning", "nlp", "computer vision",
    "tensorflow", "pytorch", "scikit-learn", "pandas", "numpy", "lightgbm",
    "xgboost", "spark", "hadoop", "airflow", "etl", "data engineering",
    "data analysis", "data visualization", "tableau", "power bi", "excel",
    "dbt", "kafka", "flink",
    # Tools & Process
    "git", "ci/cd", "agile", "scrum", "jira", "confluence",
    "microservices", "devops", "mlops",
    # Soft skills (intentionally limited)
    "communication", "leadership", "project management", "stakeholder management",
}

# Aliases → canonical name
ALIASES: Dict[str, str] = {
    "nodejs": "node.js",
    "k8s": "kubernetes",
    "ml": "machine learning",
    "dl": "deep learning",
    "cv": "computer vision",
    "postgres": "postgresql",
    "js": "javascript",
    "ts": "typescript",
    "powerbi": "power bi",
    "gh actions": "github actions",
    "sklearn": "scikit-learn",
    "spacy": "nlp",
    "huggingface": "nlp",
    "llm": "nlp",
    "gpt": "nlp",
}

# Skills with higher market weight (used in weighted coverage)
_HIGH_WEIGHT: Set[str] = {
    "python", "sql", "aws", "azure", "gcp", "docker", "kubernetes",
    "machine learning", "deep learning", "react", "node.js", "java",
    "typescript", "terraform", "spark",
}

_TOKEN_RE = re.compile(r"[a-zA-Z0-9+#.\-/]+")


def _normalize(text: str) -> str:
    return text.lower()


def _word_boundary_match(skill: str, text: str) -> bool:
    """Match skill as a whole phrase, respecting word boundaries."""
    pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
    return bool(re.search(pattern, text))


def extract_skills(text: str) -> List[str]:
    """Return a sorted list of canonical skills found in `text`."""
    if not text:
        return []

    normalized = _normalize(text)
    found: Set[str] = set()

    # Multi-word and special-char skills: word-boundary substring match
    for skill in SKILL_TAXONOMY:
        if " " in skill or any(ch in skill for ch in ["+", "#", ".", "/"]):
            if _word_boundary_match(skill, normalized):
                found.add(skill)

    # Single-word skills: token match
    tokens = set(_TOKEN_RE.findall(normalized))
    for skill in SKILL_TAXONOMY:
        if " " not in skill and not any(ch in skill for ch in ["+", "#", ".", "/"]):
            if skill in tokens:
                found.add(skill)

    # Aliases
    for alias, canonical in ALIASES.items():
        if alias in tokens or _word_boundary_match(alias, normalized):
            found.add(canonical)

    return sorted(found)


def skill_overlap(resume_text: str, job_description: str) -> dict:
    """Compare skills found in a resume vs a job description.

    Returns coverage as both raw ratio and weighted ratio (high-value skills count more).
    """
    resume_skills = set(extract_skills(resume_text))
    job_skills = set(extract_skills(job_description))

    matched = sorted(resume_skills & job_skills)
    missing = sorted(job_skills - resume_skills)
    extra = sorted(resume_skills - job_skills)

    raw_coverage = (len(matched) / len(job_skills)) if job_skills else 0.0

    # Weighted coverage: high-weight skills count 2x
    def weight(skill: str) -> float:
        return 2.0 if skill in _HIGH_WEIGHT else 1.0

    total_weight = sum(weight(s) for s in job_skills)
    matched_weight = sum(weight(s) for s in matched)
    weighted_coverage = (matched_weight / total_weight) if total_weight > 0 else 0.0

    return {
        "matched_skills": matched,
        "missing_skills": missing,
        "extra_skills": extra,
        "coverage": round(raw_coverage, 3),
        "weighted_coverage": round(weighted_coverage, 3),
    }


if __name__ == "__main__":
    sample = "Looking for a Python developer with AWS, Docker and React experience."
    print(extract_skills(sample))
