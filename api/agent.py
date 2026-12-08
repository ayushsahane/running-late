"""
"Ask the data": plain-English questions -> SQL -> answer + chart.

  question --(Gemini)--> one DuckDB SELECT over the approved summary tables
           --(guard)---> checked: one statement, SELECT only, approved tables only
           --(run)-----> on the in-memory serving cache (5 s timeout, 200 rows max)
           --(Gemini)--> a short answer written from the actual rows

Safety: the model never sees or reaches the warehouse, raw data, files or the network.
The serving cache has external access switched off, the guard rejects anything but a
single SELECT over the tables below, and results are capped. If the SQL fails, the model
gets one retry with the error message.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from datetime import date, datetime
from decimal import Decimal

import duckdb

log = logging.getLogger("agent")

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_ROWS = 200
TIMEOUT_S = 5.0
DAILY_LIMIT = int(os.getenv("ASK_DAILY_LIMIT", "400"))      # questions per day, all users together

# What the model may query, with the meaning of every column it needs.
TABLES: dict[str, str] = {
    "mart_city_summary": "One row per city and mode (mode='all' = every mode together), last 7 days.",
    "mart_city_daily": "Per city, mode and service_date (full history). mode='all' is NOT present: sum or filter modes.",
    "mart_city_hourly": "Per city, mode, day_type and local_hour, last 28 days.",
    "mart_route_league": "One row per route, last 7 days. is_ranked = has 30+ observed arrivals; city_rank 1 = most punctual.",
    "mart_route_daily": "Per route per service_date, last 35 days. trips_reported_cancelled = trips the feed said were cancelled.",
    "mart_route_patterns": "Per route by day_type and local_hour, last 28 days.",
    "mart_stop_patterns": "Adelaide only. Per route at each stop by day_type and local_hour, last 28 days.",
    "mart_feed_health": "One row per live feed: status ok/degraded/down, success rate and latency over 24 h.",
    "mart_data_quality": "Per feed per service_date, last 14 days: how much data arrived and how well it matched timetables.",
}
GLOSSARY = """
Metric columns (wherever they appear):
  events            number of observed arrivals at stops (the sample size)
  on_time_pct       % of arrivals between 1 min early and 5 min late (0-100)
  late_pct          % arriving 5+ min late;  early_pct: % more than 1 min early
  median_delay_min  typical delay in minutes (negative = early)
  p90_delay_min     90th percentile delay ("a bad day"), minutes
  avg_delay_min     mean delay, minutes
Values: city in ('adelaide','sydney','melbourne') lower case. mode in ('bus','train','metro','tram','ferry','other')
  plus 'all' in mart_city_summary only. day_type in ('weekday','saturday','sunday'). local_hour 0-23 local time.
  route_name is the short public name (e.g. 'G10', 'T1', '96'); route_long_name is the full name.
Times are each city's local time. Today is {today}.
"""

SQL_PROMPT = """You turn questions about public transport punctuality in Adelaide, Sydney and Melbourne
into ONE DuckDB SQL query.

Tables (only these exist):
{schema}
{glossary}
Rules:
- One SELECT (WITH is fine). Never modify data. Use only the tables and columns above.
- Prefer ranked routes (is_ranked) when ranking routes. Round percentages to 1 decimal.
- Return at most 25 rows unless the question needs more; always ORDER BY something meaningful.
- Give columns readable snake_case names.
- If the question cannot be answered from these tables (e.g. weather, fares, future predictions,
  other cities), set "sql" to null and explain why in "reason", in one short sentence.
- If the question is about getting from one place or stop to another (which bus to catch, how to
  get somewhere), set "sql" to null and set "reason" to: "For trips between two Adelaide stops,
  use the Journey page: it compares the timetable with how late each bus really runs."
- chart: pick "bar" for comparing categories, "line" for a trend over dates or hours, "none" for a
  single number or a list of text. x and y must be column names from your SELECT.

Question: {question}
{retry}"""

ANSWER_PROMPT = """Question: {question}

SQL that was run:
{sql}

Result ({n} rows{more}):
{rows}

