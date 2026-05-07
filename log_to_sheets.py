import json
import os
import threading
from datetime import date

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
_write_lock = threading.Lock()
_COLUMNS = [
    "date", "llm", "prompt_id", "prompt", "country", "topic",
    "response_text", "brands_mentioned", "warmy_mentioned", "warmy_position",
]


def _service():
    creds = Credentials.from_service_account_info(
        json.loads(os.environ["GOOGLE_SHEETS_CREDENTIALS_JSON"]),
        scopes=_SCOPES,
    )
    return build("sheets", "v4", credentials=creds)


def _ensure_header(svc, sheet_id):
    existing = svc.spreadsheets().values().get(
        spreadsheetId=sheet_id, range="Logs!A1:J1"
    ).execute().get("values")
    if not existing:
        svc.spreadsheets().values().update(
            spreadsheetId=sheet_id,
            range="Logs!A1",
            valueInputOption="RAW",
            body={"values": [_COLUMNS]},
        ).execute()


def fetch_done_today():
    """Returns set of (prompt_id, llm) already logged today."""
    svc = _service()
    result = svc.spreadsheets().values().get(
        spreadsheetId=os.environ["GOOGLE_SHEETS_ID"],
        range="Logs",
    ).execute()
    values = result.get("values", [])
    if len(values) < 2:
        return set()
    headers = values[0]
    today_str = date.today().isoformat()
    try:
        date_idx = headers.index("date")
        llm_idx = headers.index("llm")
        pid_idx = headers.index("prompt_id")
    except ValueError:
        return set()
    done = set()
    for row in values[1:]:
        if len(row) > max(date_idx, llm_idx, pid_idx) and row[date_idx] == today_str:
            done.add((row[pid_idx], row[llm_idx]))
    return done


def append_single_result(result):
    row = [
        date.today().isoformat(),
        result["llm"],
        result["prompt_id"],
        result["prompt"],
        result["country"],
        result["topic"],
        result["response_text"],
        result["brands_mentioned"],
        str(result["warmy_mentioned"]),
        str(result["warmy_position"]) if result["warmy_position"] is not None else "",
    ]
    with _write_lock:
        svc = _service()
        svc.spreadsheets().values().append(
            spreadsheetId=os.environ["GOOGLE_SHEETS_ID"],
            range="Logs!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [row]},
        ).execute()


def append_results(results):
    svc = _service()
    sheet_id = os.environ["GOOGLE_SHEETS_ID"]
    _ensure_header(svc, sheet_id)
    today = date.today().isoformat()
    rows = [
        [
            today,
            r["llm"],
            r["prompt_id"],
            r["prompt"],
            r["country"],
            r["topic"],
            r["response_text"],
            r["brands_mentioned"],
            str(r["warmy_mentioned"]),
            str(r["warmy_position"]) if r["warmy_position"] is not None else "",
        ]
        for r in results
    ]
    svc.spreadsheets().values().append(
        spreadsheetId=sheet_id,
        range="Logs!A1",
        valueInputOption="RAW",
        insertDataOption="INSERT_ROWS",
        body={"values": rows},
    ).execute()
