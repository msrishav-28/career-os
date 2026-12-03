# CareerOS

CareerOS is a self-hosted career CRM for one person per installation. Import a LinkedIn connections export, rank people against your goals, and record networking decisions on the same contacts you use for outreach. The backend and the integrated networking engine are distributed under the [MIT license](LICENSE).

### Start the personal backend

From the repository root, with Python 3 and Docker Compose v2 installed:

```sh
python backend/scripts/init_personal.py
docker compose up -d --build backend
```

Open [the local API console](http://127.0.0.1:8000/docs), select **Authorize**, and enter the owner token from the generated root `.env`. Existing installations should follow the migration instructions before starting.

The default installation runs the API, PostgreSQL and Redis on your machine. Importing, ranking, and reviewing connections requires no cloud account, model download or paid key. Optional cloud-assisted features use credentials supplied by the installer. Approving outreach records a decision. Message delivery is manual.

[Setup, existing accounts, and import examples](GETTING_STARTED.md)
