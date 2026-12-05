# SkillBridge – Student Skill Exchange & Mentorship Platform

A Django project based on the uploaded assignment. It includes:
- Session-based registration, login and logout
- Student profile management and profile photo
- Skill marketplace with search and category filtering
- Mentorship requests with accept/reject/cancel workflows
- Learning goals and progress tracking
- Notifications
- Skill reviews after mentorship

## 1. Setup

Install Python 3.10+ and MySQL. Create a database:

```sql
CREATE DATABASE skillbridge_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Create and activate a virtual environment:

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate
```

Install packages:

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env`, then set your MySQL username and password.
For Windows, if `mysqlclient` installation fails, install the MySQL Connector/C build dependencies or use the SQLite fallback in settings.py.

Run migrations and start:

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/

## 2. Database choice

The project uses MySQL when `DB_NAME` is configured in `.env`. For a quick first run,
you can temporarily set `USE_SQLITE=True` in `skillbridge/settings.py`.

## 3. Main workflow

1. Register a student account.
2. Complete the profile and add skills you can teach.
3. Browse the skill marketplace.
4. Send a mentorship request to a skill owner.
5. The mentor accepts or rejects the request.
6. Add learning goals and update progress.
7. Add a review after a mentorship is completed.

## 4. Notes

- The assignment specifies payment simulation only; this project does not process real payments.
- Uploaded images are stored under `media/`.
- The `student_id` session key is explicitly set on login and checked by `SessionStudentRequiredMixin`.
