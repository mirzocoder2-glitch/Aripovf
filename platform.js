/**
 * platform.js — CodeAcademy TJ
 * Ҳамаи маълумотро аз Flask API мегирад (localStorage нест).
 */

const API = 'http://localhost:5000/api';

// ──────────────────────────────────────────────
// TOKEN HELPERS
// ──────────────────────────────────────────────
const _token = {
  get()  { return sessionStorage.getItem('ca_token') || localStorage.getItem('ca_token'); },
  set(t) { localStorage.setItem('ca_token', t); sessionStorage.setItem('ca_token', t); },
  clear(){ localStorage.removeItem('ca_token'); sessionStorage.removeItem('ca_token');
           localStorage.removeItem('ca_me');    sessionStorage.removeItem('ca_me'); }
};

const _me = {
  get()  { try { return JSON.parse(localStorage.getItem('ca_me') || 'null'); } catch(e){ return null; } },
  set(u) { localStorage.setItem('ca_me', JSON.stringify(u)); }
};

// ──────────────────────────────────────────────
// HTTP HELPERS
// ──────────────────────────────────────────────
async function apiFetch(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json' };
  const token = _token.get();
  if (token) headers['Authorization'] = 'Bearer ' + token;
  const res = await fetch(API + path, { ...opts, headers: { ...headers, ...opts.headers } });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw { status: res.status, error: data.error || 'Хатогӣ' };
  return data;
}

const GET  = (path) => apiFetch(path);
const POST = (path, body) => apiFetch(path, { method: 'POST', body: JSON.stringify(body) });
const PUT  = (path, body) => apiFetch(path, { method: 'PUT',  body: JSON.stringify(body) });
const DEL  = (path) => apiFetch(path, { method: 'DELETE' });

// ──────────────────────────────────────────────
// AUTH
// ──────────────────────────────────────────────
const Auth = {
  async login(username, password, role) {
    const data = await POST('/login', { username, password, role });
    _token.set(data.token);
    _me.set(data.user);
    return data.user;
  },

  async logout() {
    try { await POST('/logout', {}); } catch(e) {}
    _token.clear();
    window.location.href = 'login.html';
  },

  getCurrent() { return _me.get(); },

  require() {
    const user = _me.get();
    if (!user || !_token.get()) { window.location.href = 'login.html'; return null; }
    return user;
  },

  requirePupil() {
    const user = this.require();
    if (!user) return null;
    if (user.role !== 'pupil') { window.location.href = 'admin.html'; return null; }
    return user;
  },

  requireAdmin() {
    const user = this.require();
    if (!user) return null;
    if (user.role !== 'admin') { window.location.href = 'pupil.html'; return null; }
    return user;
  }
};

// ──────────────────────────────────────────────
// DB  (API wrapper — frontend-га localStorage DB кор мекард)
// ──────────────────────────────────────────────
const DB = {
  // COURSES
  getCourses: ()           => GET('/courses'),
  createCourse: (d)        => POST('/courses', d),
  updateCourse: (id, d)    => PUT(`/courses/${id}`, d),
  deleteCourse: (id)       => DEL(`/courses/${id}`),

  // VIDEOS
  getVideos: (courseId)    => GET(`/courses/${courseId}/videos`),
  createVideo: (d)         => POST('/videos', d),
  deleteVideo: (id)        => DEL(`/videos/${id}`),
  markProgress: (videoId)  => POST('/progress', { video_id: videoId }),

  // TASKS
  getTasks: ()             => GET('/tasks'),
  createTask: (d)          => POST('/tasks', d),
  deleteTask: (id)         => DEL(`/tasks/${id}`),
  submitTask: (d)          => POST('/submissions', d),
  getSubmissions: ()       => GET('/submissions'),
  gradeSubmission: (id, d) => PUT(`/submissions/${id}/grade`, d),

  // TESTS
  getTests: ()             => GET('/tests'),
  createTest: (d)          => POST('/tests', d),
  deleteTest: (id)         => DEL(`/tests/${id}`),
  getQuestions: (testId)   => GET(`/tests/${testId}/questions`),
  submitTest: (testId, d)  => POST(`/tests/${testId}/submit`, d),

  // RESULTS
  getResults: ()           => GET('/results'),

  // SCHEDULE
  getSchedule: ()          => GET('/schedule'),
  createSchedule: (d)      => POST('/schedule', d),
  deleteSchedule: (id)     => DEL(`/schedule/${id}`),

  // USERS
  getUsers: ()             => GET('/users'),
  createUser: (d)          => POST('/users', d),
  deleteUser: (id)         => DEL(`/users/${id}`),

  // MESSAGES
  getMessages: (partnerId) => GET(`/messages/${partnerId}`),
  sendMessage: (toId, body)=> POST('/messages', { to_id: toId, body }),
  getChatPartners: ()      => GET('/chat/partners'),

  // RATING
  getRating: ()            => GET('/rating'),

  // CERTIFICATES
  getCertificates: ()      => GET('/certificates'),
  issueCertificate: (cid)  => POST('/certificates', { course_id: cid }),

  // STATS
  getStats: ()             => GET('/stats'),
};

// ──────────────────────────────────────────────
// UTILITY
// ──────────────────────────────────────────────
function initials(name = '') {
  return name.split(' ').slice(0, 2).map(w => w[0] || '').join('').toUpperCase() || '??';
}

function formatDate(str) {
  if (!str) return '—';
  return new Date(str).toLocaleDateString('tg-TJ', { day:'2-digit', month:'short', year:'numeric' });
}

function timeAgo(str) {
  if (!str) return '';
  const diff = Date.now() - new Date(str).getTime();
  const m = Math.floor(diff / 60000);
  if (m < 1) return 'Ҳозир';
  if (m < 60) return `${m} дақ.`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h} соат`;
  return `${Math.floor(h / 24)} рӯз`;
}

// Modal helpers (used across pages)
function openModal(id)  { document.getElementById(id)?.classList.add('open'); }
function closeModal(id) { document.getElementById(id)?.classList.remove('open'); }
document.addEventListener('click', (e) => {
  if (e.target.classList.contains('modal-overlay')) e.target.classList.remove('open');
});

// Toast notification
function toast(msg, type = 'success') {
  const t = document.createElement('div');
  t.className = 'toast toast-' + type;
  t.textContent = msg;
  t.style.cssText = `position:fixed;bottom:24px;right:24px;z-index:9999;padding:12px 18px;
    border-radius:10px;font-size:13px;font-weight:600;font-family:'Sora',sans-serif;
    background:${type==='error'?'#ef4444':type==='warn'?'#f59e0b':'#10b981'};color:#fff;
    box-shadow:0 8px 24px rgba(0,0,0,.35);animation:toastIn .25s ease;`;
  document.head.insertAdjacentHTML('beforeend',
    '<style>@keyframes toastIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}</style>');
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 3200);
}
