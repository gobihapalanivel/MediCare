# Medicare

Medicare is an intelligent clinic management system built with Django.

It is organized into two top-level areas:

- `backend/` for Django logic, models, admin, services, and the SQLite database.
- `frontend/` for HTML templates, CSS, and browser-facing assets.

## Core Goals

- Centralize patient records and medical history.
- Reduce appointment double-booking and manual scheduling errors.
- Support staff roles for administration, reception, and clinical work.
- Surface simple operational insights such as peak traffic times and follow-up candidates.

## Project Layout

```text
backend/
  manage.py
  medicare/
  clinic/
frontend/
  templates/
  static/
```

## Next Step

Install dependencies, create the virtual environment, run migrations, and start the development server.
