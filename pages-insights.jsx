// Analytics, ML Studio, reports, audit log and settings
import { api, daysAgoISO, fmtDate, fmtDateTime, pct, qs, riskTone, todayISO } from './api';
import { Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, Modal, PageHeader, Pagination, Select, Skeleton, StatCard, TableSkeleton, Tabs, useAuth, useTheme, useToast } from './ui';
import { AlertTriangle, BrainCircuit, Building2, Database, Download, FileSpreadsheet, FileText, FileType2, Filter, Gauge, KeyRound, Moon, Play, Plus, Radar, RefreshCw, ScanFace, Search, ShieldCheck, Sparkles, Sun, Trash2, TrendingDown, TrendingUp, UserPlus, Users } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

// ─── pages/Analytics.jsx ───
const TOOLTIP_STYLE = {
  contentStyle: { background: 'rgba(15,23,42,0.92)', border: 'none', borderRadius: 12, color: '#fff', fontSize: 12 },
  labelStyle: { color: '#cbd5e1', fontSize: 11 },
};

export function Analytics() {
  const toast = useToast();
  const [tab, setTab] = useState('cohort');
  const [days, setDays] = useState(30);
  const [threshold, setThreshold] = useState(75);
  const [loading, setLoading] = useState(true);

  const [trend, setTrend] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [low, setLow] = useState([]);
  const [anomalies, setAnomalies] = useState([]);
  const [anomalyError, setAnomalyError] = useState('');
  const [students, setStudents] = useState([]);
  const [selectedStudent, setSelectedStudent] = useState('');
  const [studentStats, setStudentStats] = useState(null);
  const [studentLoading, setStudentLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [t, d, l] = await Promise.all([
        api.get(`/analytics/trends${qs({ days })}`),
        api.get('/analytics/departments'),
        api.get(`/analytics/low-attendance${qs({ threshold, days })}`),
      ]);
      setTrend(t.map((p) => ({ ...p, label: new Date(p.date).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }) })));
      setDepartments(d);
      setLow(l);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setLoading(false);
    }
  }, [days, threshold, toast]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    api
      .get('/ml/anomalies')
      .then(setAnomalies)
      .catch((err) => setAnomalyError(err.message));
    api.get('/students?page_size=200').then((r) => setStudents(r.items)).catch(() => {});
  }, []);

  const loadStudent = async (id) => {
    setSelectedStudent(id);
    if (!id) {
      setStudentStats(null);
      return;
    }
    setStudentLoading(true);
    try {
      const res = await api.get(`/analytics/students/${id}${qs({ days })}`);
      setStudentStats({
        ...res,
        trend: res.trend.map((p) => ({ ...p, label: new Date(p.date).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }) })),
      });
    } catch (err) {
      toast.error(err.message);
    } finally {
      setStudentLoading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Analytics"
        subtitle="Trends, cohort comparisons, at-risk students and anomaly flags."
        actions={
          <>
            <Field label="" className="w-32">
              <Select value={days} onChange={(e) => setDays(Number(e.target.value))}>
                <option value={14}>14 days</option>
                <option value={30}>30 days</option>
                <option value={60}>60 days</option>
                <option value={90}>90 days</option>
              </Select>
            </Field>
            <Button variant="secondary" icon={RefreshCw} onClick={load} loading={loading}>
              Refresh
            </Button>
          </>
        }
      />

      <div className="mb-4">
        <Tabs
          tabs={[
            { value: 'cohort', label: 'Cohort' },
            { value: 'risk', label: `At risk (${low.length})` },
            { value: 'anomalies', label: `Anomalies (${anomalies.length})` },
            { value: 'student', label: 'Student drill-down' },
          ]}
          active={tab}
          onChange={setTab}
        />
      </div>

      {tab === 'cohort' ? (
        <div className="space-y-4">
          <Card>
            <div className="mb-3">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Attendance percentage</h2>
              <p className="text-xs muted">Late arrivals count as attended; percentages use recorded sessions only</p>
            </div>
            {loading ? (
              <Skeleton className="h-[280px] w-full" />
            ) : (
              <div className="h-[280px]">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={trend} margin={{ top: 6, right: 8, left: -20, bottom: 0 }}>
                    <defs>
                      <linearGradient id="pctFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#7c3aed" stopOpacity={0.4} />
                        <stop offset="100%" stopColor="#7c3aed" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={44} />
                    <Tooltip {...TOOLTIP_STYLE} formatter={(v) => [`${v}%`, 'Attendance']} />
                    <Area type="monotone" dataKey="percentage" stroke="#7c3aed" strokeWidth={2.2} fill="url(#pctFill)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">Department comparison</h2>
              {loading ? (
                <Skeleton className="h-[260px] w-full" />
              ) : departments.length ? (
                <div className="h-[260px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={departments} layout="vertical" margin={{ top: 4, right: 12, left: 8, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" horizontal={false} />
                      <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                      <YAxis type="category" dataKey="department" width={92} tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} tickFormatter={(v) => v.split(' ')[0]} />
                      <Tooltip {...TOOLTIP_STYLE} formatter={(v) => [`${v}%`, 'Attendance']} />
                      <Bar dataKey="attendance_percentage" fill="#3f63f5" radius={[0, 6, 6, 0]} barSize={16} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState title="No departments" message="Create departments to compare cohorts." />
              )}
            </Card>

            <Card>
              <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">Volume by status</h2>
              {loading ? (
                <Skeleton className="h-[260px] w-full" />
              ) : (
                <div className="h-[260px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={trend} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
                      <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={44} />
                      <Tooltip {...TOOLTIP_STYLE} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="present" stackId="a" name="Present" fill="#10b981" radius={[0, 0, 0, 0]} />
                      <Bar dataKey="late" stackId="a" name="Late" fill="#f59e0b" />
                      <Bar dataKey="absent" stackId="a" name="Absent" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          </div>
        </div>
      ) : null}

      {tab === 'risk' ? (
        <Card>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Low attendance alerts</h2>
              <p className="text-xs muted">Computed from recorded sessions in the last {days} days</p>
            </div>
            <Field label="Threshold" className="w-36">
              <Select value={threshold} onChange={(e) => setThreshold(Number(e.target.value))}>
                <option value={60}>Below 60%</option>
                <option value={75}>Below 75%</option>
                <option value={85}>Below 85%</option>
              </Select>
            </Field>
          </div>
          {loading ? (
            <Skeleton className="h-56 w-full" />
          ) : low.length === 0 ? (
            <EmptyState icon={TrendingDown} title="Nobody below the threshold" message="Every active student is above the selected attendance line." />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead className="border-b border-slate-200 dark:border-white/5">
                  <tr>
                    <th className="th">Student</th>
                    <th className="th">Class</th>
                    <th className="th">Department</th>
                    <th className="th">Sessions</th>
                    <th className="th">Attendance</th>
                    <th className="th">Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                  {low.map((s) => (
                    <tr key={s.student_id} className="row-hover">
                      <td className="td">
                        <p className="font-medium text-slate-800 dark:text-slate-100">{s.full_name}</p>
                        <p className="text-[11px] muted">{s.roll_number}</p>
                      </td>
                      <td className="td">{s.class_name}</td>
                      <td className="td text-[13px]">{s.department_name || '—'}</td>
                      <td className="td text-[13px]">
                        {s.present_sessions}/{s.total_sessions}
                      </td>
                      <td className="td">
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-20 overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
                            <div className="h-full rounded-full bg-rose-500" style={{ width: `${Math.min(s.attendance_percentage, 100)}%` }} />
                          </div>
                          <span className="text-[12px]">{pct(s.attendance_percentage)}</span>
                        </div>
                      </td>
                      <td className="td">
                        <Badge className={riskTone(s.risk_level)}>{s.risk_level.replace('_', ' ')}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      ) : null}

      {tab === 'anomalies' ? (
        <Card>
          <div className="mb-3">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Anomaly detection</h2>
            <p className="text-xs muted">Isolation Forest flags unusual patterns for review — never as misconduct.</p>
          </div>
          {anomalyError ? (
            <EmptyState icon={BrainCircuit} title="No active anomaly model" message={anomalyError} />
          ) : anomalies.length === 0 ? (
            <EmptyState icon={Radar} title="No anomalies flagged" message="The current model considers every student's pattern normal." />
          ) : (
            <ul className="space-y-2">
              {anomalies.map((a) => (
                <li key={a.student_id} className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-slate-200 p-3 dark:border-white/10">
                  <div className="min-w-0">
                    <p className="text-[13px] font-semibold text-slate-800 dark:text-slate-100">
                      {a.full_name} <span className="font-normal muted">· {a.roll_number}</span>
                    </p>
                    <p className="mt-0.5 text-[12px] muted">{a.reason}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[11px] muted">score {a.score.toFixed(3)}</span>
                    <Badge className="bg-amber-500/10 text-amber-600 dark:text-amber-400">review</Badge>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}

      {tab === 'student' ? (
        <Card>
          <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
            <Field label="Student">
              <Select value={selectedStudent} onChange={(e) => loadStudent(e.target.value)}>
                <option value="">Select a student…</option>
                {students.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.roll_number} — {s.full_name}
                  </option>
                ))}
              </Select>
            </Field>
            {studentStats ? (
              <div className="flex gap-2">
                <div className="rounded-lg bg-slate-100/70 px-3 py-2 text-center dark:bg-white/5">
                  <p className="text-[10px] uppercase tracking-wide text-slate-400">Attendance</p>
                  <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">{pct(studentStats.attendance_percentage)}</p>
                </div>
                <div className="rounded-lg bg-slate-100/70 px-3 py-2 text-center dark:bg-white/5">
                  <p className="text-[10px] uppercase tracking-wide text-slate-400">Predicted next</p>
                  <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                    {studentStats.predicted_next_attendance != null ? `${(studentStats.predicted_next_attendance * 100).toFixed(0)}%` : '—'}
                  </p>
                </div>
              </div>
            ) : null}
          </div>

          {studentLoading ? (
            <Skeleton className="h-64 w-full" />
          ) : !studentStats ? (
            <EmptyState icon={Users} title="Pick a student" message="See their daily attendance and the model's forecast for the next session." />
          ) : (
            <>
              <div className="h-[280px]">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={studentStats.trend} margin={{ top: 6, right: 8, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={44} />
                    <Tooltip {...TOOLTIP_STYLE} formatter={(v) => [`${v}%`, 'Attendance']} />
                    <Line type="monotone" dataKey="percentage" stroke="#3f63f5" strokeWidth={2.2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                {[
                  ['Present', studentStats.present],
                  ['Late', studentStats.late],
                  ['Absent', studentStats.absent],
                ].map(([label, value]) => (
                  <div key={label} className="rounded-lg bg-slate-100/70 py-2 dark:bg-white/5">
                    <p className="text-[10px] uppercase tracking-wide text-slate-400">{label}</p>
                    <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">{value}</p>
                  </div>
                ))}
              </div>
              {studentStats.predicted_next_attendance != null ? (
                <p className="mt-3 flex items-start gap-2 rounded-lg bg-brand-500/10 px-3 py-2 text-[12px] text-brand-700 dark:text-brand-300">
                  <AlertTriangle size={14} className="mt-0.5 shrink-0" />
                  Forecast for the next session: {pct(studentStats.predicted_next_attendance * 100)} chance of attending
                  ({studentStats.predicted_label}). This is a prediction, not an attendance record.
                </p>
              ) : (
                <p className="mt-3 text-[12px] muted">Train the attendance model in ML Studio to see a forecast here.</p>
              )}
            </>
          )}
        </Card>
      ) : null}
    </div>
  );
}

// ─── pages/MLStudio.jsx ───
const TOOLTIP_STYLE_2 = {
  contentStyle: { background: 'rgba(15,23,42,0.92)', border: 'none', borderRadius: 12, color: '#fff', fontSize: 12 },
  labelStyle: { color: '#cbd5e1', fontSize: 11 },
};

function ConfusionMatrix({ metrics }) {
  const labels = metrics.labels || [];
  const matrix = metrics.confusion_matrix || [];
  if (!labels.length || !matrix.length) return null;
  const max = Math.max(...matrix.flat(), 1);

  return (
    <div className="overflow-x-auto">
      <table className="min-w-full border-collapse text-[11px]">
        <thead>
          <tr>
            <th className="sticky left-0 bg-white px-2 py-1 text-left text-[10px] uppercase tracking-wide text-slate-400 dark:bg-[#0b1220]">
              actual ↓ / predicted →
            </th>
            {labels.map((l) => (
              <th key={l} className="px-2 py-1 text-center font-mono font-medium text-slate-500">
                {l}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, i) => (
            <tr key={labels[i]}>
              <td className="sticky left-0 bg-white px-2 py-1 font-mono font-medium text-slate-500 dark:bg-[#0b1220]">{labels[i]}</td>
              {row.map((value, j) => (
                <td key={`${i}-${j}`} className="px-1 py-1 text-center">
                  <span
                    className="inline-grid h-7 w-7 place-items-center rounded font-mono text-[10.5px] text-slate-800 dark:text-white"
                    style={{ background: value ? `rgba(63,99,245,${0.12 + (value / max) * 0.75})` : 'rgba(148,163,184,0.12)' }}
                  >
                    {value}
                  </span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function MLStudio() {
  const { isAdmin } = useAuth();
  const toast = useToast();
  const [status, setStatus] = useState(null);
  const [models, setModels] = useState([]);
  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState('');
  const [selected, setSelected] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [students, setStudents] = useState([]);
  const [predictStudent, setPredictStudent] = useState('');
  const [prediction, setPrediction] = useState(null);
  const [predicting, setPredicting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [s, m] = await Promise.all([api.get('/ml/status'), api.get('/ml/models')]);
      setStatus(s);
      setModels(m);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    load();
    api.get('/students?page_size=200').then((r) => setStudents(r.items)).catch(() => {});
  }, [load]);

  const train = async (task) => {
    setTraining(task);
    try {
      const path = task === 'all' ? '/ml/train/all' : `/ml/train/${task}`;
      const res = await api.post(path, {});
      if (task === 'all') {
        const errors = res.errors || [];
        if (errors.length) toast.error(`Partially trained: ${errors.join(' | ')}`);
        else toast.success('All models trained and evaluated.');
      } else {
        const summary = Array.isArray(res) ? res.map((r) => r.summary).join(' · ') : res.summary;
        toast.success(summary);
      }
      load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setTraining('');
    }
  };

  const predict = async () => {
    if (!predictStudent) return;
    setPredicting(true);
    try {
      const res = await api.post(`/ml/predict/attendance/${predictStudent}`);
      setPrediction(res);
    } catch (err) {
      setPrediction(null);
      toast.error(err.message);
    } finally {
      setPredicting(false);
    }
  };

  const removeModel = async () => {
    setDeleting(true);
    try {
      await api.del(`/ml/models/${deleteTarget.id}`);
      toast.success('Model removed from the registry.');
      setDeleteTarget(null);
      load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setDeleting(false);
    }
  };

  const activeModels = status?.active_models || {};
  const featureImportance = selected?.metrics?.feature_importance
    ? Object.entries(selected.metrics.feature_importance).map(([name, value]) => ({ name, value: Number((value * 100).toFixed(1)) }))
    : [];

  return (
    <div>
      <PageHeader
        title="ML Studio"
        subtitle="Train, evaluate and inspect the models that power identification, forecasting and anomaly detection."
        actions={
          <>
            <Button variant="secondary" icon={RefreshCw} onClick={load} loading={loading}>
              Refresh
            </Button>
            {isAdmin ? (
              <Button icon={Play} onClick={() => train('all')} loading={training === 'all'}>
                Train all models
              </Button>
            ) : null}
          </>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Face samples" value={status?.face_samples ?? '—'} hint={`${status?.students_with_samples ?? 0} students enrolled`} icon={Database} tone="brand" loading={loading} />
        <StatCard label="Attendance rows" value={status?.attendance_records ?? '—'} hint="Used for forecasting and anomalies" icon={TrendingUp} tone="violet" loading={loading} />
        <StatCard label="Embedding backend" value={status?.backend ?? '—'} hint="Stored with every trained model" icon={Sparkles} tone="emerald" loading={loading} />
        <StatCard label="Registered models" value={models.length} hint={`${Object.keys(activeModels).length} active task(s)`} icon={BrainCircuit} tone="amber" loading={loading} />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        {[
          { key: 'identification', activeKey: 'identification', title: 'Face identification', algorithm: 'KNN (cosine) + SVM (RBF)', blurb: 'Classifies embeddings into students and reports precision, recall, F1 and a confusion matrix.' },
          { key: 'attendance', activeKey: 'attendance_prediction', title: 'Attendance forecast', algorithm: 'Random Forest', blurb: 'Predicts the probability a student attends the next session from their own history.' },
          { key: 'anomaly', activeKey: 'anomaly', title: 'Anomaly detection', algorithm: 'Isolation Forest', blurb: 'Flags unusual absence, lateness or inactivity patterns for human review.' },
        ].map((task) => (
          <Card key={task.key} className="flex flex-col justify-between">
            <div>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white">{task.title}</h3>
                  <p className="text-[11px] uppercase tracking-wide text-slate-400">{task.algorithm}</p>
                </div>
                {activeModels[task.activeKey] ? (
                  <Badge className="bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
                    {activeModels[task.activeKey].metrics?.accuracy != null
                      ? `${(activeModels[task.activeKey].metrics.accuracy * 100).toFixed(0)}%`
                      : 'active'}
                  </Badge>
                ) : (
                  <Badge className="bg-slate-500/10 text-slate-500">not trained</Badge>
                )}
              </div>
              <p className="mt-2 text-[12.5px] leading-relaxed muted">{task.blurb}</p>
            </div>
            <div className="mt-4">
              {isAdmin ? (
                <Button
                  variant="secondary"
                  size="sm"
                  className="w-full"
                  icon={Play}
                  loading={training === task.key}
                  onClick={() => train(task.key)}
                >
                  Train & evaluate
                </Button>
              ) : (
                <p className="text-[11.5px] muted">Only administrators can train models.</p>
              )}
            </div>
          </Card>
        ))}
      </div>

      <Card className="mt-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Model registry</h2>
          <span className="text-[11px] muted">Metrics come from a held-out split of your data</span>
        </div>
        {loading ? (
          <Skeleton className="h-40 w-full" />
        ) : models.length === 0 ? (
          <EmptyState icon={BrainCircuit} title="No models yet" message="Train a model to see evaluation metrics here. Training requires enrolled face samples and attendance history." />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="border-b border-slate-200 dark:border-white/5">
                <tr>
                  <th className="th">Model</th>
                  <th className="th">Task</th>
                  <th className="th">Algorithm</th>
                  <th className="th">Samples</th>
                  <th className="th">Accuracy</th>
                  <th className="th">F1 (macro)</th>
                  <th className="th">Trained</th>
                  <th className="th text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {models.map((m) => (
                  <tr key={m.id} className="row-hover">
                    <td className="td">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-slate-800 dark:text-slate-100">{m.name}</span>
                        {m.is_active ? <Badge className="bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">active</Badge> : null}
                      </div>
                      <p className="text-[11px] muted">v{m.version}</p>
                    </td>
                    <td className="td capitalize">{m.task.replace('_', ' ')}</td>
                    <td className="td text-[12.5px]">{m.algorithm}</td>
                    <td className="td font-mono text-[12px]">{m.n_samples}</td>
                    <td className="td font-mono text-[12px]">{m.metrics?.accuracy != null ? pct(m.metrics.accuracy * 100) : '—'}</td>
                    <td className="td font-mono text-[12px]">{m.metrics?.f1_score != null ? m.metrics.f1_score.toFixed(3) : '—'}</td>
                    <td className="td text-[12px] muted">{fmtDateTime(m.trained_at)}</td>
                    <td className="td text-right">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" size="sm" onClick={() => setSelected(m)}>
                          Metrics
                        </Button>
                        {isAdmin ? <Button variant="ghost" size="sm" icon={Trash2} onClick={() => setDeleteTarget(m)} aria-label="Delete model" /> : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="mt-4">
        <h2 className="mb-1 text-sm font-semibold text-slate-900 dark:text-white">Attendance forecast</h2>
        <p className="mb-3 text-xs muted">Ask the active Random Forest for a student's probability of attending their next session.</p>
        <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
          <Field label="Student">
            <Select value={predictStudent} onChange={(e) => { setPredictStudent(e.target.value); setPrediction(null); }}>
              <option value="">Select a student…</option>
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.roll_number} — {s.full_name}
                </option>
              ))}
            </Select>
          </Field>
          <Button onClick={predict} loading={predicting} disabled={!predictStudent} icon={Gauge}>
            Predict
          </Button>
        </div>
        {prediction ? (
          <div className="mt-3 rounded-xl border border-slate-200 p-3.5 dark:border-white/10">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[13px] font-medium text-slate-800 dark:text-slate-100">
                {pct(prediction.probability * 100)} chance of attending on {prediction.date}
              </p>
              <Badge className={prediction.label === 'likely_present' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-amber-500/10 text-amber-600 dark:text-amber-400'}>
                {prediction.label.replace('_', ' ')}
              </Badge>
            </div>
            <p className="mt-1.5 text-[11.5px] muted">{prediction.disclaimer}</p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {Object.entries(prediction.features || {}).map(([k, v]) => (
                <span key={k} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10.5px] text-slate-600 dark:bg-white/5 dark:text-slate-300">
                  {k}={typeof v === 'number' ? v.toFixed(2) : v}
                </span>
              ))}
            </div>
          </div>
        ) : null}
      </Card>

      <Modal open={Boolean(selected)} onClose={() => setSelected(null)} title={selected ? `${selected.name} — v${selected.version}` : ''} description={selected ? `${selected.algorithm} · ${selected.n_samples} samples · ${selected.n_classes} classes` : ''} size="lg">
        {selected ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                ['Accuracy', selected.metrics?.accuracy != null ? pct(selected.metrics.accuracy * 100) : '—'],
                ['Precision', selected.metrics?.precision_macro != null ? selected.metrics.precision_macro.toFixed(3) : '—'],
                ['Recall', selected.metrics?.recall_macro != null ? selected.metrics.recall_macro.toFixed(3) : '—'],
                ['F1 (macro)', selected.metrics?.f1_score != null ? selected.metrics.f1_score.toFixed(3) : '—'],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-slate-100/70 px-3 py-2 dark:bg-white/5">
                  <p className="text-[10px] uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="font-mono text-sm font-semibold text-slate-800 dark:text-slate-100">{value}</p>
                </div>
              ))}
            </div>

            {selected.metrics?.error ? (
              <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-[12.5px] text-rose-600 dark:text-rose-400">Training error: {selected.metrics.error}</p>
            ) : null}

            {selected.metrics?.confusion_matrix ? (
              <div>
                <p className="mb-2 text-[12px] font-semibold text-slate-700 dark:text-slate-200">Confusion matrix</p>
                <ConfusionMatrix metrics={selected.metrics} />
                <p className="mt-1.5 text-[11px] muted">
                  Train {selected.metrics.train_samples ?? '—'} · test {selected.metrics.test_samples ?? '—'} · test size{' '}
                  {selected.metrics.test_size ?? '—'}
                </p>
              </div>
            ) : null}

            {featureImportance.length ? (
              <div>
                <p className="mb-2 text-[12px] font-semibold text-slate-700 dark:text-slate-200">Feature importance (%)</p>
                <div className="h-[200px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={featureImportance} layout="vertical" margin={{ top: 0, right: 12, left: 8, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" horizontal={false} />
                      <XAxis type="number" tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                      <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                      <Tooltip {...TOOLTIP_STYLE_2} formatter={(v) => [`${v}%`, 'Importance']} />
                      <Bar dataKey="value" fill="#7c3aed" radius={[0, 5, 5, 0]} barSize={12} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ) : null}

            {selected.metrics?.per_class ? (
              <div>
                <p className="mb-2 text-[12px] font-semibold text-slate-700 dark:text-slate-200">Per-class performance</p>
                <div className="max-h-56 overflow-y-auto">
                  <table className="min-w-full text-[12px]">
                    <thead className="text-[10px] uppercase tracking-wide text-slate-400">
                      <tr>
                        <th className="py-1 text-left">Class</th>
                        <th className="py-1 text-right">Precision</th>
                        <th className="py-1 text-right">Recall</th>
                        <th className="py-1 text-right">F1</th>
                        <th className="py-1 text-right">Support</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                      {Object.entries(selected.metrics.per_class).map(([name, m]) => (
                        <tr key={name}>
                          <td className="py-1 font-mono">{name}</td>
                          <td className="py-1 text-right font-mono">{m.precision.toFixed(2)}</td>
                          <td className="py-1 text-right font-mono">{m.recall.toFixed(2)}</td>
                          <td className="py-1 text-right font-mono">{m.f1_score.toFixed(2)}</td>
                          <td className="py-1 text-right font-mono">{m.support}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}

            {selected.metrics?.note ? <p className="rounded-lg bg-slate-100/70 px-3 py-2 text-[11.5px] muted dark:bg-white/5">{selected.metrics.note}</p> : null}

            <details className="rounded-lg border border-slate-200 p-3 dark:border-white/10">
              <summary className="cursor-pointer text-[12px] font-medium text-slate-700 dark:text-slate-200">Raw metrics JSON</summary>
              <pre className="mt-2 max-h-56 overflow-auto rounded bg-slate-900 p-3 font-mono text-[10.5px] leading-relaxed text-slate-200">
                {JSON.stringify(selected.metrics, null, 2)}
              </pre>
            </details>
          </div>
        ) : null}
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Remove model"
        message={`${deleteTarget?.name} v${deleteTarget?.version} will be removed from the registry. Retraining recreates it.`}
        confirmLabel="Remove"
        danger
        loading={deleting}
        onConfirm={removeModel}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}

// ─── pages/Reports.jsx ───
const FORMATS = [
  { value: 'csv', label: 'CSV', icon: FileText, hint: 'Universal, opens in any spreadsheet tool' },
  { value: 'xlsx', label: 'Excel', icon: FileSpreadsheet, hint: 'Styled workbook with filters and a summary sheet' },
  { value: 'pdf', label: 'PDF', icon: FileType2, hint: 'Print-ready report with summary block' },
];

export function Reports() {
  const toast = useToast();
  const [filters, setFilters] = useState({
    date_from: daysAgoISO(30),
    date_to: todayISO(),
    department_id: '',
    class_name: '',
    status: '',
  });
  const [departments, setDepartments] = useState([]);
  const [classes, setClasses] = useState([]);
  const [students, setStudents] = useState([]);
  const [studentId, setStudentId] = useState('');
  const [busy, setBusy] = useState('');

  useEffect(() => {
    api.get('/departments').then(setDepartments).catch(() => {});
    api.get('/students/classes').then(setClasses).catch(() => {});
    api.get('/students?page_size=200').then((r) => setStudents(r.items)).catch(() => {});
  }, []);

  const download = async (format) => {
    setBusy(format);
    try {
      const stamp = new Date().toISOString().slice(0, 10);
      await api.download(
        `/reports/attendance${qs({
          format,
          date_from: filters.date_from,
          date_to: filters.date_to,
          department_id: filters.department_id,
          class_name: filters.class_name,
          status: filters.status,
        })}`,
        `attendance-${stamp}.${format}`,
      );
      toast.success(`${format.toUpperCase()} export downloaded.`);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy('');
    }
  };

  const downloadStudent = async (format) => {
    if (!studentId) return;
    setBusy(`student-${format}`);
    try {
      const student = students.find((s) => String(s.id) === String(studentId));
      await api.download(`/reports/student/${studentId}?format=${format}&days=90`, `${student?.roll_number || 'student'}-attendance.${format}`);
      toast.success('Student report downloaded.');
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy('');
    }
  };

  return (
    <div>
      <PageHeader title="Reports" subtitle="Export attendance data for audits, parents and accreditation files." />

      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Attendance export</h2>
          <p className="mt-0.5 text-xs muted">Filters apply to every format. Exports are written to the audit log.</p>

          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <Field label="From">
              <Input type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} />
            </Field>
            <Field label="To">
              <Input type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} />
            </Field>
            <Field label="Department">
              <Select value={filters.department_id} onChange={(e) => setFilters({ ...filters, department_id: e.target.value })}>
                <option value="">All departments</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.code} — {d.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Class">
              <Select value={filters.class_name} onChange={(e) => setFilters({ ...filters, class_name: e.target.value })}>
                <option value="">All classes</option>
                {classes.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Status">
              <Select value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
                <option value="">Any status</option>
                <option value="present">Present</option>
                <option value="late">Late</option>
                <option value="absent">Absent</option>
              </Select>
            </Field>
            <div className="flex items-end">
              <p className="flex items-center gap-1.5 text-[11.5px] muted">
                <Filter size={12} /> Filters are optional
              </p>
            </div>
          </div>

          <div className="mt-5 grid gap-2 sm:grid-cols-3">
            {FORMATS.map(({ value, label, icon: Icon, hint }) => (
              <button
                key={value}
                onClick={() => download(value)}
                disabled={Boolean(busy)}
                className="group rounded-xl border border-slate-200 p-3.5 text-left transition hover:border-brand-400 hover:bg-brand-500/5 disabled:opacity-60 dark:border-white/10"
              >
                <div className="flex items-center justify-between">
                  <Icon size={18} className="text-brand-600 dark:text-brand-300" />
                  <Download size={14} className="text-slate-300 transition group-hover:text-brand-500" />
                </div>
                <p className="mt-2 text-[13px] font-semibold text-slate-800 dark:text-slate-100">
                  {label} {busy === value ? '…' : ''}
                </p>
                <p className="mt-0.5 text-[11px] leading-snug muted">{hint}</p>
              </button>
            ))}
          </div>
        </Card>

        <Card>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Student report</h2>
          <p className="mt-0.5 text-xs muted">A single student's last 90 days, with their attendance summary.</p>
          <Field label="Student" className="mt-4">
            <Select value={studentId} onChange={(e) => setStudentId(e.target.value)}>
              <option value="">Select a student…</option>
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.roll_number} — {s.full_name} ({s.class_name})
                </option>
              ))}
            </Select>
          </Field>
          <div className="mt-3 space-y-2">
            {FORMATS.map(({ value, label }) => (
              <Button
                key={value}
                variant="secondary"
                className="w-full justify-between"
                disabled={!studentId || Boolean(busy)}
                loading={busy === `student-${value}`}
                onClick={() => downloadStudent(value)}
              >
                <span className="flex items-center gap-2">
                  <Users size={14} /> {label}
                </span>
                <Download size={14} />
              </Button>
            ))}
          </div>
          <p className="mt-4 rounded-lg bg-slate-100/70 px-3 py-2 text-[11.5px] muted dark:bg-white/5">
            Predictions and forecasts are never included in exports as attendance records — only recorded events are exported.
          </p>
        </Card>
      </div>
    </div>
  );
}

// ─── pages/Audit.jsx ───
const ACTION_TONE = (action) => {
  if (action.includes('failed') || action.includes('deleted') || action.includes('revoked')) return 'bg-rose-500/10 text-rose-600 dark:text-rose-400';
  if (action.includes('correct') || action.includes('overwrite')) return 'bg-amber-500/10 text-amber-600 dark:text-amber-400';
  if (action.includes('login') || action.includes('logout')) return 'bg-slate-500/10 text-slate-600 dark:text-slate-300';
  if (action.includes('trained') || action.includes('created')) return 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400';
  return 'bg-brand-500/10 text-brand-600 dark:text-brand-300';
};

export function Audit() {
  const toast = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState({ total: 0, page: 1, pages: 1 });
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [action, setAction] = useState('');
  const [entity, setEntity] = useState('');
  const [q, setQ] = useState('');
  const [debounced, setDebounced] = useState('');

  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 350);
    return () => clearTimeout(t);
  }, [q]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get(`/audit${qs({ action, entity, q: debounced, page, page_size: 25 })}`);
      setRows(res.items);
      setMeta({ total: res.total, page: res.page, pages: res.pages });
    } catch (err) {
      toast.error(err.message);
    } finally {
      setLoading(false);
    }
  }, [action, entity, debounced, page, toast]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    setPage(1);
  }, [action, entity, debounced]);

  return (
    <div>
      <PageHeader
        title="Audit log"
        subtitle="Every privileged action — logins, corrections, biometric changes, exports and model training."
        actions={
          <Button variant="secondary" icon={RefreshCw} onClick={load} loading={loading}>
            Refresh
          </Button>
        }
      />

      <Card className="mb-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="label">Search</label>
            <div className="relative">
              <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <Input className="pl-9" placeholder="Action, entity or actor" value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
          </div>
          <div>
            <label className="label">Action</label>
            <Select value={action} onChange={(e) => setAction(e.target.value)}>
              <option value="">All actions</option>
              <option value="login">login</option>
              <option value="login_failed">login_failed</option>
              <option value="student_created">student_created</option>
              <option value="student_updated">student_updated</option>
              <option value="student_deleted">student_deleted</option>
              <option value="face_sample_enrolled">face_sample_enrolled</option>
              <option value="biometric_templates_deleted">biometric_templates_deleted</option>
              <option value="biometric_consent_granted">biometric_consent_granted</option>
              <option value="biometric_consent_revoked">biometric_consent_revoked</option>
              <option value="attendance_marked_manual">attendance_marked_manual</option>
              <option value="attendance_marked_face">attendance_marked_face</option>
              <option value="attendance_corrected">attendance_corrected</option>
              <option value="attendance_deleted">attendance_deleted</option>
              <option value="attendance_bulk_absent">attendance_bulk_absent</option>
              <option value="report_exported">report_exported</option>
              <option value="ml_trained">ml_trained</option>
              <option value="recognition_settings_updated">recognition_settings_updated</option>
            </Select>
          </div>
          <div>
            <label className="label">Entity</label>
            <Select value={entity} onChange={(e) => setEntity(e.target.value)}>
              <option value="">All entities</option>
              <option value="user">user</option>
              <option value="student">student</option>
              <option value="attendance">attendance</option>
              <option value="ml_model">ml_model</option>
              <option value="report">report</option>
              <option value="settings">settings</option>
              <option value="department">department</option>
            </Select>
          </div>
        </div>
      </Card>

      <div className="surface overflow-hidden">
        {loading ? (
          <TableSkeleton rows={8} cols={5} />
        ) : rows.length === 0 ? (
          <EmptyState icon={ShieldCheck} title="No audit entries" message="Actions will appear here as soon as users start working in the system." />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="border-b border-slate-200 bg-slate-50/60 dark:border-white/5 dark:bg-white/[0.02]">
                <tr>
                  <th className="th">When</th>
                  <th className="th">Actor</th>
                  <th className="th">Action</th>
                  <th className="th">Entity</th>
                  <th className="th">Details</th>
                  <th className="th">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((row) => (
                  <tr key={row.id} className="row-hover align-top">
                    <td className="td text-[12px] muted">{fmtDateTime(row.created_at)}</td>
                    <td className="td">
                      <p className="text-[12.5px] font-medium text-slate-800 dark:text-slate-100">{row.actor_email || 'system'}</p>
                      <p className="text-[10.5px] uppercase tracking-wide text-slate-400">{row.actor_role || '—'}</p>
                    </td>
                    <td className="td">
                      <Badge className={ACTION_TONE(row.action)}>{row.action.replaceAll('_', ' ')}</Badge>
                    </td>
                    <td className="td text-[12px]">
                      {row.entity}
                      {row.entity_id ? <span className="font-mono muted"> #{row.entity_id}</span> : null}
                    </td>
                    <td className="td max-w-[280px] whitespace-normal">
                      <code className="line-clamp-2 text-[11px] text-slate-500 dark:text-slate-400">{JSON.stringify(row.details)}</code>
                    </td>
                    <td className="td font-mono text-[11px] muted">{row.ip_address || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={meta.page} pages={meta.pages} total={meta.total} pageSize={25} onPage={setPage} />
      </div>
    </div>
  );
}

// ─── pages/Settings.jsx ───
export function Settings() {
  const { user, isAdmin } = useAuth();
  const { theme, setTheme } = useTheme();
  const toast = useToast();

  const [recognition, setRecognition] = useState(null);
  const [savingRecognition, setSavingRecognition] = useState(false);

  const [departments, setDepartments] = useState([]);
  const [deptForm, setDeptForm] = useState({ name: '', code: '', head_of_department: '' });
  const [deptBusy, setDeptBusy] = useState(false);
  const [deptDelete, setDeptDelete] = useState(null);

  const [passwords, setPasswords] = useState({ current_password: '', new_password: '' });
  const [passwordBusy, setPasswordBusy] = useState(false);

  const [users, setUsers] = useState([]);
  const [userOpen, setUserOpen] = useState(false);
  const [userForm, setUserForm] = useState({ email: '', full_name: '', password: '', role: 'teacher', employee_id: '', designation: '' });
  const [userBusy, setUserBusy] = useState(false);

  const load = () => {
    api.get('/recognition/settings').then(setRecognition).catch(() => {});
    api.get('/departments').then(setDepartments).catch(() => {});
    if (isAdmin) api.get('/users').then(setUsers).catch(() => {});
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAdmin]);

  const saveRecognition = async () => {
    setSavingRecognition(true);
    try {
      const res = await api.put('/recognition/settings', recognition);
      setRecognition(res);
      toast.success('Recognition settings saved. New thresholds apply immediately.');
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSavingRecognition(false);
    }
  };

  const createDepartment = async (e) => {
    e.preventDefault();
    setDeptBusy(true);
    try {
      await api.post('/departments', deptForm);
      toast.success('Department created.');
      setDeptForm({ name: '', code: '', head_of_department: '' });
      load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setDeptBusy(false);
    }
  };

  const removeDepartment = async () => {
    setDeptBusy(true);
    try {
      await api.del(`/departments/${deptDelete.id}`);
      toast.success('Department deleted.');
      setDeptDelete(null);
      load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setDeptBusy(false);
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    setPasswordBusy(true);
    try {
      await api.post('/auth/change-password', passwords);
      toast.success('Password updated.');
      setPasswords({ current_password: '', new_password: '' });
    } catch (err) {
      toast.error(err.message);
    } finally {
      setPasswordBusy(false);
    }
  };

  const createUser = async (e) => {
    e.preventDefault();
    setUserBusy(true);
    try {
      await api.post('/users', {
        email: userForm.email,
        full_name: userForm.full_name,
        password: userForm.password,
        role: userForm.role,
        employee_id: userForm.employee_id || null,
        designation: userForm.designation || null,
      });
      toast.success('Account created.');
      setUserOpen(false);
      setUserForm({ email: '', full_name: '', password: '', role: 'teacher', employee_id: '', designation: '' });
      load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setUserBusy(false);
    }
  };

  const toggleUser = async (u) => {
    try {
      await api.patch(`/users/${u.id}`, { is_active: !u.is_active });
      toast.success(`${u.full_name} ${u.is_active ? 'disabled' : 'enabled'}.`);
      load();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <div>
      <PageHeader title="Settings" subtitle="Appearance, recognition policy, departments and accounts." />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Appearance</h2>
          <p className="mt-0.5 text-xs muted">Your choice is stored in this browser.</p>
          <div className="mt-4 grid grid-cols-2 gap-2">
            {[
              { value: 'light', label: 'Light', icon: Sun },
              { value: 'dark', label: 'Dark', icon: Moon },
            ].map(({ value, label, icon: Icon }) => (
              <button
                key={value}
                onClick={() => setTheme(value)}
                className={`flex items-center gap-2 rounded-xl border p-3 text-sm transition ${
                  theme === value
                    ? 'border-brand-500 bg-brand-500/10 text-brand-700 dark:text-brand-200'
                    : 'border-slate-200 hover:bg-slate-50 dark:border-white/10 dark:hover:bg-white/5'
                }`}
              >
                <Icon size={16} /> {label}
                {theme === value ? <span className="ml-auto text-[10px] uppercase tracking-wide">active</span> : null}
              </button>
            ))}
          </div>

          <h2 className="mt-6 text-sm font-semibold text-slate-900 dark:text-white">Your account</h2>
          <div className="mt-2 rounded-xl border border-slate-200 p-3 dark:border-white/10">
            <p className="text-[13px] font-medium text-slate-800 dark:text-slate-100">{user?.full_name}</p>
            <p className="text-[11.5px] muted">{user?.email}</p>
            <Badge className="mt-1.5 bg-brand-500/10 text-brand-600 dark:text-brand-300">{user?.role}</Badge>
          </div>

          <form onSubmit={changePassword} className="mt-3 space-y-3">
            <Field label="Current password">
              <Input type="password" required value={passwords.current_password} onChange={(e) => setPasswords({ ...passwords, current_password: e.target.value })} />
            </Field>
            <Field label="New password" hint="Minimum 8 characters with a letter and a digit.">
              <Input type="password" required value={passwords.new_password} onChange={(e) => setPasswords({ ...passwords, new_password: e.target.value })} />
            </Field>
            <Button type="submit" variant="secondary" size="sm" icon={KeyRound} loading={passwordBusy} disabled={passwords.new_password.length < 8}>
              Update password
            </Button>
          </form>
        </Card>

        <div className="space-y-4">
          <Card>
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white">
                  <ScanFace size={15} /> Recognition policy
                </h2>
                <p className="mt-0.5 text-xs muted">Server-side enforcement — the browser cannot override these values.</p>
              </div>
              {recognition ? <Badge className="bg-slate-500/10 text-slate-600 dark:text-slate-300">{recognition.backend}</Badge> : null}
            </div>

            {!recognition ? (
              <p className="mt-4 text-xs muted">Loading…</p>
            ) : (
              <div className="mt-4 space-y-4">
                <Field label={`Match threshold — ${recognition.threshold.toFixed(2)}`} hint="Higher values reduce false accepts but require better lighting and more samples.">
                  <input
                    type="range"
                    min="0.5"
                    max="0.99"
                    step="0.01"
                    value={recognition.threshold}
                    disabled={!isAdmin}
                    onChange={(e) => setRecognition({ ...recognition, threshold: Number(e.target.value) })}
                    className="w-full accent-brand-600"
                  />
                </Field>
                <Field label={`Safety margin — ${recognition.margin.toFixed(2)}`} hint="If the top two candidates are closer than this, the match is treated as uncertain and needs human review.">
                  <input
                    type="range"
                    min="0"
                    max="0.3"
                    step="0.01"
                    value={recognition.margin}
                    disabled={!isAdmin}
                    onChange={(e) => setRecognition({ ...recognition, margin: Number(e.target.value) })}
                    className="w-full accent-brand-600"
                  />
                </Field>
                <Field label="Minimum face samples per student">
                  <Input
                    type="number"
                    min={1}
                    max={8}
                    value={recognition.min_face_samples}
                    disabled={!isAdmin}
                    onChange={(e) => setRecognition({ ...recognition, min_face_samples: Number(e.target.value) })}
                  />
                </Field>
                <label className="flex items-start gap-2.5 text-[13px]">
                  <input
                    type="checkbox"
                    checked={recognition.liveness_enabled}
                    disabled={!isAdmin}
                    onChange={(e) => setRecognition({ ...recognition, liveness_enabled: e.target.checked })}
                    className="mt-0.5 h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                  />
                  <span>
                    <span className="font-medium text-slate-800 dark:text-slate-100">Enforce liveness heuristics</span>
                    <span className="block text-[11.5px] muted">Rejects blurred, badly exposed, too-small or multi-person frames before marking attendance.</span>
                  </span>
                </label>
                {isAdmin ? (
                  <Button size="sm" onClick={saveRecognition} loading={savingRecognition}>
                    Save recognition policy
                  </Button>
                ) : (
                  <p className="text-[11.5px] muted">Only administrators can change these settings.</p>
                )}
              </div>
            )}
          </Card>

          <Card>
            <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white">
              <Building2 size={15} /> Departments
            </h2>
            <ul className="mt-3 space-y-1.5">
              {departments.map((d) => (
                <li key={d.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 dark:border-white/10">
                  <div>
                    <p className="text-[13px] font-medium text-slate-800 dark:text-slate-100">
                      {d.code} <span className="font-normal muted">· {d.name}</span>
                    </p>
                    <p className="text-[11px] muted">{d.student_count} students</p>
                  </div>
                  {isAdmin ? (
                    <Button variant="ghost" size="sm" icon={Trash2} onClick={() => setDeptDelete(d)} aria-label="Delete department" />
                  ) : null}
                </li>
              ))}
              {departments.length === 0 ? <li className="text-xs muted">No departments yet.</li> : null}
            </ul>

            {isAdmin ? (
              <form onSubmit={createDepartment} className="mt-3 grid gap-2 sm:grid-cols-[1fr_80px_auto]">
                <Input placeholder="Department name" required value={deptForm.name} onChange={(e) => setDeptForm({ ...deptForm, name: e.target.value })} />
                <Input placeholder="Code" required value={deptForm.code} onChange={(e) => setDeptForm({ ...deptForm, code: e.target.value })} />
                <Button type="submit" size="sm" icon={Plus} loading={deptBusy}>
                  Add
                </Button>
              </form>
            ) : null}
          </Card>
        </div>
      </div>

      {isAdmin ? (
        <Card className="mt-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Staff accounts</h2>
              <p className="mt-0.5 text-xs muted">Admins manage the institution; teachers register students and take attendance.</p>
            </div>
            <Button size="sm" icon={UserPlus} onClick={() => setUserOpen(true)}>
              Add account
            </Button>
          </div>

          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full">
              <thead className="border-b border-slate-200 dark:border-white/5">
                <tr>
                  <th className="th">Name</th>
                  <th className="th">Email</th>
                  <th className="th">Role</th>
                  <th className="th">Created</th>
                  <th className="th">Status</th>
                  <th className="th text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {users.map((u) => (
                  <tr key={u.id} className="row-hover">
                    <td className="td">{u.full_name}</td>
                    <td className="td text-[12.5px]">{u.email}</td>
                    <td className="td">
                      <Badge className="bg-brand-500/10 text-brand-600 dark:text-brand-300">{u.role}</Badge>
                    </td>
                    <td className="td text-[12px] muted">{fmtDate(u.created_at)}</td>
                    <td className="td">
                      <Badge className={u.is_active ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-slate-500/10 text-slate-500'}>
                        {u.is_active ? 'active' : 'disabled'}
                      </Badge>
                    </td>
                    <td className="td text-right">
                      <Button variant="ghost" size="sm" onClick={() => toggleUser(u)} disabled={u.id === user?.id}>
                        {u.is_active ? 'Disable' : 'Enable'}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}

      <Modal
        open={userOpen}
        onClose={() => setUserOpen(false)}
        title="Add staff account"
        footer={
          <>
            <Button variant="secondary" onClick={() => setUserOpen(false)}>
              Cancel
            </Button>
            <Button onClick={createUser} loading={userBusy}>
              Create account
            </Button>
          </>
        }
      >
        <form onSubmit={createUser} className="grid gap-3 sm:grid-cols-2">
          <Field label="Full name" className="sm:col-span-2">
            <Input required value={userForm.full_name} onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })} />
          </Field>
          <Field label="Email">
            <Input type="email" required value={userForm.email} onChange={(e) => setUserForm({ ...userForm, email: e.target.value })} />
          </Field>
          <Field label="Role">
            <Select value={userForm.role} onChange={(e) => setUserForm({ ...userForm, role: e.target.value })}>
              <option value="teacher">Teacher</option>
              <option value="admin">Administrator</option>
            </Select>
          </Field>
          <Field label="Password" hint="At least 8 characters with a letter and a digit.">
            <Input type="password" required value={userForm.password} onChange={(e) => setUserForm({ ...userForm, password: e.target.value })} />
          </Field>
          <Field label="Employee ID" hint="Optional; generated when blank.">
            <Input value={userForm.employee_id} onChange={(e) => setUserForm({ ...userForm, employee_id: e.target.value })} />
          </Field>
          <Field label="Designation" className="sm:col-span-2">
            <Input value={userForm.designation} onChange={(e) => setUserForm({ ...userForm, designation: e.target.value })} placeholder="Assistant Professor" />
          </Field>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deptDelete)}
        title="Delete department"
        message={`Remove ${deptDelete?.name}? Departments with students attached cannot be deleted.`}
        confirmLabel="Delete"
        danger
        loading={deptBusy}
        onConfirm={removeDepartment}
        onCancel={() => setDeptDelete(null)}
      />
    </div>
  );
}
