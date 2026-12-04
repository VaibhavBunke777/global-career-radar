"""Resume upload parser (PDF, DOCX, TXT, LaTeX) and skill extraction."""

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import List
from pypdf import PdfReader

from ..data.vaibhav_profile import VAIBHAV_SKILLS


def extract_text_from_resume_bytes(filename: str, content: bytes) -> str:
    ext = (filename or "").lower().rsplit(".", 1)[-1]
    if ext == "pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()

    if ext == "docx":
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            xml_bytes = zf.read("word/document.xml")
        tree = ET.fromstring(xml_bytes)
        ns_p = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
        ns_t = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
        paras = []
        for p in tree.iter(ns_p):
            texts = [t.text for t in p.iter(ns_t) if t.text]
            if texts:
                paras.append("".join(texts))
        return "\n".join(paras).strip()

    text = content.decode("utf-8", errors="ignore")
    if ext == "tex":
        # Strip LaTeX commands while keeping readable text
        text = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", text)
        text = re.sub(r"[{}%$\\]", " ", text)
        text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_skills_from_resume_text(text: str, existing_skills: List[str]) -> List[str]:
    low = (text or "").lower()
    extra_candidates = [
        "Python", "C++", "SQL", "TypeScript", "React", "FastAPI", "Docker", "Redis",
        "Pandas", "NumPy", "PyTorch", "Scikit-learn", "Financial Modeling", "DCF",
        "LBO", "M&A", "Valuation", "CFA", "Bloomberg", "Tableau", "PowerBI", "Figma",
        "Product Management", "A/B Testing", "Monte Carlo", "VaR", "Machine Learning",
        "AWS", "Spark", "Kubernetes", "Excel", "Risk Management",
    ]
    merged = list(dict.fromkeys((existing_skills or []) + VAIBHAV_SKILLS))
    merged_low = {s.lower() for s in merged}
    for cand in extra_candidates:
        if cand.lower() not in merged_low and re.search(rf"\b{re.escape(cand.lower())}\b", low):
            merged.append(cand)
            merged_low.add(cand.lower())
    return merged
