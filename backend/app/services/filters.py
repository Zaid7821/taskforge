"""Structured issue filter AST → SQLAlchemy expressions.

Grammar (JSON)::

    node      := group | condition
    group     := {"op": "and" | "or", "conditions": [node, ...]}
    condition := {"field": <name>, "op": <operator>, "value": <json>}

Every field is whitelisted with its allowed operators and value parser. Values are
always bound parameters; field names never reach SQL text. A text query language
can later be parsed into this same AST.
"""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, false, func, not_, or_, select, true
from sqlalchemy.sql.elements import UnaryExpression

from app.core.errors import ValidationFailed
from app.models import Issue, IssueLabelLink, IssuePriority, IssueStatus, IssueType, Sprint
from app.models.enums import IssueKind, SprintState, StatusCategory

MAX_DEPTH = 5
MAX_CONDITIONS = 50
MAX_LIST = 100


@dataclass
class Ctx:
    user_id: uuid.UUID
    today: date


# ----------------------------------------------------------------------------- value parsers


def _uuid(v: Any, ctx: Ctx) -> uuid.UUID:
    if v == "me":
        return ctx.user_id
    try:
        return uuid.UUID(str(v))
    except (ValueError, TypeError) as exc:
        raise ValidationFailed(f"Invalid id: {v!r}", code="invalid_filter") from exc


def _date(v: Any, ctx: Ctx) -> date:
    if v == "today":
        return ctx.today
    if isinstance(v, str) and (m := re.fullmatch(r"([+-]?\d{1,4})d", v)):
        return ctx.today + timedelta(days=int(m.group(1)))
    try:
        return date.fromisoformat(str(v))
    except ValueError as exc:
        raise ValidationFailed(f"Invalid date: {v!r}", code="invalid_filter") from exc


def _number(v: Any, ctx: Ctx) -> float:
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise ValidationFailed(f"Expected a number, got {v!r}", code="invalid_filter")
    return float(v)


def _bool(v: Any, ctx: Ctx) -> bool:
    if not isinstance(v, bool):
        raise ValidationFailed(f"Expected true/false, got {v!r}", code="invalid_filter")
    return v


def _enum(enum_cls) -> Callable[[Any, Ctx], str]:
    def parse(v: Any, ctx: Ctx) -> str:
        try:
            return enum_cls(v).value
        except ValueError as exc:
            raise ValidationFailed(f"Invalid value {v!r}", code="invalid_filter") from exc

    return parse


def _text(v: Any, ctx: Ctx) -> str:
    if not isinstance(v, str) or len(v) > 200:
        raise ValidationFailed("Text filter must be a string up to 200 characters", code="invalid_filter")
    return v.strip()


# ----------------------------------------------------------------------------- field builders

COMPARE = {"eq", "neq", "gt", "gte", "lt", "lte"}
SET_OPS = {"in", "not_in"}
EMPTY_OPS = {"is_empty", "is_not_empty"}


def _cmp(col, op: str, val):
    return {
        "eq": col == val,
        "neq": col != val,
        "gt": col > val,
        "gte": col >= val,
        "lt": col < val,
        "lte": col <= val,
    }[op]


def _set_or_cmp(col, op, value, parse, ctx) -> ColumnElement:
    if op in EMPTY_OPS:
        return col.is_(None) if op == "is_empty" else col.is_not(None)
    if op in SET_OPS:
        items = _as_list(value)
        parsed = [parse(v, ctx) for v in items]
        expr = col.in_(parsed) if parsed else false()
        return expr if op == "in" else or_(col.is_(None), not_(expr)) if parsed else true()
    if op in ("eq", "neq"):
        v = parse(value, ctx)
        return col == v if op == "eq" else or_(col.is_(None), col != v)
    raise ValidationFailed(f"Operator {op!r} not supported here", code="invalid_filter")


def _as_list(value) -> list:
    if not isinstance(value, list):
        raise ValidationFailed("Expected a list value", code="invalid_filter")
    if len(value) > MAX_LIST:
        raise ValidationFailed("Too many values in filter", code="invalid_filter")
    return value


