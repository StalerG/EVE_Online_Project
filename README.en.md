# EVE Online Production Calculator

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.x-092E20?logo=django&logoColor=white)
![EVE ESI](https://img.shields.io/badge/EVE-ESI%20%2F%20SSO-1f2937)
![License](https://img.shields.io/badge/License-TBD-lightgrey)

[RU](README.md) | **EN**

A Django web app for calculating **EVE Online** manufacturing costs.

The calculator is built to match in-game industry mechanics as closely as possible: ME/TE, structure/rig bonuses, skills, implants, runs, system cost index, taxes, and SCC. It also integrates with ESI to pull character data (skills, location, blueprint ME/TE).

## Features

- **In-game style manufacturing calculations**
  - Materials: multiplicative ME + structure + rig bonuses.
  - Time: TE + structure + rig + skills + implant + runs.
  - Multi-run / batch calculations.
- **Reactions support**
  - Reaction recipe detection.
  - Structure/rig bonuses and `Reactions` skill (no blueprint ME/TE).
- **Production chains**
  - Reactions and Planetary Industry (PI) components.
  - Item icons.
- **Market prices & hubs**
  - Hub prices (Jita/Amarr/Dodixie/Hek/Rens).
  - Jita comparison and profit/margin.
- **Job cost (in-game style)**
  - EIV from ESI `adjusted_price` (fallback to SDE `base_price`).
  - System cost index, facility tax, SCC surcharge (4%).
  - Auto system cost index by System ID / character location.
- **ESI integration (django-esi)**
  - EVE SSO login.
  - Character skills (`Industry`, `Advanced Industry`, `Reactions`).
  - Character location (for system cost index).
  - Blueprint ME/TE import (button, blueprints scope).
  - Character sidebar (portrait, corp/alliance, skills).

## Tech Stack

- Python / Django
- [django-esi](https://github.com/esi/esi) (EVE SSO / ESI)
- [evesde](https://pypi.org/project/evesde/) + SQLite SDE (`eve.db`)
- SQLite (`db.sqlite3`)
- Vanilla JS / CSS (responsive UI)

## Project Structure

```text
.
├── eve_calc/                  # Django project
│   ├── calculator/            # Production calculator (UI + logic)
│   ├── Esi_API/               # ESI/SSO endpoints
│   ├── dashboard/             # Additional module
│   ├── eve.db                 # SDE (SQLite)
│   └── db.sqlite3             # App DB
├── requirements.txt
└── README.md
```

## Quick Start (Local)

### 1. Clone & install

```bash
git clone <YOUR_REPO_URL>
cd EVE_Online_Project
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Environment variables

```env
DJANGO_DEBUG=1
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,[::1]
ESI_SSO_CLIENT_ID=...
ESI_SSO_CLIENT_SECRET=...
ESI_SSO_CALLBACK_URL=http://localhost:8000/sso/callback
ESI_USER_CONTACT_EMAIL=...
```

Create an app in [EVE Developers](https://developers.eveonline.com/) and use the same callback URL.

### 3. Migrate & run

```bash
cd eve_calc
python manage.py migrate
python manage.py runserver
```

Open: `http://localhost:8000/calc/`

## ESI Scopes

Depending on features used:
- `esi-skills.read_skills.v1`
- `esi-location.read_location.v1`
- `esi-location.read_ship_type.v1`
- `esi-wallet.read_character_wallet.v1`
- `esi-universe.read_structures.v1`
- `esi-characters.read_blueprints.v1`

## Checks

```bash
cd eve_calc
python manage.py check
python manage.py test calculator
```

## Notes

- Uses a local SDE SQLite database (`eve.db`).
- For public hosting use a proper setup (gunicorn + nginx/hosting), not `runserver`.
- Some values (EIV/system index) are fetched from ESI when available, with fallbacks where possible.

## Status

Actively developed. Goal: highly accurate in-game manufacturing/reaction calculations with a practical UI for EVE Online players.
