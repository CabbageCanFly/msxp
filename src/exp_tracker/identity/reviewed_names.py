"""Operator-reviewed I/l name groups; raw OCR is never rewritten."""
import math
import re

from .jobs import match, table
from ..ocr.models import PLACEHOLDER_CHARACTER, same_character_name


def key(name):
    return name.casefold().replace('l', 'i') if isinstance(name, str) else None


def family(job):
    jobs = table()['jobs']
    while job in jobs:
        if jobs[job]['tier'] == 1:return job
        job = jobs[job]['parent']
    return None


def validate(rules):
    if not isinstance(rules, list) or len(rules) > 16:
        raise ValueError('reviewed_names must be a list of at most 16 names')
    names, groups = set(), {}
    for row in rules:
        if not isinstance(row, dict) or row.keys() != {'name', 'family'}:
            raise ValueError('each reviewed name needs exactly name and family')
        name, branch = row['name'], row['family']
        if (not isinstance(name, str) or not re.fullmatch('[A-Za-z0-9]{4,12}', name)
                or same_character_name(name, PLACEHOLDER_CHARACTER) or name.casefold() in names):
            raise ValueError('use unique canonical character names, 4–12 ASCII letters/digits')
        if not isinstance(branch, str) or family(branch) != branch:
            raise ValueError('choose a first-job family: Swordsman, Magician, Archer or Rogue')
        names.add(name.casefold())
        groups.setdefault(key(name), []).append(branch)
    if any(len(branches) < 2 or len(set(branches)) != len(branches) for branches in groups.values()):
        raise ValueError('each I/l name group needs at least two names with distinct job families')
    return rules


def group(rules, name):
    return [row for row in rules if key(row['name']) == key(name)] if name else []


def resolve(evidence, rules, *, selected=None):
    """None for ordinary names; an unresolved group must hold even an exact spelling match."""
    observed = evidence.get('name')
    rows = group(rules, observed)
    if not rows and not observed:rows = group(rules, selected)
    if not rows:return None
    result = dict(status='unresolved', observed_name=observed, name=None)
    score = evidence.get('score')
    job = evidence.get('job') or {}
    job_score = job.get('score')
    if (evidence.get('status') != 'candidate' or type(score) not in (int, float)
            or not math.isfinite(score) or not .9 <= score <= 1
            or not any(same_character_name(observed, row['name']) for row in rows)
            or job.get('status') != 'candidate' or type(job_score) not in (int, float)
            or not math.isfinite(job_score) or not .9 <= job_score <= 1
            or job.get('job') is None or match(job.get('text')) != job['job']):
        return result
    branch = family(job['job'])
    found = [row for row in rows if row['family'] == branch]
    if len(found) == 1:
        result.update(status='resolved', name=found[0]['name'], family=branch, job=job['job'])
    return result


def aliases(rules, name):
    return [row['name'] for row in group(rules, name) if not same_character_name(row['name'], name)]
