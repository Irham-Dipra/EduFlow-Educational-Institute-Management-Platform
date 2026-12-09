"""
In-memory stand-in for the Supabase client, used only by the public demo (DEMO_MODE=1).

It answers the same PostgREST-style queries the repositories send (select with nested
embeds and !inner, eq/neq/in_/gte/lte/gt/lt/ilike/or_, order, range, limit, single,
count="exact", insert/update/upsert/delete) from tables held in memory. The tables are
filled with made-up sample data by app.demo.seed and reset whenever the server restarts.
"""
import copy
import re
import threading
import uuid
from datetime import datetime, timezone

# table -> (primary key, columns)
SCHEMA = {
    "batch": ("batch_id", ["batch_id", "batch_name"]),
    "program": ("program_id", ["program_id", "program_name", "monthly_fee", "start_date", "end_date",
                               "is_active", "routine", "batch_id"]),
    "student": ("student_id", ["student_id", "student_code", "name", "class", "batch_id", "fathers_name",
                               "school", "contact", "is_active", "created_at"]),
    "enrollment": ("enrollment_id", ["enrollment_id", "student_id", "program_id", "enrollment_date", "roll_no",
                                     "status", "current_agreed_fee"]),
    "enrollment_fee_history": ("history_id", ["history_id", "enrollment_id", "fee_amount", "effective_month",
                                              "effective_year"]),
    "payment": ("payment_id", ["payment_id", "enrollment_id", "paid_amount", "status", "payment_date", "month",
                               "year", "transaction_group_id", "payment_method", "remarks", "created_at"]),
    "exam": ("exam_id", ["exam_id", "exam_name", "exam_date", "exam_type", "subject", "total_marks",
                         "question_link", "solution_link"]),
    "program_exam": ("program_exam_id", ["program_exam_id", "program_id", "exam_id"]),
    "student_individual_result": ("result_id", ["result_id", "student_id", "exam_id", "written_marks",
                                                "mcq_marks", "total_score"]),
    "attendance": ("attendance_id", ["attendance_id", "enrollment_id", "date", "status"]),
    "room": ("room_id", ["room_id", "room_name", "capacity"]),
    "schedule_window": ("window_id", ["window_id", "room_id", "day_of_week", "start_time", "end_time",
                                      "window_name"]),
    "program_schedule": ("program_schedule_id", ["program_schedule_id", "program_id", "window_id"]),
    "teacher": ("teacher_id", ["teacher_id", "name", "subject", "contact"]),
    "teacher_program_enrollment": ("tpe_id", ["tpe_id", "teacher_id", "program_id"]),
}

DEFAULTS = {
    "student": {"is_active": True},
    "program": {"is_active": True},
    "enrollment": {"status": "Active"},
    "payment": {"status": "Paid", "payment_method": "Cash"},
    "exam": {"exam_type": "Weekly"},
}


class Response:
    def __init__(self, data, count=None):
        self.data = data
        self.count = count


def _now():
    return datetime.now(timezone.utc).isoformat()


# ---------- select parsing ----------

def _split_top(s):
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _parse_select(s):
    """'*, a(b, c!inner(d))' -> {'cols': ['*'], 'embeds': [(name, inner, subselect)]}"""
    cols, embeds = [], []
    for item in _split_top(s or "*"):
        m = re.match(r"^([a-z_]+)(!inner)?\((.*)\)$", item, re.S)
        if m:
            embeds.append((m.group(1), bool(m.group(2)), _parse_select(m.group(3))))
        else:
            cols.append(item)
    return {"cols": cols, "embeds": embeds}


# ---------- value comparison ----------

def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _eq(a, b):
    if a == b:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, bool) or isinstance(b, bool):
        return str(a).lower() == str(b).lower()
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return na == nb
    return str(a) == str(b)


def _cmp(a, b):
    """-1/0/1, or None if a is NULL."""
    if a is None:
        return None
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return (na > nb) - (na < nb)
    sa, sb = str(a), str(b)
    return (sa > sb) - (sa < sb)


def _ilike(value, pattern):
    if value is None:
        return False
    rx = "^" + "".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in str(pattern)) + "$"
    return re.match(rx, str(value), re.I | re.S) is not None


OPS = {
    "eq": lambda a, b: _eq(a, b),
    "neq": lambda a, b: a is not None and not _eq(a, b),
    "gt": lambda a, b: _cmp(a, b) == 1,
    "gte": lambda a, b: _cmp(a, b) in (0, 1),
    "lt": lambda a, b: _cmp(a, b) == -1,
    "lte": lambda a, b: _cmp(a, b) in (-1, 0),
    "in": lambda a, b: any(_eq(a, x) for x in b),
    "ilike": lambda a, b: _ilike(a, b),
    "like": lambda a, b: _ilike(a, b),
    "is": lambda a, b: (a is None) if b in (None, "null") else (a == b),
}


