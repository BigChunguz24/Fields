# Fields
Generates the field lines of irrotational fields and their respective 
equipotential surfaces.

-----------------------------------------------------------------------------
## Setting up the virtual environment and installing libraries

A virtual environment is needed to install packages locally rather than globally.
This is important as different projects may need different versions of the same
library. It also allows to have project-specific dependencies.

1) Create a virtual environment via the following command:
```shell
$ py -m venv venv   //or//   python -m venv venv
```
2) Individual libraries(e.g. black) are then installed via the following command:
```shell
$ pip install black
```
For a particular version, one could use:
```shell
$ pip install black=22.3.0
```
For all the dependencies of the project at once, one could use:
```shell
$ pip install -r requirements.txt
$ pip install -r requirements-testrun.txt
```
-----------------------------------------------------------------------------
## Using Black

The Black library is a code formatter for Python, designed to enforce consistent 
and readable code formatting. It automatically reformats Python code to PEP 8.

1) Line length configuration - by default this sets lines to 88 characters. 
If needed, it can be changed via the following command:
```shell
$ black --line-length 100 my_file.py
```
2) Checking for formatting issues without modifying a file:
```shell
$ black --check my_file.py
```
3) Formatting a file:
```shell
$ black my_file.py
```
4) Formatting an entire directory:
```shell
$ black .
```
-----------------------------------------------------------------------------
## GitHub Workflows

A workflow is a configurable automated process that will trigger one or more jobs 
which are pre-defined by a YAML file in the repository. A job can be triggered 
manually, by an event or at a defined schedule. GitHub workflows are located 
in the `.github/workflows` directory. Steps:
- An event occurs with an associated commit SHA and Git reference;
- GitHub searches the .github/workflows directory for workflow files present in 
the reference;
- A workflow is triggered for any workflow that has `on:` values matching the 
triggering event;

An example on how to read workflows for ***.github/workflows/main.yml***:
1) Defining the name of the workflow:
```shell
name: CI/CD Master Branch
```
2) The workflow is triggered upon pushing to the main branch. There is a 
schedule that runs every day at 06:00 UTC.
```shell
on:
  push:
    branches:
      - main
  schedule:
    - cron: '0 6 * * *'
```
Notes:
- The schedule has the same indent as the triggers - different triggers =/= 
different events;
- One can define multiple triggers, not just "push to main";
- Schedules can be stacked (i.e. crons)

3) Next we define the jobs that this workflow executes. In our case we have three 
jobs in total:
```shell
jobs:
  test: ...some actions...
  build: ...some actions...
  deploy: ...some actions...
```
-----------------------------------------------------------------------------
## Docker Hub Access Tokens and Secrets Setup
### Docker Hub Access Tokens
To create an image in Docker, we need to access docker using a password replacement
used for GitHub Actions, GitLab CI, etc. Creating it requires the following steps:
1) Go to `https://hub.docker.com/` and login;
2) Go to `Account Settings` and navigate to `Personal Access Tokens`
3) Generate a new Read/Write token and copy the token immediately (you won't see it
again)
4) The copied value goes into `DOCKER_TOKEN` in the `Secrets` of `GitHub Actions`

### Secrets:
This project uses GitHub Actions secrets to authenticate with Docker Hub during
the CI/CD workflow. The following repository secrets must be configured:
- `DOCKER_REPO_USER` - Docker Hub username
- `DOCKER_REPO_PASSWORD` - Docker Hub password
- `DOCKER_TOKEN` - Docker Hub access token

To configure existing secrets or add new ones:

1. Go to **Repository Settings**
2. Navigate to **Secrets and variables → Actions**
3. Click **New repository secret**
4. Add the required secrets listed above

After this has been done, secrets can be referenced via the secrets context
as follows:
- `DOCKER_REPO_USER` - secrets.DOCKER_REPO_USER
- `DOCKER_REPO_PASSWORD` - secrets.DOCKER_REPO_PASSWORD
- `DOCKER_TOKEN` - secrets.DOCKER_TOKEN
-----------------------------------------------------------------------------
## Running Docker Locally
1) Go to the directory containing the **Dockerfile**
2) Run the following command to build the image:
```
docker build -t image_name .
```
3) Run the following command to run the container:
```
docker run --rm -p 5000:5000 image_name
```
4) Finally, open ```http://localhost:5000``` in the browser
-----------------------------------------------------------------------------
## Data Providers (API Keys)
Some API keys need to be set as environment variables. We can get them directly 
from the providers as follows:
1) https://massive.com/ --- MASSIVE_API_KEY

-----------------------------------------------------------------------------
## ANT Price Alarm
Open **Projects → ANT Price Alarm** to set independent Anthropic (NASDAQ: ANT)
targets for prices at or below and at or above your chosen levels, each with
its own email address. The page checks for a new ANT quote every second and
shows a dialog and sends an email when either condition is met. Triggering one
alarm leaves the other running. Keep the page open for monitoring; the alarm
settings are saved in that browser and resume when the page is reopened.

The alarm uses Massive's latest-trade endpoint when available and falls back
to Yahoo Finance's chart feed when Massive is unavailable. Quotes may be
delayed and depend on the provider's coverage. `MASSIVE_API_KEY` is optional
for the fallback to work. Email delivery needs SMTP settings in the app
environment:

- `SMTP_HOST` - mail server hostname
- `SMTP_PORT` - mail server port (defaults to `587`)
- `SMTP_FROM` - sender address (defaults to `SMTP_USER`)
- `SMTP_USER` and `SMTP_PASSWORD` - optional SMTP login credentials
- `SMTP_USE_TLS` - defaults to `true`; set to `false` only if the mail server
  does not support STARTTLS

Market data timing depends on the Massive plan and entitlement. The alarm is
based on the latest trade reported by that data source and is not an order or
execution service.

-----------------------------------------------------------------------------
## ANT Paper Trading Bot
Open **Projects → ANT Paper Trading Bot** to simulate the Investments Tracker's
buy-low, sell-high approach with a live ANT quote. Enter a virtual investment
and lower/upper percentages relative to the starting price. On start, the bot
buys fractional shares with the full investment. It sells the entire holding
when the upper bound is reached and buys with available cash when the lower
bound is reached. The running session is saved in the browser and resumes when
the page is reopened. It uses the same price endpoint as the ANT Price Alarm
and does not place real orders.

The bot also has a **Train on historical data** mode. It summarizes available
minute bars, searches exact or nearest closing prices and lists every matching
timestamp. Select a timestamp and replay the percentage-bound strategy through
the latest available historical bar.
