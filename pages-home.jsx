// Login, dashboard and the student registry
import { api, fmtDateTime, pct, qs, statusTone } from './api';
import { StudentDetail } from './components';
import { Avatar, Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, Modal, PageHeader, Pagination, Select, Skeleton, StatCard, TableSkeleton, useAuth, useToast } from './ui';
import { AlertTriangle, ArrowRight, BrainCircuit, CalendarCheck, CheckCircle2, Filter, Fingerprint, KeyRound, Loader2, Lock, Mail, Plus, RefreshCw, ScanFace, Search, ShieldCheck, Sparkles, Trash2, TrendingUp, UserPlus, UserX, Users } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

// ─── pages/Login.jsx ───
const HIGHLIGHTS = [
  { icon: ScanFace, title: 'Face-based check-in', text: 'Cosine-similarity matching with a configurable confidence threshold and duplicate protection.' },
  { icon: ShieldCheck, title: 'Consent-first biometrics', text: 'Templates are only stored after consent, and can be deleted at any time.' },
  { icon: Sparkles, title: 'Real ML evaluation', text: 'KNN and SVM identification plus Random Forest forecasting, scored on held-out data.' },
];

export function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [form, setForm] = useState({ email: '', password: '' });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [resetOpen, setResetOpen] = useState(false);
  const [resetStage, setResetStage] = useState('request');
  const [resetEmail, setResetEmail] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [resetBusy, setResetBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await login(form.email.trim(), form.password);
      navigate('/', { replace: true });
    } catch (err) {
      setError(err.message || 'Sign-in failed');
    } finally {
      setLoading(false);
    }
  };

  const requestReset = async () => {
    setResetBusy(true);
    try {
      const res = await api.post('/auth/forgot-password', { email: resetEmail.trim() });
      if (res.reset_token) {
        setResetToken(res.reset_token);
        setResetStage('confirm');
        toast.info('Development mode: the reset token was returned directly instead of being emailed.');
      } else {
        toast.success(res.detail);
        setResetOpen(false);
      }
    } catch (err) {
      toast.error(err.message);
    } finally {
      setResetBusy(false);
    }
  };

  const confirmReset = async () => {
    setResetBusy(true);
    try {
      await api.post('/auth/reset-password', { token: resetToken, new_password: newPassword });
      toast.success('Password updated. Sign in with your new password.');
      setResetOpen(false);
      setResetStage('request');
      setResetToken('');
      setNewPassword('');
      setForm((f) => ({ ...f, email: resetEmail }));
    } catch (err) {
      toast.error(err.message);
    } finally {
      setResetBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      {/* brand panel */}
      <div className="relative hidden overflow-hidden bg-[#070b16] p-10 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="pointer-events-none absolute -left-24 top-10 h-80 w-80 rounded-full bg-brand-600/30 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 right-0 h-96 w-96 rounded-full bg-violet-600/20 blur-3xl" />
        <div className="relative">
          <div className="flex items-center gap-2.5">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-brand-500 to-violet-500 shadow-glow">
              <ScanFace size={20} />
            </span>
            <div>
              <p className="text-sm font-semibold tracking-tight">SmartAttend AI</p>
              <p className="text-[10.5px] uppercase tracking-[0.16em] text-white/50">Attendance intelligence platform</p>
            </div>
          </div>
          <h1 className="mt-12 max-w-md text-3xl font-semibold leading-tight tracking-tight">
            Attendance that verifies itself — and explains every decision.
          </h1>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-white/60">
            Role-based dashboards, real face embeddings, a full audit trail, and machine-learning models you can inspect
            down to the confusion matrix.
          </p>
        </div>

        <div className="relative mt-12 space-y-4">
          {HIGHLIGHTS.map(({ icon: Icon, title, text }) => (
            <div key={title} className="flex gap-3 rounded-xl border border-white/10 bg-white/[0.04] p-3.5 backdrop-blur">
              <span className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white/10">
                <Icon size={16} />
              </span>
              <div>
                <p className="text-[13px] font-semibold">{title}</p>
                <p className="mt-0.5 text-xs leading-relaxed text-white/55">{text}</p>
              </div>
            </div>
          ))}
        </div>

        <p className="relative mt-10 text-[11px] text-white/35">
          Biometric data stays inside your deployment. Consent is recorded before enrollment.
        </p>
      </div>

      {/* form panel */}
      <div className="flex items-center justify-center px-5 py-10 sm:px-10">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <span className="grid h-11 w-11 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-violet-500 text-white shadow-glow">
              <ScanFace size={20} />
            </span>
            <p className="mt-3 text-lg font-semibold tracking-tight text-slate-900 dark:text-white">SmartAttend AI</p>
          </div>

          <h2 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-white">Sign in</h2>
          <p className="mt-1 text-sm muted">Admin, teacher and student accounts use the same form.</p>

          <form onSubmit={submit} className="mt-6 space-y-4">
            <Field label="Email address">
              <div className="relative">
                <Mail size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <Input
                  type="email"
                  required
                  autoComplete="username"
                  placeholder="you@institute.edu"
                  className="pl-9"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                />
              </div>
            </Field>

            <Field label="Password">
              <div className="relative">
                <Lock size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <Input
                  type="password"
                  required
                  autoComplete="current-password"
                  placeholder="••••••••"
                  className="pl-9"
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                />
              </div>
            </Field>

            {error ? <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-[13px] font-medium text-rose-600 dark:text-rose-400">{error}</p> : null}

            <Button type="submit" className="w-full" loading={loading}>
              Sign in <ArrowRight size={16} />
            </Button>
          </form>

          <button
            onClick={() => setResetOpen(true)}
            className="mt-4 inline-flex items-center gap-1.5 text-[13px] font-medium text-brand-600 hover:underline dark:text-brand-300"
          >
            <KeyRound size={14} /> Forgot password?
          </button>

          <div className="mt-8 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 text-xs leading-relaxed muted dark:border-white/10 dark:bg-white/[0.03]">
            <p className="mb-1 flex items-center gap-1.5 font-semibold text-slate-600 dark:text-slate-300">
              <Fingerprint size={13} /> First run?
            </p>
            Create the first admin with <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] dark:bg-white/10">python -m app.db.init_db</code>, then
            sign in with the credentials from your <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-[11px] dark:bg-white/10">.env</code>.
          </div>
        </div>
      </div>

      <Modal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        title="Reset your password"
        description="We issue a short-lived, single-purpose reset token."
        size="sm"
        footer={
          resetStage === 'request' ? (
            <Button onClick={requestReset} loading={resetBusy}>
              Send reset token
            </Button>
          ) : (
            <Button onClick={confirmReset} loading={resetBusy} disabled={newPassword.length < 8}>
              Update password
            </Button>
          )
        }
      >
        {resetStage === 'request' ? (
          <Field label="Account email" hint="The response is identical whether or not the account exists.">
            <Input type="email" value={resetEmail} onChange={(e) => setResetEmail(e.target.value)} placeholder="you@institute.edu" />
          </Field>
        ) : (
          <div className="space-y-4">
            <Field label="Reset token (dev mode)">
              <Input value={resetToken} onChange={(e) => setResetToken(e.target.value)} className="font-mono text-[11px]" />
            </Field>
            <Field label="New password" hint="At least 8 characters with a letter and a digit.">
              <Input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
            </Field>
          </div>
        )}
        {resetBusy ? (
          <p className="mt-3 flex items-center gap-2 text-xs muted">
            <Loader2 size={12} className="animate-spin" /> Working…
          </p>
        ) : null}
      </Modal>
    </div>
  );
}