class FakeDB:
    def __init__(self):
        self.tables = {t: [] for t in SCHEMA}
        self.next_id = {t: 1 for t in SCHEMA}
        self.lock = threading.RLock()

    # ----- rows -----
    def prepare(self, table, row):
        pk, cols = SCHEMA[table]
        full = {c: None for c in cols}
        full.update(DEFAULTS.get(table, {}))
        full.update(row)
        if full.get(pk) is None:
            if table == "enrollment_fee_history":
                full[pk] = str(uuid.uuid4())
            else:
                full[pk] = self.next_id[table]
        if isinstance(full[pk], int):
            self.next_id[table] = max(self.next_id[table], full[pk] + 1)
        if "created_at" in cols and not full.get("created_at"):
            full["created_at"] = _now()
        if table == "student" and not full.get("student_code"):
            full["student_code"] = f"STU-{full[pk]:04d}"
        self.derive(table, full)
        return full

    @staticmethod
    def derive(table, row):
        if table == "student_individual_result":
            w, m = row.get("written_marks"), row.get("mcq_marks")
            row["total_score"] = (w or 0) + (m or 0)

    def insert_rows(self, table, rows):
        out = []
        for r in rows:
            full = self.prepare(table, r)
            self.tables[table].append(full)
            out.append(full)
        return out

    # ----- embedding -----
    def embed(self, parent_table, parent_row, child):
        if child not in SCHEMA:
            raise Exception(f'Could not find a relationship between "{parent_table}" and "{child}"')
        child_pk = SCHEMA[child][0]
        parent_pk, parent_cols = SCHEMA[parent_table]
        if child_pk in parent_cols:  # many-to-one: parent holds the child's key
            key = parent_row.get(child_pk)
            for r in self.tables[child]:
                if _eq(r[child_pk], key):
                    return "one", r
            return "one", None
        if parent_pk in SCHEMA[child][1]:  # one-to-many: child holds the parent's key
            key = parent_row.get(parent_pk)
            return "many", [r for r in self.tables[child] if _eq(r.get(parent_pk), key)]
        raise Exception(f'Could not find a relationship between "{parent_table}" and "{child}"')


DB = FakeDB()


