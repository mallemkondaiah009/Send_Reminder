# App Expiry Reminder Backend (Django REST Framework)

Pure Django REST Framework (DRF) backend for tracking software/subscription expiries and automatically dispatching multi-channel notifications (**Email** and **WhatsApp**) to assigned users at milestone intervals:
- **30 Days (1 Month)** before expiry
- **15 Days** before expiry
- **7 Days (1 Week)** before expiry
- **1 Day** before expiry

---

## 🌟 Key Features

1. **User Model (`CustomUser`)**
   - Pure `models.Model` storing recipient information: `username`, `email`, `whatsapp_number`, `is_active`, `created_at`, `updated_at`.
   - Admin authentication is handled cleanly by Django's native authentication system (`django.contrib.auth`), keeping business recipient data decoupled from admin credentials.

2. **Application Reminder Model (`AppReminder`)**
   - Fields: `user` (ForeignKey), `app_name`, `expiry_date`, `notes`, `is_active`, `created_at`, `updated_at`.
   - Dynamic helper properties:
     - `days_until_expiry`: Calculates exact days remaining until expiration.
     - `is_expired`: Boolean indicating if the reminder is past due.

3. **Multi-Channel Notification Engine**
   - **Email Dispatcher**:
     - Dual-format: Richly styled HTML card template + plain-text fallback.
     - Urgency-based dynamic subject lines (`[Reminder]`, `[URGENT] expires TODAY!`, `[ALERT] EXPIRED!`).
   - **WhatsApp Dispatcher**:
     - Provider choices: `CONSOLE_LOG` (for local development/testing) and `META_CLOUD` (Meta WhatsApp Business Cloud API).
     - Automated phone normalization: Cleans special characters and automatically prefixes `91` for 10-digit Indian phone numbers.
     - Template messaging: Supports customizable templates (e.g. `reminders`) with 4 dynamic parameters (`username`, `app_name`, `expiry_date`, `days_left`).
     - Multi-language fallback: Automatically handles language variations (`en`, `en_US`, `en_GB`) if a template translation code `132001` is returned.
     - Direct text fallback: Sends a clean text payload if no template name is specified.
   - **Duplicate Prevention**: `ReminderNotificationLog` ensures each milestone notification is dispatched only once per recipient and channel.