def f_simple_id(col):
    def build(op, value, ctx):
        return _set_or_cmp(col, op, value, _uuid, ctx)

    return build, SET_OPS | {"eq", "neq"} | EMPTY_OPS


def f_status_category():
    sub = lambda cats: select(IssueStatus.id).where(IssueStatus.category.in_(cats))  # noqa: E731

    def build(op, value, ctx):
        parse = _enum(StatusCategory)
        cats = [parse(v, ctx) for v in (_as_list(value) if op in SET_OPS else [value])]
        expr = Issue.status_id.in_(sub(cats))
        return expr if op in ("in", "eq") else not_(expr)

    return build, SET_OPS | {"eq", "neq"}


def f_type_kind():
    def build(op, value, ctx):
        parse = _enum(IssueKind)
        kinds = [parse(v, ctx) for v in (_as_list(value) if op in SET_OPS else [value])]
        expr = Issue.type_id.in_(select(IssueType.id).where(IssueType.kind.in_(kinds)))
        return expr if op in ("in", "eq") else not_(expr)

    return build, SET_OPS | {"eq", "neq"}


def f_priority():
    level = select(IssuePriority.level).where(IssuePriority.id == Issue.priority_id).scalar_subquery()

    def build(op, value, ctx):
        if op in SET_OPS:
            vals = [int(_number(v, ctx)) for v in _as_list(value)]
            return level.in_(vals) if op == "in" else not_(level.in_(vals))
        return _cmp(level, op, int(_number(value, ctx)))

    return build, SET_OPS | COMPARE


def f_label():
    def has(label_ids):
        return Issue.id.in_(select(IssueLabelLink.issue_id).where(IssueLabelLink.label_id.in_(label_ids)))

    def build(op, value, ctx):
        if op in EMPTY_OPS:
            expr = Issue.id.in_(select(IssueLabelLink.issue_id))
            return not_(expr) if op == "is_empty" else expr
        ids = [_uuid(v, ctx) for v in _as_list(value)]
        if op == "in":
            return has(ids)
        if op == "not_in":
            return not_(has(ids))
        # all: every label must be present
        return and_(*[has([i]) for i in ids]) if ids else true()

    return build, {"in", "not_in", "all"} | EMPTY_OPS


def f_sprint():
    def build(op, value, ctx):
        if op in EMPTY_OPS:
            return Issue.sprint_id.is_(None) if op == "is_empty" else Issue.sprint_id.is_not(None)
        if value == "active":
            expr = Issue.sprint_id.in_(select(Sprint.id).where(Sprint.state == SprintState.active))
        elif value == "open":
            expr = Issue.sprint_id.in_(select(Sprint.id).where(Sprint.state != SprintState.completed))
        else:
            expr = Issue.sprint_id == _uuid(value, ctx)
        return expr if op == "eq" else or_(Issue.sprint_id.is_(None), not_(expr))

    return build, {"eq", "neq"} | EMPTY_OPS


def f_date(col, *, is_datetime=False):
    def build(op, value, ctx):
        if op in EMPTY_OPS:
            return col.is_(None) if op == "is_empty" else col.is_not(None)
        d = _date(value, ctx)
        target = func.date(col) if is_datetime else col
        return _cmp(target, op, d)

    return build, COMPARE | EMPTY_OPS


def f_number(col):
    def build(op, value, ctx):
        if op in EMPTY_OPS:
            return col.is_(None) if op == "is_empty" else col.is_not(None)
        return _cmp(col, op, _number(value, ctx))

    return build, COMPARE | EMPTY_OPS


def f_text():
    def build(op, value, ctx):
        q = _text(value, ctx)
        if not q:
            return true()
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{escaped}%"
        return or_(
            Issue.search_vector.op("@@")(func.websearch_to_tsquery("english", q)),
            Issue.summary.ilike(like, escape="\\"),
            Issue.key.ilike(f"{escaped}%", escape="\\"),
        )

    return build, {"contains"}


def f_overdue():
    def build(op, value, ctx):
        flag = _bool(value, ctx)
        open_ = Issue.status_id.in_(select(IssueStatus.id).where(IssueStatus.category != StatusCategory.done))
        expr = and_(Issue.due_date.is_not(None), Issue.due_date < ctx.today, open_)
        return expr if flag else not_(expr)

    return build, {"eq"}