class Query:
    def __init__(self, db, table):
        if table not in SCHEMA:
            raise Exception(f'relation "public.{table}" does not exist')
        self.db, self.table = db, table
        self.action, self.payload = "select", None
        self.sel = _parse_select("*")
        self.filters, self.or_groups, self.orders = [], [], []
        self.rng, self.lim = None, None
        self.single_mode, self.count_mode, self.head = None, None, False
        self.on_conflict = None

    # ----- builders -----
    def select(self, columns="*", count=None, head=False):
        self.sel = _parse_select(columns)
        self.count_mode, self.head = count, head
        return self

    def insert(self, data, **_):
        self.action, self.payload = "insert", data
        return self

    def upsert(self, data, on_conflict=None, **_):
        self.action, self.payload, self.on_conflict = "upsert", data, on_conflict
        return self

    def update(self, data, **_):
        self.action, self.payload = "update", data
        return self

    def delete(self, **_):
        self.action = "delete"
        return self

    def _f(self, col, op, val):
        self.filters.append((col, op, val))
        return self

    def eq(self, c, v): return self._f(c, "eq", v)
    def neq(self, c, v): return self._f(c, "neq", v)
    def gt(self, c, v): return self._f(c, "gt", v)
    def gte(self, c, v): return self._f(c, "gte", v)
    def lt(self, c, v): return self._f(c, "lt", v)
    def lte(self, c, v): return self._f(c, "lte", v)
    def in_(self, c, v): return self._f(c, "in", list(v))
    def ilike(self, c, v): return self._f(c, "ilike", v)
    def like(self, c, v): return self._f(c, "like", v)
    def is_(self, c, v): return self._f(c, "is", v)

    def or_(self, expr, **_):
        group = []
        for part in _split_top(expr):
            col, op, val = part.split(".", 2)
            group.append((col, op, val))
        self.or_groups.append(group)
        return self

    def order(self, col, desc=False, **_):
        self.orders.append((col, desc))
        return self

    def range(self, start, end):
        self.rng = (start, end)
        return self

    def limit(self, n, **_):
        self.lim = n
        return self

    def single(self):
        self.single_mode = "single"
        return self

    def maybe_single(self):
        self.single_mode = "maybe"
        return self

    # ----- execution -----
    def _top_filters(self):
        return [f for f in self.filters if "." not in f[0]]

    def _match(self, row):
        for col, op, val in self._top_filters():
            if not OPS[op](row.get(col), val):
                return False
        for group in self.or_groups:
            if not any(OPS[op](row.get(col), val) for col, op, val in group):
                return False
        return True

    def _build(self, table, row, sel, path, nested):
        """Copy of row with the embeds of sel attached; None if an !inner embed is empty."""
        out = dict(row)
        for name, inner, sub in sel["embeds"]:
            kind, found = self.db.embed(table, row, name)
            p = f"{path}{name}"
            fs = [(c[len(p) + 1:], op, v) for c, op, v in nested if c.startswith(p + ".")]
            own = [(c, op, v) for c, op, v in fs if "." not in c]
            if kind == "one":
                val = None
                if found is not None and all(OPS[op](found.get(c), v) for c, op, v in own):
                    val = self._build(name, found, sub, p + ".", nested)
                if val is None and (inner or own):
                    if inner:
                        return None
                out[name] = val
            else:
                items = []
                for r in found:
                    if all(OPS[op](r.get(c), v) for c, op, v in own):
                        b = self._build(name, r, sub, p + ".", nested)
                        if b is not None:
                            items.append(b)
                if inner and not items:
                    return None
                out[name] = items
        return out

    def _project(self, table, row, sel):
        cols = SCHEMA[table][1]
        keep = set()
        for c in sel["cols"]:
            keep.update(cols if c == "*" else [c])
        out = {k: copy.deepcopy(row[k]) for k in row if k in keep and k in cols}
        for name, _, sub in sel["embeds"]:
            v = row.get(name)
            if isinstance(v, list):
                out[name] = [self._project(name, x, sub) for x in v]
            elif v is not None:
                out[name] = self._project(name, v, sub)
            else:
                out[name] = None
        return out

    def _sort(self, rows):
        for col, desc in reversed(self.orders):
            nulls = [r for r in rows if r.get(col) is None]
            vals = [r for r in rows if r.get(col) is not None]
            n = all(_num(r[col]) is not None for r in vals)
            vals.sort(key=lambda r: _num(r[col]) if n else str(r[col]), reverse=desc)
            rows = (nulls + vals) if desc else (vals + nulls)
        return rows

    def _select_rows(self):
        nested = [f for f in self.filters if "." in f[0]]
        rows = []
        for r in self.db.tables[self.table]:
            if not self._match(r):
                continue
            b = self._build(self.table, r, self.sel, "", nested)
            if b is not None:
                rows.append(b)
        rows = self._sort(rows)
        count = len(rows) if self.count_mode else None
        if self.rng:
            rows = rows[self.rng[0]:self.rng[1] + 1]
        if self.lim is not None:
            rows = rows[:self.lim]
        rows = [self._project(self.table, r, self.sel) for r in rows]
        return rows, count

    def execute(self):
        with self.db.lock:
            data, count = self._run()
        if self.single_mode:
            if len(data) == 1:
                data = data[0]
            elif self.single_mode == "maybe" and not data:
                data = None
            else:
                raise Exception("JSON object requested, multiple (or no) rows returned")
        return Response(data, count)

    def _run(self):
        t = self.db.tables[self.table]
        if self.action == "select":
            rows, count = self._select_rows()
            return ([] if self.head else rows), count
        if self.action == "insert":
            rows = self.payload if isinstance(self.payload, list) else [self.payload]
            return copy.deepcopy(self.db.insert_rows(self.table, rows)), None
        if self.action == "update":
            out = []
            for r in t:
                if self._match(r):
                    r.update({k: v for k, v in self.payload.items() if k in SCHEMA[self.table][1]})
                    self.db.derive(self.table, r)
                    out.append(copy.deepcopy(r))
            return out, None
        if self.action == "delete":
            gone = [r for r in t if self._match(r)]
            self.db.tables[self.table] = [r for r in t if not self._match(r)]
            return copy.deepcopy(gone), None
        if self.action == "upsert":
            rows = self.payload if isinstance(self.payload, list) else [self.payload]
            keys = [k.strip() for k in (self.on_conflict or SCHEMA[self.table][0]).split(",")]
            out = []
            for new in rows:
                hit = None
                if all(new.get(k) is not None for k in keys):
                    hit = next((r for r in t if all(_eq(r.get(k), new[k]) for k in keys)), None)
                if hit:
                    hit.update(new)
                    self.db.derive(self.table, hit)
                    out.append(copy.deepcopy(hit))
                else:
                    out.extend(copy.deepcopy(self.db.insert_rows(self.table, [new])))
            return out, None
        raise Exception(f"unsupported action {self.action}")


class ViewQuery:
    """master_schedule_view: each time slot with its room name, programs and student count."""
    def __init__(self, db):
        self.db = db

    def select(self, *_, **__):
        return self

    def execute(self):
        with self.db.lock:
            t = self.db.tables
            rooms = {r["room_id"]: r for r in t["room"]}
            progs = {p["program_id"]: p for p in t["program"]}
            rows = []
            for w in t["schedule_window"]:
                pids = [l["program_id"] for l in t["program_schedule"] if l["window_id"] == w["window_id"]]
                students = {e["student_id"] for e in t["enrollment"]
                            if e["program_id"] in pids and e["status"] == "Active"}
                row = copy.deepcopy(w)
                row["room_name"] = rooms.get(w["room_id"], {}).get("room_name")
                row["programs"] = [{"program_id": pid, "program_name": progs[pid]["program_name"]}
                                   for pid in pids if pid in progs]
                row["student_count"] = len(students)
                rows.append(row)
        return Response(rows)


class FakeClient:
    def __init__(self, db):
        self.db = db

    def table(self, name):
        if name == "master_schedule_view":
            return ViewQuery(self.db)
        return Query(self.db, name)

    from_ = table


def create_demo_client():
    from app.demo.seed import seed
    seed(DB)
    return FakeClient(DB)
