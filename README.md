# EVE Online Production Calculator

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.x-092E20?logo=django&logoColor=white)
![EVE ESI](https://img.shields.io/badge/EVE-ESI%20%2F%20SSO-1f2937)
![License](https://img.shields.io/badge/License-TBD-lightgrey)

**RU** | [EN](README.en.md)

Веб-калькулятор себестоимости производства для **EVE Online** на Django.

Проект помогает посчитать стоимость изготовления предметов с учётом in-game механик: ME/TE, структуры/ригов, навыков, имплантов, прогонов, индекса системы, налогов и SCC. Дополнительно подтягивает данные персонажа через ESI (навыки, локация, чертёж ME/TE).

## Возможности

- **Расчёт производства (manufacturing) по in-game формулам**
  - Материалы: мультипликативный учёт `ME`, бонуса структуры и рига.
  - Время: `TE`, бонус структуры, риг, навыки, имплант, прогоны.
  - Поддержка количества прогонов (`runs`) и расчёта на партию.
- **Реакции**
  - Распознавание reaction-рецептов.
  - Учёт бонусов структуры/ригов и навыка `Reactions` (без ME/TE чертежа).
- **Цепочки производства**
  - Отображение компонентов/реакций/планетарной продукции (PI) для рецепта.
  - Иконки предметов.
- **Цены и хабы**
  - Цены по торговым хабам (Jita/Amarr/Dodixie/Hek/Rens).
  - Сравнение с Jita, расчёт прибыли/маржи.
- **Job cost (in-game подход)**
  - EIV на основе ESI `adjusted_price` (fallback на SDE `base_price`).
  - Индекс стоимости системы, facility tax, SCC surcharge (4%).
  - Автоподтяжка индекса системы по `System ID` / локации персонажа.
- **ESI интеграция (django-esi)**
  - Вход через EVE SSO.
  - Подтяжка навыков персонажа (`Industry`, `Advanced Industry`, `Reactions`).
  - Подтяжка локации персонажа (для system cost index).
  - Подтяжка ME/TE чертежа по кнопке (blueprints scope).
  - Карточка персонажа в сайдбаре (портрет, корпорация/альянс, скиллы).

## Технологии

- Python / Django
- [django-esi](https://github.com/esi/esi) — EVE SSO / ESI
- [evesde](https://pypi.org/project/evesde/) + SQLite SDE (`eve.db`) — данные предметов/рецептов
- SQLite (`db.sqlite3`) — данные приложения
- Vanilla JS / CSS (адаптивный интерфейс)

## Структура

```text
.
├── eve_calc/                  # Django-проект
│   ├── calculator/            # Калькулятор производства (UI + логика)
│   ├── Esi_API/               # ESI/SSO эндпоинты
│   ├── dashboard/             # Доп. модуль
│   ├── eve.db                 # SDE (SQLite)
│   └── db.sqlite3             # БД приложения
├── requirements.txt
└── README.md
```

## Быстрый запуск (локально)

### 1. Клонирование и окружение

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

### 2. Настройка окружения

Создайте `.env`/переменные окружения (пример в `.env.example`, если используете):

```env
DJANGO_DEBUG=1
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,[::1]
ESI_SSO_CLIENT_ID=...
ESI_SSO_CLIENT_SECRET=...
ESI_SSO_CALLBACK_URL=http://localhost:8000/sso/callback
ESI_USER_CONTACT_EMAIL=...
```

> Для ESI нужно создать приложение в [EVE Developers](https://developers.eveonline.com/) и указать тот же Callback URL.

### 3. Миграции и запуск

```bash
cd eve_calc
python manage.py migrate
python manage.py runserver
```

Открыть: `http://localhost:8000/calc/`

## ESI права (scopes)

Проект запрашивает (в зависимости от функций):
- `esi-skills.read_skills.v1` — навыки
- `esi-location.read_location.v1` — локация
- `esi-location.read_ship_type.v1` — текущий корабль
- `esi-wallet.read_character_wallet.v1` — кошелёк
- `esi-universe.read_structures.v1` — структуры
- `esi-characters.read_blueprints.v1` — чертежи (ME/TE)

## Проверки

```bash
cd eve_calc
python manage.py check
python manage.py test calculator
```

## Примечания

- Проект использует локальную SDE-базу `eve.db` (SQLite).
- Для публичного доступа нужен нормальный деплой (gunicorn + nginx/хостинг), `runserver` — только для разработки.
- Часть значений (например EIV/индексы) подтягивается из ESI при наличии сети; при недоступности ESI используются fallback-значения где это возможно.

## Статус

Проект активно дорабатывается: цель — максимально точный in-game расчёт производства/реакций и удобный UX для игроков EVE Online.
