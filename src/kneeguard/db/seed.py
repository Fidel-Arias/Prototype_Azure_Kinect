"""Carga el catalogo YAML (patologias, ejercicios, reglas) en la BD. Idempotente."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..config import Catalog
from .models import ErrorRule, ExerciseProtocol, Pathology


def seed_catalog(session: Session, catalog: Catalog) -> dict[str, int]:
    ex_by_code: dict[str, ExerciseProtocol] = {}
    for ex in catalog.exercises:
        obj = session.get(ExerciseProtocol, ex.code) or ExerciseProtocol(code=ex.code, name=ex.name)
        obj.name, obj.implemented = ex.name, ex.implemented
        session.add(obj)
        ex_by_code[ex.code] = obj
    for p in catalog.pathologies:
        obj = session.get(Pathology, p.code) or Pathology(code=p.code, name=p.name)
        obj.name, obj.in_beta = p.name, p.beta
        obj.exercises = [ex_by_code[c] for c in p.exercises]
        session.add(obj)
    n_rules = 0
    for ex_code, rules in catalog.error_rules.items():
        for r in rules:
            obj = session.get(ErrorRule, (r.code, ex_code)) or ErrorRule(code=r.code, exercise_code=ex_code)
            obj.name, obj.view, obj.feature = r.name, r.view, r.feature
            obj.comparator, obj.threshold, obj.status = r.comparator, r.threshold, r.status
            session.add(obj)
            n_rules += 1
    session.commit()
    return {"exercises": len(catalog.exercises), "pathologies": len(catalog.pathologies), "error_rules": n_rules}
