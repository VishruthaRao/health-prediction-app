# Health Prediction Application

A basic Python-backed health prediction record manager for patient blood test results.

## Features

- Create, read, update, and delete patient records.
- Validates email format, future dates of birth, and numeric blood test values.
- Stores records persistently in SQLite.
- Generates remarks from blood test values.
- Calls the public OpenFDA health API to enrich the generated prediction.
- Falls back to the local prediction model if the external API is unavailable.

## Tech Stack

- Backend: Python standard library HTTP server
- Database: SQLite
- Frontend: HTML, CSS, JavaScript
- External API: OpenFDA Drug Event API

## Run

```bash
python server.py
```

Then open:

```text
http://127.0.0.1:8000
```

The SQLite database file is created automatically when the backend starts.

## Data Fields

- Full Name
- Date of Birth
- Email Address
- Glucose
- Haemoglobin
- Cholesterol
- Remarks

## Notes

The prediction is a demonstration aid and is not medical advice. It uses simple threshold rules plus OpenFDA API context.

No API keys, passwords, or sensitive configuration values are required for this project.