// ─── pages/Dashboard.jsx ───
const TOOLTIP_STYLE = {
  contentStyle: { background: 'rgba(15,23,42,0.92)', border: 'none', borderRadius: 12, color: '#fff', fontSize: 12 },
  labelStyle: { color: '#cbd5e1', fontSize: 11 },
};

export function Dashboard() {
  const { user, isAdmin } = useAuth();
  const toast = useToast();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(
    async (quiet) => {
      if (quiet) setRefreshing(true);
      else setLoading(true);
      try {
        const res = await api.get('/analytics/overview?days=14');
        setData(res);
      } catch (err) {
        toast.error(err.message);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [toast],
  );

  useEffect(() => {
    load(false);
  }, [load]);

  const trend = (data?.trend || []).map((p) => ({
    ...p,
    label: new Date(p.date).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }),
  }));

  return (
    <div>
      <PageHeader
        title={`Welcome back, ${(user?.full_name || '').replace(/^(dr|prof|mr|mrs|ms)\.?\s+/i, '').split(' ')[0] || 'there'}`}
        subtitle="Live attendance, model performance and cohort health at a glance."
        actions={
          <Button variant="secondary" icon={RefreshCw} onClick={() => load(true)} loading={refreshing}>
            Refresh
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Present today" value={data?.present_today ?? '—'} hint={`${data?.late_today ?? 0} late arrivals`} icon={CheckCircle2} tone="emerald" loading={loading} />
        <StatCard label="Absent today" value={data?.absent_today ?? '—'} hint={`${data?.unmarked_today ?? 0} not marked yet`} icon={UserX} tone="rose" loading={loading} />
        <StatCard label="Attendance today" value={pct(data?.attendance_percentage_today)} hint={`30-day average ${pct(data?.attendance_percentage_30d)}`} icon={TrendingUp} tone="brand" loading={loading} />
        <StatCard label="Registered students" value={data?.total_students ?? '—'} hint={`${data?.enrolled_faces ?? 0} with face templates`} icon={Users} tone="violet" loading={loading} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <div className="mb-4 flex items-start justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Attendance trend</h2>
              <p className="text-xs muted">Daily present, late and absent counts over the last 14 days</p>
            </div>
            <Badge className="bg-brand-500/10 text-brand-600 dark:text-brand-300">14 days</Badge>
          </div>
          {loading ? (
            <Skeleton className="h-[260px] w-full" />
          ) : (
            <div className="h-[260px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trend} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                  <defs>
                    <linearGradient id="presentFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#3f63f5" stopOpacity={0.45} />
                      <stop offset="100%" stopColor="#3f63f5" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="absentFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#f43f5e" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="#f43f5e" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
                  <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={44} />
                  <Tooltip {...TOOLTIP_STYLE} />
                  <Area type="monotone" dataKey="present" name="Present" stroke="#3f63f5" strokeWidth={2} fill="url(#presentFill)" />
                  <Area type="monotone" dataKey="absent" name="Absent" stroke="#f43f5e" strokeWidth={1.6} fill="url(#absentFill)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card>
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Department attendance</h2>
            <p className="text-xs muted">Present today vs enrolled students</p>
          </div>
          {loading ? (
            <Skeleton className="h-[260px] w-full" />
          ) : data?.departments?.length ? (
            <div className="h-[260px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.departments} margin={{ top: 4, right: 4, left: -22, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                  <XAxis dataKey="department" tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} tickFormatter={(v) => v.split(' ')[0].slice(0, 8)} />
                  <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={44} />
                  <Tooltip {...TOOLTIP_STYLE} />
                  <Bar dataKey="students" name="Students" radius={[5, 5, 0, 0]} fill="rgba(148,163,184,0.35)" />
                  <Bar dataKey="present_today" name="Present" radius={[5, 5, 0, 0]}>
                    {data.departments.map((entry, i) => (
                      <Cell key={entry.department} fill={['#3f63f5', '#7c3aed', '#0ea5e9', '#10b981', '#f59e0b'][i % 5]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No departments yet" message="Create departments to see cohort comparisons." />
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Recent activity</h2>
              <p className="text-xs muted">Latest attendance events across all classes</p>
            </div>
            <Link to="/attendance" className="text-[13px] font-medium text-brand-600 hover:underline dark:text-brand-300">
              View all
            </Link>
          </div>
          {loading ? (
            <div className="space-y-2">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-11 w-full" />
              ))}
            </div>
          ) : data?.recent_activity?.length ? (
            <ul className="divide-y divide-slate-100 dark:divide-white/5">
              {data.recent_activity.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-100">{item.student_name}</p>
                    <p className="text-[11px] muted">
                      {item.roll_number} · {item.method === 'face' ? `face ${((item.confidence || 0) * 100).toFixed(1)}%` : item.method} · {fmtDateTime(item.marked_at)}
                    </p>
                  </div>
                  <Badge className={statusTone(item.status)}>{item.status}</Badge>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState icon={CalendarCheck} title="No attendance yet" message="Mark attendance manually or start a face-attendance session." action={<Link to="/recognition" className="btn-primary">Start face attendance</Link>} />
          )}
        </Card>

        <div className="space-y-4">
          <Card>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Model performance</h2>
              <Link to="/ml" className="text-[13px] font-medium text-brand-600 hover:underline dark:text-brand-300">
                ML Studio
              </Link>
            </div>
            {loading ? (
              <Skeleton className="h-24 w-full" />
            ) : data?.model_metrics?.length ? (
              <ul className="space-y-2.5">
                {data.model_metrics.slice(0, 4).map((m) => (
                  <li key={m.id} className="flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-[13px] font-medium text-slate-800 dark:text-slate-100">{m.name}</p>
                      <p className="text-[11px] muted">{m.algorithm}</p>
                    </div>
                    <div className="text-right">
                      <p className="font-mono text-[13px] font-semibold text-slate-800 dark:text-slate-100">
                        {m.accuracy != null ? `${(m.accuracy * 100).toFixed(1)}%` : m.task === 'anomaly' ? 'flagged' : '—'}
                      </p>
                      <p className="text-[10px] uppercase tracking-wide text-slate-400">
                        {m.accuracy != null ? 'accuracy' : m.task === 'anomaly' ? 'for review' : 'metric'}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState icon={BrainCircuit} title="No models trained" message="Train the identification and forecasting models from ML Studio." />
            )}
          </Card>

          <Card>
            <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">Action items</h2>
            <ul className="space-y-2 text-[13px]">
              <li className="flex items-start gap-2 rounded-lg bg-amber-500/10 px-3 py-2 text-amber-700 dark:text-amber-300">
                <AlertTriangle size={15} className="mt-0.5 shrink-0" />
                <span>
                  {data?.low_attendance_count ?? 0} student(s) below the 75% attendance line.{' '}
                  <Link to="/analytics" className="font-semibold underline">
                    Review
                  </Link>
                </span>
              </li>
              <li className="flex items-start gap-2 rounded-lg bg-slate-500/10 px-3 py-2 text-slate-600 dark:text-slate-300">
                <ScanFace size={15} className="mt-0.5 shrink-0" />
                <span>
                  {data?.students_without_faces ?? 0} active student(s) have no face template.{' '}
                  <Link to="/students" className="font-semibold underline">
                    Enroll
                  </Link>
                </span>
              </li>
              {isAdmin ? (
                <li className="flex items-start gap-2 rounded-lg bg-brand-500/10 px-3 py-2 text-brand-700 dark:text-brand-300">
                  <BrainCircuit size={15} className="mt-0.5 shrink-0" />
                  <span>
                    {data?.anomalies_open ?? 0} attendance anomaly flag(s) from the last model run.{' '}
                    <Link to="/ml" className="font-semibold underline">
                      Inspect
                    </Link>
                  </span>
                </li>
              ) : null}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}

// ─── pages/Students.jsx ───
const EMPTY_FORM = {
  student_id: '',
  roll_number: '',
  full_name: '',
  email: '',
  phone: '',
  department_id: '',
  class_name: '',
  year: 1,
  create_login: false,
  password: '',
};

export function Students() {
  const { isStaff, isAdmin } = useAuth();
  const toast = useToast();

  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState({ total: 0, page: 1, pages: 1 });
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [debounced, setDebounced] = useState('');
  const [departmentId, setDepartmentId] = useState('');
  const [className, setClassName] = useState('');
  const [consent, setConsent] = useState('');
  const [page, setPage] = useState(1);

  const [departments, setDepartments] = useState([]);
  const [classes, setClasses] = useState([]);

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [detailId, setDetailId] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setDebounced(query.trim()), 350);
    return () => clearTimeout(t);
  }, [query]);

  useEffect(() => {
    api.get('/departments').then(setDepartments).catch(() => {});
    api.get('/students/classes').then(setClasses).catch(() => {});
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get(
        `/students${qs({ q: debounced, department_id: departmentId, class_name: className, consent, page, page_size: 20 })}`,
      );
      setRows(res.items);
      setMeta({ total: res.total, page: res.page, pages: res.pages });
    } catch (err) {
      toast.error(err.message);
    } finally {
      setLoading(false);
    }
  }, [debounced, departmentId, className, consent, page, toast]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    setPage(1);
  }, [debounced, departmentId, className, consent]);

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        student_id: form.student_id.trim(),
        roll_number: form.roll_number.trim(),
        full_name: form.full_name.trim(),
        email: form.email.trim() || null,
        phone: form.phone.trim() || null,
        department_id: form.department_id ? Number(form.department_id) : null,
        class_name: form.class_name.trim(),
        year: Number(form.year),
      };
      if (form.create_login) {
        payload.create_login = true;
        if (form.password) payload.password = form.password;
      }
      const created = await api.post('/students', payload);
      toast.success(`${created.full_name} registered. Record consent before capturing face samples.`);
      setCreateOpen(false);
      setForm(EMPTY_FORM);
      setPage(1);
      load();
      setDetailId(created.id);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  const removeStudent = async () => {
    setDeleting(true);
    try {
      await api.del(`/students/${deleteTarget.id}`);
      toast.success(`${deleteTarget.full_name} and all biometric templates were deleted.`);
      setDeleteTarget(null);
      load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setDeleting(false);
    }
  };

  const activeFilters = useMemo(() => [departmentId, className, consent].filter(Boolean).length, [departmentId, className, consent]);

  return (
    <div>
      <PageHeader
        title="Students"
        subtitle="Registry, consent status and biometric enrollment."
        actions={
          <>
            <Button variant="secondary" icon={RefreshCw} onClick={load} loading={loading}>
              Refresh
            </Button>
            {isStaff ? (
              <Button icon={Plus} onClick={() => setCreateOpen(true)}>
                Add student
              </Button>
            ) : null}
          </>
        }
      />

      <Card className="mb-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
          <div className="flex-1">
            <label className="label">Search</label>
            <div className="relative">
              <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <Input
                className="pl-9"
                placeholder="Name, roll number, student ID or email"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          </div>
          <Field label="Department" className="lg:w-56">
            <Select value={departmentId} onChange={(e) => setDepartmentId(e.target.value)}>
              <option value="">All departments</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code} — {d.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Class" className="lg:w-40">
            <Select value={className} onChange={(e) => setClassName(e.target.value)}>
              <option value="">All classes</option>
              {classes.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Consent" className="lg:w-40">
            <Select value={consent} onChange={(e) => setConsent(e.target.value)}>
              <option value="">Any</option>
              <option value="granted">Granted</option>
              <option value="pending">Pending</option>
              <option value="revoked">Revoked</option>
            </Select>
          </Field>
        </div>
        {activeFilters ? (
          <div className="mt-3 flex items-center gap-2 text-xs muted">
            <Filter size={13} /> {activeFilters} filter(s) active
            <button
              className="font-medium text-brand-600 hover:underline dark:text-brand-300"
              onClick={() => {
                setDepartmentId('');
                setClassName('');
                setConsent('');
              }}
            >
              Clear
            </button>
          </div>
        ) : null}
      </Card>

      <div className="surface overflow-hidden">
        {loading ? (
          <TableSkeleton rows={8} cols={6} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={Users}
            title="No students found"
            message={debounced || activeFilters ? 'Try a different search or clear the filters.' : 'Register your first student to start taking attendance.'}
            action={
              isStaff ? (
                <Button icon={UserPlus} onClick={() => setCreateOpen(true)}>
                  Add student
                </Button>
              ) : null
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="border-b border-slate-200 bg-slate-50/60 dark:border-white/5 dark:bg-white/[0.02]">
                <tr>
                  <th className="th">Student</th>
                  <th className="th">Roll no</th>
                  <th className="th">Class</th>
                  <th className="th">Department</th>
                  <th className="th">Consent</th>
                  <th className="th">Face samples</th>
                  <th className="th">Attendance</th>
                  <th className="th text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((s) => (
                  <tr key={s.id} className="row-hover cursor-pointer" onClick={() => setDetailId(s.id)}>
                    <td className="td">
                      <div className="flex items-center gap-2.5">
                        <Avatar name={s.full_name} />
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-800 dark:text-slate-100">{s.full_name}</p>
                          <p className="truncate text-[11px] muted">{s.email || s.student_id}</p>
                        </div>
                      </div>
                    </td>
                    <td className="td font-mono text-[13px]">{s.roll_number}</td>
                    <td className="td">{s.class_name}</td>
                    <td className="td text-[13px]">{s.department_name || '—'}</td>
                    <td className="td">
                      <Badge
                        className={
                          s.consent_status === 'granted'
                            ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                            : s.consent_status === 'revoked'
                              ? 'bg-rose-500/10 text-rose-600 dark:text-rose-400'
                              : 'bg-amber-500/10 text-amber-600 dark:text-amber-400'
                        }
                      >
                        {s.consent_status}
                      </Badge>
                    </td>
                    <td className="td">
                      <span className={s.face_samples ? 'font-medium text-slate-800 dark:text-slate-100' : 'muted'}>{s.face_samples}</span>
                    </td>
                    <td className="td">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
                          <div
                            className="h-full rounded-full bg-brand-500"
                            style={{ width: `${Math.min(s.attendance_percentage || 0, 100)}%` }}
                          />
                        </div>
                        <span className="text-[12px] muted">{pct(s.attendance_percentage)}</span>
                      </div>
                    </td>
                    <td className="td text-right">
                      <div className="flex justify-end gap-1" onClick={(e) => e.stopPropagation()}>
                        <Button variant="ghost" size="sm" onClick={() => setDetailId(s.id)}>
                          Open
                        </Button>
                        {isAdmin ? (
                          <Button variant="ghost" size="sm" icon={Trash2} onClick={() => setDeleteTarget(s)} aria-label="Delete student" />
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={meta.page} pages={meta.pages} total={meta.total} pageSize={20} onPage={setPage} />
      </div>

      {/* create modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Register student"
        description="Face samples are captured separately, after consent is recorded."
        size="lg"
        footer={
          <>
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button onClick={submit} loading={saving} type="submit" form="student-form">
              Save student
            </Button>
          </>
        }
      >
        <form id="student-form" onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name" className="sm:col-span-2">
            <Input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="Aarav Sharma" />
          </Field>
          <Field label="Student ID" hint="Institution identifier, e.g. STU22101">
            <Input required value={form.student_id} onChange={(e) => setForm({ ...form, student_id: e.target.value })} placeholder="STU22101" />
          </Field>
          <Field label="Roll number">
            <Input required value={form.roll_number} onChange={(e) => setForm({ ...form, roll_number: e.target.value })} placeholder="22101" />
          </Field>
          <Field label="Email" hint="Required only if you create a student login">
            <Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="student@institute.edu" />
          </Field>
          <Field label="Phone">
            <Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="9876543210" />
          </Field>
          <Field label="Department">
            <Select value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
              <option value="">Unassigned</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code} — {d.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Class">
            <Input required value={form.class_name} onChange={(e) => setForm({ ...form, class_name: e.target.value })} placeholder="TY-A" />
          </Field>
          <Field label="Year">
            <Select value={form.year} onChange={(e) => setForm({ ...form, year: e.target.value })}>
              {[1, 2, 3, 4, 5].map((y) => (
                <option key={y} value={y}>
                  Year {y}
                </option>
              ))}
            </Select>
          </Field>

          <div className="sm:col-span-2 rounded-xl border border-slate-200 p-3.5 dark:border-white/10">
            <label className="flex items-start gap-2.5 text-sm">
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                checked={form.create_login}
                onChange={(e) => setForm({ ...form, create_login: e.target.checked })}
              />
              <span>
                <span className="font-medium text-slate-800 dark:text-slate-100">Create a student login</span>
                <span className="block text-xs muted">Requires an email. The password can be changed after first sign-in.</span>
              </span>
            </label>
            {form.create_login ? (
              <Field label="Temporary password" className="mt-3" hint="Leave blank to use the server default; the student will be prompted to change it.">
                <Input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="At least 8 characters" />
              </Field>
            ) : null}
          </div>
        </form>
      </Modal>

      <StudentDetail
        studentId={detailId}
        open={Boolean(detailId)}
        onClose={() => {
          setDetailId(null);
          load();
        }}
        departments={departments}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete student"
        message={`This permanently removes ${deleteTarget?.full_name || 'the student'}, all face templates, and every attendance record. This cannot be undone.`}
        confirmLabel="Delete permanently"
        danger
        loading={deleting}
        onConfirm={removeStudent}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