4. **Automated Scheduling & Dispatch Mechanisms**
   - **Built-in Daemon Scheduler**: Automatically launched on app boot via a background thread in [reminders/apps.py](file:///c:/Users/chait/Documents/Send_Reminder/reminders/apps.py), performing scans every hour (`3600s`) and immediately on server startup.
   - **Post-Save Signal**: New or updated reminders are checked immediately on save via `check_milestone_on_app_reminder_save`. If the expiration falls on an exact milestone (30, 15, 7, 1 days), notifications are triggered right away.
   - **Management Command**: `python manage.py send_due_reminders` with optional `--date YYYY-MM-DD` simulation for manual or scheduled execution.
   - **API Manual Trigger**: `POST /api/reminders/trigger-check/` endpoint with optional simulated date payload.

---

## 🖥️ Admin Panel Workflow (`/admin/`)

The customized Django Admin portal (`/admin/`) provides an end-to-end interface to manage users, reminders, and notifications:

1. **User Management** (`/admin/reminders/customuser/`):
   - Create and edit users with `username`, `email`, and `whatsapp_number` (e.g. `+919876543210` or `9876543210`).
   - View active reminder count per user directly in the table.

2. **App Reminders** (`/admin/reminders/appreminder/`):
   - Set application name, expiry date, assigned user, and optional notes.
   - **Instant Milestone Scan on Save**: When saved, a Django `post_save` signal checks if the expiry falls on a milestone day and sends notifications immediately.
   - **⚡ Instant "Send Now" Row Action**: Each row in the table features a green **⚡ Send Now** button to force-dispatch Email and WhatsApp alerts on demand at any time.
   - **Bulk Admin Actions**:
     - *⚡ Trigger Full Scan & Dispatch Alerts for All Milestones* (runs the engine across all active records).
     - *Activate selected reminders*.
     - *Deactivate selected reminders*.
   - **Visual Status Badges**:
     - 🟣 **30 Days Left** (<= 30 days)
     - 🔵 **15 Days Left** (<= 15 days)
     - 🟠 **7 Days Left** (<= 7 days)
     - 🟧 **1 Day Left** (1 day remaining)
     - 🔴 **Expires Today / Expired** (0 or negative days)
     - 🟢 **> 30 Days Left**

3. **Notification History & Audit Logs** (`/admin/reminders/remindernotificationlog/`):
   - Detailed logs of all dispatched messages.
   - Filterable by channel (WhatsApp / Email), milestone, status (SUCCESS / FAILED), and dispatch timestamp.
   - Inspect full API response details and error traces.

---

## 📡 API Reference

Base URL: `http://localhost:8000/api/`

### 👤 User Management (`/api/users/`)

- **GET** `/api/users/` — List all registered users (paginated).
- **POST** `/api/users/` — Register a new notification user.
  ```json
  {
    "username": "john_doe",
    "email": "john@example.com",
    "whatsapp_number": "+919876543210",
    "is_active": true
  }
  ```
- **GET** `/api/users/{id}/` — Retrieve user details.
- **PUT / PATCH** `/api/users/{id}/` — Update user details.
- **DELETE** `/api/users/{id}/` — Remove user.

---

### ⏰ App Reminders (`/api/reminders/`)

- **GET** `/api/reminders/` — List app reminders (supports pagination).
  - **Query Parameters**:
    - `?user_id=<id>`: Filter by user ID.
    - `?app_name=<name>`: Case-insensitive search on application name.
    - `?is_active=true|false`: Filter by active/inactive status.
- **POST** `/api/reminders/` — Create a new reminder.
  ```json
  {
    "user": 1,
    "app_name": "Google Workspace",
    "expiry_date": "2026-10-03",
    "notes": "Annual business subscription",
    "is_active": true
  }
  ```
- **GET** `/api/reminders/{id}/` — Retrieve a single reminder with calculated fields (`days_until_expiry`, `is_expired`).
- **PUT / PATCH** `/api/reminders/{id}/` — Update reminder details.
- **DELETE** `/api/reminders/{id}/` — Delete reminder.
- **GET** `/api/reminders/upcoming/` — List active reminders expiring in the next 30 days.
- **GET** `/api/reminders/expired/` — List all expired reminders.
- **POST** `/api/reminders/trigger-check/` — Manually trigger the reminder evaluation engine.
  - **Optional Request Body** (to simulate a specific date):
    ```json
    {
      "date": "2026-10-03"
    }
    ```
  - **Response**:
    ```json
    {
      "run_date": "2026-10-03",
      "total_active_checked": 5,
      "milestones_triggered": 2,
      "emails_sent": 2,
      "whatsapp_sent": 2,
      "errors": [],
      "details": [...]
    }
    ```

---

### 📋 Notification Logs (`/api/logs/`)

- **GET** `/api/logs/` — Read-only list of all dispatched reminder logs (milestone, channel, recipient, status, and timestamp).
- **GET** `/api/logs/{id}/` — Detailed view of a single log entry.

---

## ⚙️ Execution & Scheduling

### 1. In-App Daemon (Default & Automatic)
The application starts a background daemon thread upon boot that executes a scan every hour (`3600` seconds). As long as the Django server is running, reminders are processed automatically without extra infrastructure.

### 2. Django Management Command
Run the reminder scan on demand or via system schedulers:
```bash
# Standard run (uses current system date)
python manage.py send_due_reminders

# Simulation run (test against a specific date)
python manage.py send_due_reminders --date 2026-10-03
```

### 3. Crontab (Linux)
To run daily at 08:00 AM:
```cron
0 8 * * * cd /path/to/Send_Reminder && /path/to/venv/bin/python manage.py send_due_reminders >> /var/log/reminders.log 2>&1
```

### 4. Windows Task Scheduler
- **Action**: Start a program
- **Program/script**: `C:\path\to\venv\Scripts\python.exe`
- **Arguments**: `manage.py send_due_reminders`
- **Start in**: `C:\Users\chait\Documents\Send_Reminder`

---

## 🚀 Getting Started & Configuration

### 1. Environment Setup (.env)
Create a `.env` file in the project root:

```env
# Email Configuration (SMTP)
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.example.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your_email@example.com
EMAIL_HOST_PASSWORD=your_password
DEFAULT_FROM_EMAIL=your_email@example.com

# WhatsApp Configuration (META_CLOUD or CONSOLE_LOG)
WHATSAPP_PROVIDER=META_CLOUD
META_WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id
META_WHATSAPP_ACCESS_TOKEN=your_access_token
META_WHATSAPP_TEMPLATE_NAME=reminders
META_WHATSAPP_TEMPLATE_LANGUAGE=en
```

> **Note**: For local testing without Meta credentials, set `WHATSAPP_PROVIDER=CONSOLE_LOG` to log WhatsApp notifications to the terminal.

### 2. Installation & Run
```bash
# 1. Activate virtual environment
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Apply database migrations
python manage.py migrate

# 4. Create an admin user
python manage.py createsuperuser

# 5. Start the development server
python manage.py runserver
```

### 3. Running Tests
Execute the test suite covering models, API endpoints, and the reminder engine:
```bash
python manage.py test reminders
```
