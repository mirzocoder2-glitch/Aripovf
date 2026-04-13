from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import sqlite3, os, hashlib, secrets, datetime, json

app = Flask(__name__, static_folder='../frontend')
CORS(app)

DB_PATH = os.path.join(os.path.dirname(__file__), 'codeacademy.db')

# ──────────────────────────────────────────────
# DB HELPERS
# ──────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def hash_pw(password):
    return hashlib.sha256(password.encode()).hexdigest()

def make_token():
    return secrets.token_hex(32)

# ──────────────────────────────────────────────
# INIT DB
# ──────────────────────────────────────────────
def init_db():
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        name      TEXT NOT NULL,
        username  TEXT UNIQUE NOT NULL,
        password  TEXT NOT NULL,
        role      TEXT NOT NULL DEFAULT 'pupil',
        avatar    TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS sessions (
        token      TEXT PRIMARY KEY,
        user_id    INTEGER NOT NULL,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS courses (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        description TEXT,
        emoji       TEXT DEFAULT '📚',
        color       TEXT DEFAULT '#4f8ef7',
        tag         TEXT,
        created_at  TEXT DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS videos (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id  INTEGER NOT NULL,
        title      TEXT NOT NULL,
        url        TEXT,
        duration   TEXT DEFAULT '0:00',
        order_num  INTEGER DEFAULT 0,
        FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS progress (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id    INTEGER NOT NULL,
        video_id   INTEGER NOT NULL,
        done       INTEGER DEFAULT 0,
        updated_at TEXT DEFAULT (datetime('now')),
        UNIQUE(user_id, video_id),
        FOREIGN KEY (user_id)  REFERENCES users(id)  ON DELETE CASCADE,
        FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS tasks (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        description TEXT,
        course_id   INTEGER,
        deadline    TEXT,
        max_score   INTEGER DEFAULT 100,
        created_at  TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS submissions (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id     INTEGER NOT NULL,
        user_id     INTEGER NOT NULL,
        answer      TEXT,
        file_name   TEXT,
        score       INTEGER,
        feedback    TEXT,
        status      TEXT DEFAULT 'submitted',
        submitted_at TEXT DEFAULT (datetime('now')),
        graded_at   TEXT,
        FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS tests (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        course_id   INTEGER,
        time_limit  INTEGER DEFAULT 600,
        created_at  TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS questions (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        test_id    INTEGER NOT NULL,
        text       TEXT NOT NULL,
        options    TEXT NOT NULL,
        correct    INTEGER NOT NULL,
        order_num  INTEGER DEFAULT 0,
        FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS results (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        test_id     INTEGER NOT NULL,
        user_id     INTEGER NOT NULL,
        score       INTEGER NOT NULL,
        total       INTEGER NOT NULL,
        taken_at    TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS schedule (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        title      TEXT NOT NULL,
        course_id  INTEGER,
        day_of_week INTEGER NOT NULL,
        time       TEXT NOT NULL,
        color      TEXT DEFAULT '#4f8ef7',
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE SET NULL
    );

    CREATE TABLE IF NOT EXISTS messages (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        from_id    INTEGER NOT NULL,
        to_id      INTEGER NOT NULL,
        body       TEXT NOT NULL,
        read       INTEGER DEFAULT 0,
        sent_at    TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (from_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (to_id)   REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS certificates (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL,
        course_id   INTEGER NOT NULL,
        issued_at   TEXT DEFAULT (datetime('now')),
        UNIQUE(user_id, course_id),
        FOREIGN KEY (user_id)  REFERENCES users(id)  ON DELETE CASCADE,
        FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
    );
    """)

    # Seed admin
    existing = c.execute("SELECT id FROM users WHERE username='admin'").fetchone()
    if not existing:
        c.execute(
            "INSERT INTO users (name, username, password, role) VALUES (?,?,?,?)",
            ('Администратор', 'admin', hash_pw('admin123'), 'admin')
        )

    conn.commit()
    conn.close()

# ──────────────────────────────────────────────
# AUTH MIDDLEWARE
# ──────────────────────────────────────────────
def get_current_user():
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    if not token:
        return None
    conn = get_db()
    row = conn.execute(
        "SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=?", (token,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None

def require_auth():
    user = get_current_user()
    if not user:
        return None, jsonify({'error': 'Unauthorized'}), 401
    return user, None, None

def require_admin():
    user = get_current_user()
    if not user:
        return None, jsonify({'error': 'Unauthorized'}), 401
    if user['role'] != 'admin':
        return None, jsonify({'error': 'Forbidden'}), 403
    return user, None, None

# ──────────────────────────────────────────────
# AUTH ROUTES
# ──────────────────────────────────────────────
@app.route('/api/login', methods=['POST'])
def login():
    data = request.json or {}
    username = data.get('username', '').strip()
    password = data.get('password', '')
    role     = data.get('role', 'pupil')

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username=? AND password=? AND role=?",
        (username, hash_pw(password), role)
    ).fetchone()

    if not user:
        conn.close()
        return jsonify({'error': 'Логин ё парол нодуруст аст!'}), 401

    token = make_token()
    conn.execute("INSERT INTO sessions (token, user_id) VALUES (?,?)", (token, user['id']))
    conn.commit()
    conn.close()

    u = dict(user)
    del u['password']
    return jsonify({'token': token, 'user': u})

@app.route('/api/logout', methods=['POST'])
def logout():
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    conn = get_db()
    conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/me', methods=['GET'])
def me():
    user, err, code = require_auth()
    if err: return err, code
    u = dict(user)
    del u['password']
    return jsonify(u)

# ──────────────────────────────────────────────
# USERS
# ──────────────────────────────────────────────
@app.route('/api/users', methods=['GET'])
def list_users():
    user, err, code = require_auth()
    if err: return err, code
    conn = get_db()
    rows = conn.execute("SELECT id,name,username,role,avatar,created_at FROM users ORDER BY id").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/users', methods=['POST'])
def create_user():
    admin, err, code = require_admin()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (name,username,password,role) VALUES (?,?,?,?)",
            (data['name'], data['username'], hash_pw(data['password']), data.get('role','pupil'))
        )
        conn.commit()
        row = conn.execute("SELECT id,name,username,role FROM users WHERE username=?", (data['username'],)).fetchone()
        conn.close()
        return jsonify(dict(row)), 201
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'Ин логин аллакай мавҷуд аст'}), 400

@app.route('/api/users/<int:uid>', methods=['DELETE'])
def delete_user(uid):
    admin, err, code = require_admin()
    if err: return err, code
    conn = get_db()
    conn.execute("DELETE FROM users WHERE id=?", (uid,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

# ──────────────────────────────────────────────
# COURSES
# ──────────────────────────────────────────────
@app.route('/api/courses', methods=['GET'])
def list_courses():
    user, err, code = require_auth()
    if err: return err, code
    conn = get_db()
    courses = conn.execute("SELECT * FROM courses ORDER BY id").fetchall()
    result = []
    for c in courses:
        cdict = dict(c)
        videos = conn.execute("SELECT COUNT(*) as cnt FROM videos WHERE course_id=?", (c['id'],)).fetchone()
        cdict['video_count'] = videos['cnt']
        if user['role'] == 'pupil':
            done = conn.execute(
                """SELECT COUNT(*) as cnt FROM progress p
                   JOIN videos v ON v.id=p.video_id
                   WHERE v.course_id=? AND p.user_id=? AND p.done=1""",
                (c['id'], user['id'])
            ).fetchone()
            cdict['done_count'] = done['cnt']
        result.append(cdict)
    conn.close()
    return jsonify(result)

@app.route('/api/courses', methods=['POST'])
def create_course():
    admin, err, code = require_admin()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    conn.execute(
        "INSERT INTO courses (title,description,emoji,color,tag) VALUES (?,?,?,?,?)",
        (data['title'], data.get('description',''), data.get('emoji','📚'),
         data.get('color','#4f8ef7'), data.get('tag',''))
    )
    conn.commit()
    row = conn.execute("SELECT * FROM courses ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    return jsonify(dict(row)), 201

@app.route('/api/courses/<int:cid>', methods=['PUT'])
def update_course(cid):
    admin, err, code = require_admin()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    conn.execute(
        "UPDATE courses SET title=?,description=?,emoji=?,color=?,tag=? WHERE id=?",
        (data['title'], data.get('description',''), data.get('emoji','📚'),
         data.get('color','#4f8ef7'), data.get('tag',''), cid)
    )
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/courses/<int:cid>', methods=['DELETE'])
def delete_course(cid):
    admin, err, code = require_admin()
    if err: return err, code
    conn = get_db()
    conn.execute("DELETE FROM courses WHERE id=?", (cid,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

# ──────────────────────────────────────────────
# VIDEOS
# ──────────────────────────────────────────────
@app.route('/api/courses/<int:cid>/videos', methods=['GET'])
def list_videos(cid):
    user, err, code = require_auth()
    if err: return err, code
    conn = get_db()
    videos = conn.execute("SELECT * FROM videos WHERE course_id=? ORDER BY order_num", (cid,)).fetchall()
    result = []
    for v in videos:
        vd = dict(v)
        if user['role'] == 'pupil':
            prog = conn.execute(
                "SELECT done FROM progress WHERE user_id=? AND video_id=?", (user['id'], v['id'])
            ).fetchone()
            vd['done'] = bool(prog and prog['done'])
        result.append(vd)
    conn.close()
    return jsonify(result)

@app.route('/api/videos', methods=['POST'])
def create_video():
    admin, err, code = require_admin()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    conn.execute(
        "INSERT INTO videos (course_id,title,url,duration,order_num) VALUES (?,?,?,?,?)",
        (data['course_id'], data['title'], data.get('url',''), data.get('duration','0:00'), data.get('order_num',0))
    )
    conn.commit()
    row = conn.execute("SELECT * FROM videos ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    return jsonify(dict(row)), 201

@app.route('/api/videos/<int:vid>', methods=['DELETE'])
def delete_video(vid):
    admin, err, code = require_admin()
    if err: return err, code
    conn = get_db()
    conn.execute("DELETE FROM videos WHERE id=?", (vid,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/progress', methods=['POST'])
def mark_progress():
    user, err, code = require_auth()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    conn.execute(
        "INSERT INTO progress (user_id,video_id,done) VALUES (?,?,1) ON CONFLICT(user_id,video_id) DO UPDATE SET done=1, updated_at=datetime('now')",
        (user['id'], data['video_id'])
    )
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

# ──────────────────────────────────────────────
# TASKS
# ──────────────────────────────────────────────
@app.route('/api/tasks', methods=['GET'])
def list_tasks():
    user, err, code = require_auth()
    if err: return err, code
    conn = get_db()
    tasks = conn.execute(
        """SELECT t.*, c.title as course_title, c.emoji as course_emoji
           FROM tasks t LEFT JOIN courses c ON c.id=t.course_id ORDER BY t.id"""
    ).fetchall()
    result = []
    for t in tasks:
        td = dict(t)
        if user['role'] == 'pupil':
            sub = conn.execute(
                "SELECT * FROM submissions WHERE task_id=? AND user_id=?", (t['id'], user['id'])
            ).fetchone()
            td['submission'] = dict(sub) if sub else None
        else:
            subs = conn.execute(
                "SELECT COUNT(*) as cnt FROM submissions WHERE task_id=?", (t['id'],)
            ).fetchone()
            td['submission_count'] = subs['cnt']
        result.append(td)
    conn.close()
    return jsonify(result)

@app.route('/api/tasks', methods=['POST'])
def create_task():
    admin, err, code = require_admin()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    conn.execute(
        "INSERT INTO tasks (title,description,course_id,deadline,max_score) VALUES (?,?,?,?,?)",
        (data['title'], data.get('description',''), data.get('course_id'), data.get('deadline'), data.get('max_score',100))
    )
    conn.commit()
    row = conn.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    return jsonify(dict(row)), 201

@app.route('/api/tasks/<int:tid>', methods=['DELETE'])
def delete_task(tid):
    admin, err, code = require_admin()
    if err: return err, code
    conn = get_db()
    conn.execute("DELETE FROM tasks WHERE id=?", (tid,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

# ──────────────────────────────────────────────
# SUBMISSIONS
# ──────────────────────────────────────────────
@app.route('/api/submissions', methods=['POST'])
def submit_task():
    user, err, code = require_auth()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM submissions WHERE task_id=? AND user_id=?", (data['task_id'], user['id'])
    ).fetchone()
    if existing:
        conn.close()
        return jsonify({'error': 'Аллакай супоридаед'}), 400
    conn.execute(
        "INSERT INTO submissions (task_id,user_id,answer,file_name) VALUES (?,?,?,?)",
        (data['task_id'], user['id'], data.get('answer',''), data.get('file_name',''))
    )
    conn.commit()
    row = conn.execute("SELECT * FROM submissions ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    return jsonify(dict(row)), 201

@app.route('/api/submissions', methods=['GET'])
def list_submissions():
    admin, err, code = require_admin()
    if err: return err, code
    conn = get_db()
    rows = conn.execute(
        """SELECT s.*, u.name as user_name, t.title as task_title
           FROM submissions s
           JOIN users u ON u.id=s.user_id
           JOIN tasks t ON t.id=s.task_id
           ORDER BY s.submitted_at DESC"""
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/submissions/<int:sid>/grade', methods=['PUT'])
def grade_submission(sid):
    admin, err, code = require_admin()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    conn.execute(
        "UPDATE submissions SET score=?,feedback=?,status='graded',graded_at=datetime('now') WHERE id=?",
        (data['score'], data.get('feedback',''), sid)
    )
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

# ──────────────────────────────────────────────
# TESTS
# ──────────────────────────────────────────────
@app.route('/api/tests', methods=['GET'])
def list_tests():
    user, err, code = require_auth()
    if err: return err, code
    conn = get_db()
    tests = conn.execute(
        "SELECT t.*, c.title as course_title FROM tests t LEFT JOIN courses c ON c.id=t.course_id ORDER BY t.id"
    ).fetchall()
    result = []
    for t in tests:
        td = dict(t)
        q_count = conn.execute("SELECT COUNT(*) as cnt FROM questions WHERE test_id=?", (t['id'],)).fetchone()
        td['question_count'] = q_count['cnt']
        if user['role'] == 'pupil':
            best = conn.execute(
                "SELECT MAX(score) as best FROM results WHERE test_id=? AND user_id=?", (t['id'], user['id'])
            ).fetchone()
            td['best_score'] = best['best']
        result.append(td)
    conn.close()
    return jsonify(result)

@app.route('/api/tests', methods=['POST'])
def create_test():
    admin, err, code = require_admin()
    if err: return err, code
    data = request.json or {}
    conn = get_db()
    conn.execute(
        "INSERT INTO tests (title,course_id,time_limit) VALUES (?,?,?)",
        (data['title'], data.get('course_id'), data.get('time_limit', 600))
    )
    tid = conn.execute("SELECT last_insert_rowid() as id").fetchone()['id']
    for i, q in enumerate(data.get('questions', [])):
        conn.execute(
            "INSERT INTO questions (test_id,text,options,correct,order_num) VALUES (?,?,?,?,?)",
            (tid, q['text'], json.dumps(q['options']), q['correct'], i)
        )
    conn.commit()
    conn.close()
    return jsonify({'id': tid}), 201

@app.route('/api/tests/<int:tid>', methods=['DELETE'])
def delete_test(tid):
    admin, err, code = require_admin()
    if err: return err, code
    conn = get_db()
    conn.execute("DELETE FROM tests WHERE id=?", (tid,))
    