def f_bool(col):
    def build(op, value, ctx):
        return col == _bool(value, ctx)

    return build, {"eq"}


FIELDS: dict[str, tuple[Callable, set[str]]] = {
    "status": f_simple_id(Issue.status_id),
    "status_category": f_status_category(),
    "type": f_simple_id(Issue.type_id),
    "type_kind": f_type_kind(),
    "priority": f_priority(),
    "assignee": f_simple_id(Issue.assignee_id),
    "reporter": f_simple_id(Issue.reporter_id),
    "parent": f_simple_id(Issue.parent_id),
    "project": f_simple_id(Issue.project_id),
    "label": f_label(),
    "sprint": f_sprint(),
    "due_date": f_date(Issue.due_date),
    "start_date": f_date(Issue.start_date),
    "created_at": f_date(Issue.created_at, is_datetime=True),
    "updated_at": f_date(Issue.updated_at, is_datetime=True),
    "resolved_at": f_date(Issue.resolved_at, is_datetime=True),
    "story_points": f_number(Issue.story_points),
    "text": f_text(),
    "overdue": f_overdue(),
    "created_by_ai": f_bool(Issue.created_by_ai),
}


def compile_filter(node: dict | None, user_id: uuid.UUID, today: date | None = None) -> ColumnElement:
    if not node:
        return true()
    ctx = Ctx(user_id=user_id, today=today or datetime.now(UTC).date())
    counter = [0]

    def walk(n: Any, depth: int) -> ColumnElement:
        if not isinstance(n, dict):
            raise ValidationFailed("Filter nodes must be objects", code="invalid_filter")
        if depth > MAX_DEPTH:
            raise ValidationFailed("Filter is nested too deeply", code="invalid_filter")
        op = n.get("op")
        if op in ("and", "or"):
            children = n.get("conditions") or []
            if not isinstance(children, list):
                raise ValidationFailed("conditions must be a list", code="invalid_filter")
            parts = [walk(c, depth + 1) for c in children]
            if not parts:
                return true()
            return and_(*parts) if op == "and" else or_(*parts)
        counter[0] += 1
        if counter[0] > MAX_CONDITIONS:
            raise ValidationFailed("Too many filter conditions", code="invalid_filter")
        field = n.get("field")
        if field not in FIELDS:
            raise ValidationFailed(f"Unknown filter field {field!r}", code="invalid_filter")
        build, ops = FIELDS[field]
        if op not in ops:
            raise ValidationFailed(f"Operator {op!r} is not valid for {field}", code="invalid_filter")
        return build(op, n.get("value"), ctx)

    return walk(node, 1)


# ----------------------------------------------------------------------------- sorting

_priority_level = select(IssuePriority.level).where(IssuePriority.id == Issue.priority_id).scalar_subquery()
_status_pos = select(IssueStatus.position).where(IssueStatus.id == Issue.status_id).scalar_subquery()

SORTS = {
    "rank": Issue.rank,
    "created_at": Issue.created_at,
    "updated_at": Issue.updated_at,
    "due_date": Issue.due_date,
    "priority": _priority_level,
    "status": _status_pos,
    "key": Issue.number,
    "story_points": Issue.story_points,
    "summary": Issue.summary,
}


def compile_sort(sort: list[dict] | None) -> list[UnaryExpression]:
    if not sort:
        return [Issue.rank.asc()]
    if not isinstance(sort, list) or len(sort) > 3:
        raise ValidationFailed("Sort must be a list of up to 3 keys", code="invalid_sort")
    out = []
    for s in sort:
        field = s.get("field") if isinstance(s, dict) else None
        if field not in SORTS:
            raise ValidationFailed(f"Cannot sort by {field!r}", code="invalid_sort")
        col = SORTS[field]
        desc = s.get("direction", "asc") == "desc"
        out.append(col.desc().nulls_last() if desc else col.asc().nulls_last())
    out.append(Issue.number.asc())  # deterministic tie-breaker
    return out