Write the answer in 1-3 plain sentences for a commuter, using only numbers that appear in the
result. Say "on time" for on_time_pct. If the result is empty: when the question asks whether
something exists or is happening (e.g. "are any feeds down?"), an empty result means "no", so say
that plainly; otherwise say nothing matched. Do not speculate. Do not mention SQL, tables or columns."""

SQL_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "sql": {"type": "STRING", "nullable": True},
        "reason": {"type": "STRING"},
        "chart": {"type": "OBJECT", "properties": {
            "type": {"type": "STRING", "enum": ["bar", "line", "none"]},
            "x": {"type": "STRING", "nullable": True},
            "y": {"type": "ARRAY", "items": {"type": "STRING"}},
            "title": {"type": "STRING"}}, "required": ["type"]},
    },
    "required": ["sql", "chart"],
}

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|create|drop|alter|attach|detach|copy|pragma|set|reset|install|load|"
    r"export|import|call|checkpoint|vacuum|grant|truncate|use)\b|read_\w+\s*\(|glob\s*\(|"
    r"\b(duckdb_\w+|pg_\w+|information_schema|sqlite_\w+)\b|getenv\s*\(", re.I)
_FILE_LITERAL = re.compile(r"'[^']*(https?:|s3:|gs:|\.csv|\.parquet|\.json|\.duckdb)", re.I)
_FROM_IN_FUNC = re.compile(r"\b(extract|trim|substring|overlay|position)\s*\([^()]*\)", re.I)


class AgentError(Exception):
    """A problem worth showing the user as-is."""


# ---- the guard -----------------------------------------------------------------------
def check_sql(sql: str, con: duckdb.DuckDBPyConnection) -> str:
    """Raise AgentError unless sql is a single read-only SELECT over approved tables."""
    sql = sql.strip().rstrip(";").strip()
    if not sql:
        raise AgentError("Empty query.")
    try:
        statements = con.extract_statements(sql)
    except duckdb.Error as exc:
        raise AgentError(f"Not valid SQL: {exc}") from None
    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
        raise AgentError("Only a single SELECT query is allowed.")
    stripped = re.sub(r"'(?:[^']|'')*'", "''", sql)              # ignore words inside string literals
    if _FORBIDDEN.search(stripped) or _FILE_LITERAL.search(sql):
        raise AgentError("The query uses something that isn't allowed.")
    stripped = _FROM_IN_FUNC.sub("f()", stripped)               # extract(hour from x) isn't a table
    # every table-like name after FROM/JOIN must be approved or a CTE defined in the query
    ctes = {m.lower() for m in re.findall(r"(?:with|,)\s*(\w+)\s+as\s*\(", stripped, re.I)}
    for name in re.findall(r"\b(?:from|join)\s+([\w\.\"]+)", stripped, re.I):
        clean = name.strip('"').lower()
        if clean.startswith("("):
            continue
        if clean not in TABLES and clean not in ctes:
            raise AgentError(f"Unknown table '{name}'.")
    return sql


def run_sql(sql: str, con: duckdb.DuckDBPyConnection) -> tuple[list[str], list[list]]:
    """Run a checked query with a row cap and a timeout."""
    timer = threading.Timer(TIMEOUT_S, con.interrupt)
    timer.start()
    try:
        res = con.execute(f"select * from ({sql}) as answer limit {MAX_ROWS + 1}")
        cols = [d[0] for d in res.description]
        rows = [[_jsonable(v) for v in r] for r in res.fetchall()]
    except duckdb.InterruptException:
        raise AgentError("The query took too long.") from None
    except duckdb.Error as exc:
        raise AgentError(f"{type(exc).__name__}: {str(exc).splitlines()[0][:300]}") from None
    finally:
        timer.cancel()
    return cols, rows


def _jsonable(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


# ---- Gemini ----------------------------------------------------------------------------
def _gemini(prompt: str, schema: dict | None = None, model: str | None = None, temperature: float = 0.0) -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise AgentError("The AI isn't configured on this server (GEMINI_API_KEY is missing).")
    config: dict = {"temperature": temperature}
    if schema:
        config |= {"responseMimeType": "application/json", "responseSchema": schema}
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                       "generationConfig": config}).encode()
    req = urllib.request.Request(API_URL.format(model=model or MODEL), data=body, method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 503) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            if exc.code == 429:
                raise AgentError("The AI is busy right now (rate limit). Try again in a minute.") from None
            log.warning("gemini HTTP %s: %s", exc.code, exc.read()[:300])
            raise AgentError(f"The AI service returned an error ({exc.code}).") from None
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError) as exc:
            if attempt < 2:
                time.sleep(1)
                continue
            raise AgentError(f"Couldn't reach the AI service ({type(exc).__name__}).") from None
    raise AgentError("Couldn't reach the AI service.")


def schema_text(con: duckdb.DuckDBPyConnection) -> str:
    lines = []
    for table, about in TABLES.items():
        try:
            cols = con.execute(f"describe {table}").fetchall()
        except duckdb.Error:
            continue
        lines.append(f"{table}: {about}\n  columns: " + ", ".join(f"{c[0]} {c[1].lower()}" for c in cols))
    return "\n".join(lines)


# ---- the agent ---------------------------------------------------------------------------
class Agent:
    def __init__(self, store, llm=_gemini):
        self.store = store
        self.llm = llm
        self._cache: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._day, self._count = date.today(), 0
        self._lock = threading.Lock()

    def _budget(self) -> None:
        with self._lock:
            if date.today() != self._day:
                self._day, self._count = date.today(), 0
            if self._count >= DAILY_LIMIT:
                raise AgentError("Today's question limit has been reached. Please come back tomorrow.")
            self._count += 1

    def generate_sql(self, question: str, con) -> dict:
        retry = ""
        last_error = None
        for _ in range(2):
            raw = self.llm(SQL_PROMPT.format(schema=schema_text(con), glossary=GLOSSARY.format(today=date.today()),
                                             question=question, retry=retry), SQL_SCHEMA)
            try:
                plan = json.loads(raw)
            except json.JSONDecodeError:
                last_error = "Your reply was not valid JSON."
                retry = f"\nPrevious attempt failed: {last_error} Reply with the JSON object only."
                continue
            if not plan.get("sql"):
                return plan
            try:
                plan["sql"] = check_sql(plan["sql"], con)
                plan["columns"], plan["rows"] = run_sql(plan["sql"], con)
                return plan
            except AgentError as exc:
                last_error = str(exc)
                retry = (f"\nYour previous query was:\n{plan['sql']}\nIt failed with: {last_error}\n"
                         "Write a corrected query.")
        raise AgentError(f"Couldn't build a working query for that question ({last_error}). Try rephrasing it.")

    def ask(self, question: str) -> dict:
        question = " ".join(question.split())[:300]
        if len(question) < 4:
            raise AgentError("Ask a longer question.")
        key = question.lower()
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 1800:
            return hit[1] | {"cached": True}
        self._budget()

        started = time.monotonic()
        con = self.store.cursor()
        try:
            plan = self.generate_sql(question, con)
        finally:
            con.close()
        if not plan.get("sql"):
            result = {"question": question, "answer": plan.get("reason") or
                      "That question can't be answered from this data.", "sql": None,
                      "columns": [], "rows": [], "chart": {"type": "none"}, "truncated": False}
        else:
            rows, truncated = plan["rows"][:MAX_ROWS], len(plan["rows"]) > MAX_ROWS
            shown = rows[:50]
            answer = self.llm(ANSWER_PROMPT.format(
                question=question, sql=plan["sql"], n=len(rows), more=", first 50 shown" if len(rows) > 50 else "",
                rows=json.dumps([dict(zip(plan["columns"], r)) for r in shown], default=str)), None).strip()
            chart = _valid_chart(plan.get("chart") or {}, plan["columns"], rows)
            result = {"question": question, "answer": answer, "sql": plan["sql"], "columns": plan["columns"],
                      "rows": rows, "chart": chart, "truncated": truncated}
        result["elapsed_s"] = round(time.monotonic() - started, 2)
        result["model"] = MODEL
        self._cache[key] = (time.time(), result)
        while len(self._cache) > 200:
            self._cache.popitem(last=False)
        return result


def _valid_chart(chart: dict, columns: list[str], rows: list[list]) -> dict:
    """Keep the model's chart only if it points at real, numeric columns."""
    kind = chart.get("type", "none")
    x, ys = chart.get("x"), [y for y in (chart.get("y") or []) if y in columns]
    if kind not in ("bar", "line") or x not in columns or not ys or len(rows) < 2:
        return {"type": "none"}
    idx = [columns.index(y) for y in ys]
    ys = [y for y, i in zip(ys, idx) if all(r[i] is None or isinstance(r[i], (int, float)) for r in rows)]
    if not ys:
        return {"type": "none"}
    return {"type": kind, "x": x, "y": ys[:3], "title": chart.get("title") or ""}
