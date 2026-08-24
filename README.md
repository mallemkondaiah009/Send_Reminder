# App Expiry Reminder Backend (Django REST Framework)

Pure Django REST Framework (DRF) backend for tracking software/subscription expiries and automatically dispatching multi-channel notifications (**Email** and **WhatsApp**) to assigned users at milestone intervals:
- **30 Days (1 Month)** before expiry
- **15 Days** before expiry
- **7 Days** before expiry
- **1 Day** before expiry

---

## 🌟 Key Features

1. **Custom User Model (AbstractBaseUser)**
   - Fields: `username`, `email`, `whatsapp_number`, `is_active`, `is_staff`, `date_joined`.
   - Admin-only user creation and user management API.

2. **Application Reminder Model (`AppReminder`)**
   - Fields: `user` (ForeignKey), `app_name`, `expiry_date`, `notes`, `is_active`.
   - Dynamically calculates `days_until_expiry` and `is_expired`.

3. **Multi-Channel Notification Engine**
   - **Email Dispatcher**: Formatted HTML and plain-text emails via Django's email subsystem.
   - **WhatsApp Dispatcher**: Flexible provider support (`CONSOLE_LOG` for development/testing, `TWILIO`, and `META_CLOUD`).
   - **Duplicate Prevention**: `ReminderNotificationLog` ensures each milestone notification is dispatched only once per channel.

4. **Scheduling & Execution**
   - Management command: `python manage.py send_due_reminders` (can be executed via Cron or Windows Task Scheduler).
   - Admin Trigger API endpoint: `POST /api/reminders/trigger-check/`.

---

## 🖥️ Admin Panel Workflow (Direct Instant Reminders)

You can manage and send all reminders directly inside the **Django Admin Portal** (`/admin/`):

1. **Add / Manage Users** (`/admin/reminders/customuser/`):
   - Enter `username`, `email`, and `whatsapp_number` (with country code, e.g. `+919876543210` or `+1234567890`).

2. **Add / Update App Reminders** (`/admin/reminders/appreminder/`):
   - Select the **Assigned User**, enter the **Application Name** and **Expiry Date**.
   - **⚡ Automatic Instant Dispatch on Save**:
     - The form includes a checkbox: `⚡ Send Reminder Notification Now (Email + WhatsApp)` (checked by default).
     - Whenever you create or update an app reminder and click **Save**, it will **directly dispatch both Email and WhatsApp notifications** to the user!
     - A banner message appears instantly at the top of the screen confirming delivery status.

3. **⚡ Instant "Send Now" Button**:
   - In the App Reminders list table, each row has a green **⚡ Send Now** button to re-send an alert on-demand anytime.

4. **Visual Expiry Badges**:
   - 🟣 **30 Days Left**
   - 🔵 **15 Days Left**
   - 🟠 **7 Days Left**
   - 🟧 **1 Day Left**
   - 🔴 **Expires Today / Expired**

5. **Dispatched Notification History** (`/admin/reminders/remindernotificationlog/`):
   - View real-time logs of every message sent via WhatsApp and Email.

---

## 📡 API Reference

### 🔐 Authentication (`/api/auth/login/`)
- **POST** `/api/auth/login/`
  - Payload: `{"username": "admin", "password": "password"}`
  - Returns auth token and user profile.
  - Header for subsequent requests: `Authorization: Token <token>`

---

### 👤 User Management (`/api/users/`) *(Admin Only)*
- **GET** `/api/users/` — List all registered users.
- **POST** `/api/users/` — Create new user.
  ```json
  {
    "username": "john_doe",
    "email": "john@example.com",
    "whatsapp_number": "+1234567890",
    "password": "securepassword123"
  }
  ```
- **GET / PUT / DELETE** `/api/users/{id}/` — Retrieve, update, or remove user.

---

### ⏰ App Reminders (`/api/reminders/`)
- **GET** `/api/reminders/` — List reminders (Admins see all; regular users see only their assigned reminders).
- **POST** `/api/reminders/` — Create a new app reminder.
  ```json
  {
    "user": 1,
    "app_name": "Google Workspace",
    "expiry_date": "2026-09-24",
    "notes": "Annual business subscription",
    "is_active": true
  }
  ```
- **GET** `/api/reminders/upcoming/` — List reminders expiring in the next 30 days.
- **GET** `/api/reminders/expired/` — List expired reminders.
- **POST** `/api/reminders/trigger-check/` *(Admin Only)* — Trigger milestone notification scan manually.

---

### 📋 Notification Logs (`/api/logs/`)
- **GET** `/api/logs/` — View history of all dispatched WhatsApp and Email reminders.

---

## ⚙️ Automated Scheduling (Cron / Task Scheduler)

To send reminders automatically every day, set up a daily scheduled task:

### Linux / Crontab (e.g. at 08:00 AM daily):
```cron
0 8 * * * cd /path/to/Send_Reminder && /path/to/venv/bin/python manage.py send_due_reminders >> /var/log/reminders.log 2>&1
```

### Windows Task Scheduler:
- Action: Start a program
- Program/script: `python.exe`
- Arguments: `manage.py send_due_reminders`
- Start in: `C:\Users\chait\Documents\Send_Reminder`
