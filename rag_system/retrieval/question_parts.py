"""Literal supplementary recall for explicitly separated questions.

This does not classify intent or decide whether to use the knowledge base.
The complete original question always retains its independent recall route.
"""
import re


def explicit_question_parts(text):
    # Only completed question sentences. Commas, conjunctions and semicolons
    # can separate conditions or list entries, so do not split on them.
    parts = [part.strip() for part in re.findall(r'[^?？]+[?？]', text)]
    parts = [part for part in parts if len(re.findall(r'[\u4e00-\u9fff]|[A-Za-z0-9_]+', part)) >= 4]
    # Bound extra embedding work. Never silently represent a longer request by
    # only its first few parts; such requests keep the ordinary full query.
    return parts if 2 <= len(parts) <= 4 else []
