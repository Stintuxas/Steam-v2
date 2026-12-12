# Steam 2.0

Steam 2.0 is a Steam-inspired web application that simulates a digital game distribution platform. It combines a game storefront, personal game libraries, community forums, and publisher management in a single system.

The application supports three user roles: players, publishers, and administrators. It provides a Lithuanian-language interface and uses a MySQL database to manage accounts, purchases, game licenses, and community content.

## Features

- **Game store:** Browse, search, filter, and sort games, read reviews, and manage wishlists with priorities and target prices.
- **Personalized recommendations:** Discover games based on owned titles, genres, playtime, wishlist preferences, and popularity.
- **Purchases and refunds:** Simulated payments, virtual wallet balances, automatic license assignment, and refunds subject to a 14-day purchase window and less than two hours of playtime.
- **Game library:** Organize owned games into custom groups, track simulated playtime, and filter or sort collections.
- **Hardware compatibility:** Compare CPU, GPU, RAM, storage, and operating system specifications against minimum and recommended game requirements.
- **Community forums:** Create discussions, post replies, search community content, and moderate discussions.
- **Publisher management:** Submit games for review and track approval decisions. Administrators can approve, reject, or delist games.
- **Account management:** Email verification, password hashing, temporary account lockouts, and role-based access control.
- **Email notifications:** Local SMTP delivery with queued notifications and retry support.

## Tech Stack

| Technology | Purpose |
| --- | --- |
| Python 3.12 | Application logic |
| Flask | Web framework |
| Waitress | WSGI server |
| MySQL 8.4 LTS | Relational database |
| HTML and CSS | User interface |
| SMTP | Local email delivery |

## Getting Started

### Prerequisites

- Windows x64
- Python 3.12
- MySQL 8.4 LTS Windows x64 ZIP archive
- Internet access for the initial setup

MySQL may also require the Microsoft Visual C++ Redistributable.

### Local Setup

1. Install [Python 3.12](https://www.python.org/downloads/).
2. Download [MySQL 8.4 LTS](https://dev.mysql.com/downloads/mysql/) and extract the contents of its inner directory into `mysql/`, so that `mysql/bin/mysqld.exe` exists.
3. Run `setup.bat` to prepare the environment.
4. Run `start.bat` to launch the application. The database and sample data are initialized automatically.

| Service | Address |
| --- | --- |
| Web application | http://localhost:8000 |
| Local email inbox | http://localhost:8025 |
| MySQL | `127.0.0.1:3307` |
| SMTP | Port `1025` |

Ensure these ports are available before starting the application. Stop the server with `Ctrl+C`. Database files are retained in `instance/mysql-data/`.

## Demo Accounts

| Email | Role |
| --- | --- |
| `player@steam.test` | Player |
| `publisher@steam.test` | Publisher |
| `admin@steam.test` | Administrator |

Default demo password: `Zaidejas2026!`

The default password can be overridden using `DEMO_PASSWORD` before the first database initialization. The player account starts with a virtual balance of €100. These accounts are intended for local demonstrations only.

## Project Structure

| File or directory | Description |
| --- | --- |
| `app.py`, `core.py` | HTTP requests, sessions, access control, database connections, and transactions |
| `accounts.py`, `mailer.py` | Registration, authentication, verification, and email delivery |
| `catalog.py` | Storefront, recommendations, hardware compatibility, and publisher submissions |
| `commerce.py` | Shopping cart, wishlist, payments, licenses, playtime, and refunds |
| `community.py` | Library groups, forums, and reviews |
| `schema.sql`, `seed.py` | Database schema and sample data |
| `templates/`, `static/` | Web pages, styles, and game artwork |
| `setup.bat`, `start.bat`, `local.py`, `requirements.txt` | Local environment and application startup |
| `test_project.py`, `test.bat` | Integration tests |

## Testing

Stop the application and run `test.bat` to execute the integration tests. Tests use a separate `steam2_test` database and do not modify the main `steam2` database.

Test coverage includes authentication, access control, CSRF protection, recommendations, hardware compatibility, publisher approval, forum moderation, concurrent purchases, payment failures, refund eligibility, partial refunds, and email delivery retries.

## Project Scope

Steam 2.0 is designed as a local demonstration rather than a production-ready commercial platform. Payments and gameplay sessions are simulated, no real game executables are distributed, and emails are delivered to a local inbox rather than external recipients.
