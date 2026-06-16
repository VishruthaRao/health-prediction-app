from __future__ import annotations

import json
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "patients.db"
STATIC_DIR = BASE_DIR / "static"
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                date_of_birth TEXT NOT NULL,
                email TEXT NOT NULL,
                glucose REAL NOT NULL,
                haemoglobin REAL NOT NULL,
                cholesterol REAL NOT NULL,
                remarks TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "date_of_birth": row["date_of_birth"],
        "email": row["email"],
        "glucose": row["glucose"],
        "haemoglobin": row["haemoglobin"],
        "cholesterol": row["cholesterol"],
        "remarks": row["remarks"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def parse_payload(raw_body: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("Request body must be valid JSON.") from exc
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")
    return payload


def validate_patient(payload: dict[str, Any]) -> dict[str, Any]:
    errors: dict[str, str] = {}

    full_name = str(payload.get("full_name", "")).strip()
    email = str(payload.get("email", "")).strip()
    dob_value = str(payload.get("date_of_birth", "")).strip()

    if len(full_name) < 2:
        errors["full_name"] = "Full name must contain at least 2 characters."

    if not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."

    try:
        dob = datetime.strptime(dob_value, "%Y-%m-%d").date()
        if dob > date.today():
            errors["date_of_birth"] = "Date of birth cannot be in the future."
    except ValueError:
        errors["date_of_birth"] = "Date of birth must use YYYY-MM-DD format."

    numeric_values: dict[str, float] = {}
    for field in ("glucose", "haemoglobin", "cholesterol"):
        try:
            value = float(payload.get(field, ""))
            if value <= 0:
                errors[field] = "Value must be greater than zero."
            else:
                numeric_values[field] = round(value, 2)
        except (TypeError, ValueError):
            errors[field] = "Value must be numeric."

    if errors:
        raise ValueError(json.dumps(errors))

    return {
        "full_name": full_name,
        "date_of_birth": dob_value,
        "email": email,
        "glucose": numeric_values["glucose"],
        "haemoglobin": numeric_values["haemoglobin"],
        "cholesterol": numeric_values["cholesterol"],
    }


def fetch_openfda_signal(condition: str) -> str:
    query = urllib.parse.urlencode(
        {
            "search": f'patient.reaction.reactionmeddrapt:"{condition}"',
            "limit": "1",
        }
    )
    url = f"https://api.fda.gov/drug/event.json?{query}"
    request = urllib.request.Request(url, headers={"User-Agent": "health-prediction-demo/1.0"})

    with urllib.request.urlopen(request, timeout=4) as response:
        data = json.loads(response.read().decode("utf-8"))
    count = data.get("meta", {}).get("results", {}).get("total")
    if isinstance(count, int):
        return f"OpenFDA signal count for {condition}: {count:,}."
    return "OpenFDA signal checked."


def build_prediction(patient: dict[str, Any]) -> str:
    glucose = patient["glucose"]
    haemoglobin = patient["haemoglobin"]
    cholesterol = patient["cholesterol"]

    risks: list[str] = []
    if glucose >= 126:
        risks.append("high diabetes risk")
    elif glucose >= 100:
        risks.append("possible prediabetes risk")

    if cholesterol >= 240:
        risks.append("high cardiovascular risk")
    elif cholesterol >= 200:
        risks.append("borderline cholesterol risk")

    if haemoglobin < 12:
        risks.append("possible anaemia risk")
    elif haemoglobin > 17.5:
        risks.append("possible elevated haemoglobin risk")

    top_condition = "diabetes" if glucose >= 100 else "hypercholesterolaemia" if cholesterol >= 200 else "anaemia"
    try:
        api_note = fetch_openfda_signal(top_condition)
    except (TimeoutError, urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError):
        api_note = "External OpenFDA health API unavailable; local model used."

    if not risks:
        return f"No major risk flagged from supplied values. {api_note}"

    return f"Prediction: {', '.join(risks)}. {api_note}"


class PatientHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def send_json(self, status: int, payload: dict[str, Any] | list[dict[str, Any]]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        return parse_payload(self.rfile.read(content_length))

    def do_GET(self) -> None:
        if self.path == "/api/patients":
            with get_connection() as connection:
                rows = connection.execute("SELECT * FROM patients ORDER BY updated_at DESC, id DESC").fetchall()
            self.send_json(200, [row_to_dict(row) for row in rows])
            return

        super().do_GET()

    def do_POST(self) -> None:
        if self.path != "/api/patients":
            self.send_error(404)
            return

        try:
            patient = validate_patient(self.read_json())
            patient["remarks"] = build_prediction(patient)
        except ValueError as exc:
            message = str(exc)
            try:
                self.send_json(400, {"errors": json.loads(message)})
            except json.JSONDecodeError:
                self.send_json(400, {"error": message})
            return

        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO patients
                    (full_name, date_of_birth, email, glucose, haemoglobin, cholesterol, remarks)
                VALUES
                    (:full_name, :date_of_birth, :email, :glucose, :haemoglobin, :cholesterol, :remarks)
                """,
                patient,
            )
            row = connection.execute("SELECT * FROM patients WHERE id = ?", (cursor.lastrowid,)).fetchone()
        self.send_json(201, row_to_dict(row))

    def do_PUT(self) -> None:
        patient_id = self.extract_patient_id()
        if patient_id is None:
            self.send_error(404)
            return

        try:
            patient = validate_patient(self.read_json())
            patient["remarks"] = build_prediction(patient)
        except ValueError as exc:
            message = str(exc)
            try:
                self.send_json(400, {"errors": json.loads(message)})
            except json.JSONDecodeError:
                self.send_json(400, {"error": message})
            return

        with get_connection() as connection:
            existing = connection.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone()
            if existing is None:
                self.send_json(404, {"error": "Patient record not found."})
                return
            connection.execute(
                """
                UPDATE patients
                SET full_name = :full_name,
                    date_of_birth = :date_of_birth,
                    email = :email,
                    glucose = :glucose,
                    haemoglobin = :haemoglobin,
                    cholesterol = :cholesterol,
                    remarks = :remarks,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = :id
                """,
                {**patient, "id": patient_id},
            )
            row = connection.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        self.send_json(200, row_to_dict(row))

    def do_DELETE(self) -> None:
        patient_id = self.extract_patient_id()
        if patient_id is None:
            self.send_error(404)
            return

        with get_connection() as connection:
            cursor = connection.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
        if cursor.rowcount == 0:
            self.send_json(404, {"error": "Patient record not found."})
            return
        self.send_json(200, {"ok": True})

    def extract_patient_id(self) -> int | None:
        match = re.fullmatch(r"/api/patients/(\d+)", self.path)
        return int(match.group(1)) if match else None


def run() -> None:
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", 8000), PatientHandler)
    print("Health Prediction App running at http://127.0.0.1:8000")
    server.serve_forever()


if __name__ == "__main__":
    run()
