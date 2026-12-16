// Face attendance session and the attendance register
import { api, daysAgoISO, decisionTone, fmtDate, fmtDateTime, qs, statusTone, todayISO } from './api';
import { CameraCapture } from './components';
import { Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, Modal, PageHeader, Pagination, Select, Skeleton, TableSkeleton, Textarea, useAuth, useToast } from './ui';
import { AlertTriangle, CalendarCheck, CheckCircle2, Download, Info, PencilLine, Play, Plus, RefreshCw, ScanFace, Search, Square, Trash2, UserCheck, UserX, Zap } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';

// ─── pages/Recognition.jsx ───
export function Recognition() {
  const toast = useToast();
  const [live, setLive] = useState(false);
  const [autoCheckIn, setAutoCheckIn] = useState(true);
  const [session, setSession] = useState('daily');
  const [result, setResult] = useState(null);
  const [gallery, setGallery] = useState(null);
  const [busy, setBusy] = useState(false);
  const [log, setLog] = useState([]);
  const [manualOpen, setManualOpen] = useState(false);
  const [students, setStudents] = useState([]);
  const [manualStudent, setManualStudent] = useState('');
  const [manualBusy, setManualBusy] = useState(false);
  const handledRef = useRef(new Set());

  const loadGallery = useCallback(() => {
    api.get('/recognition/gallery').then(setGallery).catch((e) => toast.error(e.message));
  }, [toast]);

  useEffect(() => {
    loadGallery();
    api
      .get(`/students${qs({ page_size: 200 })}`)
      .then((res) => setStudents(res.items))
      .catch(() => {});
  }, [loadGallery]);

  const pushLog = (entry) => setLog((list) => [entry, ...list].slice(0, 12));

  const handleFrame = async (dataUrl) => {
    if (busy) return;
    setBusy(true);
    try {
      const res = await api.post('/recognition/identify-base64', { image: dataUrl, session_label: session });
      setResult(res);

      if (!autoCheckIn) return;
      for (const face of res.faces) {
        if (face.decision !== 'matched' || !face.check_in_token) continue;
        const key = `${face.match.student_id}:${session}`;
        if (handledRef.current.has(key)) continue;
        handledRef.current.add(key);
        try {
          const check = await api.post('/recognition/check-in', { token: face.check_in_token, session_label: session });
          pushLog({
            kind: check.created ? 'success' : 'info',
            name: check.attendance.student_name,
            message: check.message,
            at: check.attendance.marked_at,
            confidence: check.attendance.confidence,
          });
          if (check.created) toast.success(check.message);
        } catch (err) {
          handledRef.current.delete(key);
          toast.error(err.message);
        }
      }
    } catch (err) {
      toast.error(err.message);
      setLive(false);
    } finally {
      setBusy(false);
    }
  };

  const manualCheckIn = async () => {
    if (!manualStudent) return;
    setManualBusy(true);
    try {
      const res = await api.post('/attendance', {
        student_id: Number(manualStudent),
        status: 'present',
        session_label: session,
      });
      toast.success(`${res.student_name} marked present manually.`);
      pushLog({ kind: 'info', name: res.student_name, message: 'Marked present manually (human verification)', at: res.marked_at });
      setManualOpen(false);
      setManualStudent('');
    } catch (err) {
      toast.error(err.message);
    } finally {
      setManualBusy(false);
    }
  };

  const faces = result?.faces || [];
  const overlay =
    result && result.faces.length ? (
      <div className="pointer-events-none absolute inset-0">
        {result.faces.map((face) => {
          const [x, y, w, h] = face.box;
          const left = (x / result.image_width) * 100;
          const top = (y / result.image_height) * 100;
          const width = (w / result.image_width) * 100;
          const height = (h / result.image_height) * 100;
          const color =
            face.decision === 'matched'
              ? 'border-emerald-400 shadow-[0_0_0_2px_rgba(16,185,129,0.25)]'
              : face.decision === 'uncertain' || face.decision === 'low_quality'
                ? 'border-amber-400'
                : 'border-slate-300';
          return (
            <div key={face.index} className={`absolute rounded-lg border-2 ${color}`} style={{ left: `${left}%`, top: `${top}%`, width: `${width}%`, height: `${height}%` }}>
              <span className="absolute -top-6 left-0 whitespace-nowrap rounded bg-black/70 px-1.5 py-0.5 text-[10px] font-medium text-white">
                {face.match ? `${face.match.full_name.split(' ')[0]} · ${(face.match.similarity * 100).toFixed(0)}%` : 'Unknown'}
              </span>
            </div>
          );
        })}
      </div>
    ) : null;

  return (
    <div>
      <PageHeader
        title="Face attendance"
        subtitle="Live identification with cosine similarity, liveness checks and duplicate protection."
        actions={
          <>
            <Button variant="secondary" icon={UserCheck} onClick={() => setManualOpen(true)}>
              Manual fallback
            </Button>
            {live ? (
              <Button variant="danger" icon={Square} onClick={() => setLive(false)}>
                Stop scanning
              </Button>
            ) : (
              <Button icon={Play} onClick={() => setLive(true)} disabled={gallery?.enrolled_students === 0}>
                Start scanning
              </Button>
            )}
          </>
        }
      />

      {gallery && gallery.enrolled_students === 0 ? (
        <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-amber-300/60 bg-amber-500/10 px-4 py-3 text-[13px] text-amber-800 dark:border-amber-500/30 dark:text-amber-300">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          <span>
            No face templates are enrolled for the active backend (<span className="font-mono">{gallery.backend}</span>). Enroll students
            from their profile before scanning.
          </span>
        </div>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[1.15fr_1fr]">
        <div className="space-y-4">
          <CameraCapture live={live} onFrame={handleFrame} overlay={overlay} height="h-[320px] sm:h-[420px]" captureLabel="Scan now" />

          <Card>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Session label" hint="Attendance is unique per student, date and session.">
                <Input value={session} onChange={(e) => setSession(e.target.value)} placeholder="daily" />
              </Field>
              <Field label="Automatic check-in" hint="When off, matches are shown but never marked.">
                <label className="flex h-[42px] items-center gap-2.5 rounded-xl border border-slate-200 px-3 dark:border-white/10">
                  <input
                    type="checkbox"
                    checked={autoCheckIn}
                    onChange={(e) => setAutoCheckIn(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                  />
                  <span className="text-[13px] text-slate-700 dark:text-slate-200">Mark matched students automatically</span>
                </label>
              </Field>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] sm:grid-cols-4">
              <div className="rounded-lg bg-slate-100/70 px-2.5 py-2 dark:bg-white/5">
                <p className="uppercase tracking-wide text-slate-400">Backend</p>
                <p className="truncate font-medium text-slate-700 dark:text-slate-200">{gallery?.backend || '—'}</p>
              </div>
              <div className="rounded-lg bg-slate-100/70 px-2.5 py-2 dark:bg-white/5">
                <p className="uppercase tracking-wide text-slate-400">Threshold</p>
                <p className="font-medium text-slate-700 dark:text-slate-200">{gallery ? gallery.threshold.toFixed(2) : '—'}</p>
              </div>
              <div className="rounded-lg bg-slate-100/70 px-2.5 py-2 dark:bg-white/5">
                <p className="uppercase tracking-wide text-slate-400">Enrolled</p>
                <p className="font-medium text-slate-700 dark:text-slate-200">{gallery?.enrolled_students ?? '—'}</p>
              </div>
              <div className="rounded-lg bg-slate-100/70 px-2.5 py-2 dark:bg-white/5">
                <p className="uppercase tracking-wide text-slate-400">Templates</p>
                <p className="font-medium text-slate-700 dark:text-slate-200">{gallery?.total_templates ?? '—'}</p>
              </div>
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Detection</h2>
              {result ? (
                <span className="font-mono text-[11px] muted">
                  {result.processing_ms} ms · {faces.length} face(s)
                </span>
              ) : null}
            </div>

            {!result ? (
              <EmptyState icon={ScanFace} title="No frame analysed yet" message="Start the camera and scan, or capture a single frame." />
            ) : faces.length === 0 ? (
              <EmptyState icon={ScanFace} title="No face in frame" message="Move closer to the camera and keep the face well lit and unobstructed." />
            ) : (
              <ul className="space-y-2.5">
                {faces.map((face) => (
                  <li key={face.index} className="rounded-xl border border-slate-200 p-3 dark:border-white/10">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-[13px] font-semibold text-slate-800 dark:text-slate-100">
                          {face.match?.full_name || 'Unidentified face'}
                        </p>
                        <p className="text-[11px] muted">
                          {face.match ? `${face.match.roll_number} · ${face.match.class_name} · ${(face.match.similarity * 100).toFixed(1)}% similarity` : face.message}
                        </p>
                      </div>
                      <Badge className={decisionTone(face.decision)}>{face.decision.replace('_', ' ')}</Badge>
                    </div>

                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {face.candidates.map((c) => (
                        <span key={c.student_id} className="rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[10.5px] text-slate-600 dark:bg-white/5 dark:text-slate-300">
                          {c.roll_number}: {c.similarity.toFixed(3)}
                          {c.already_marked ? ' ✓' : ''}
                        </span>
                      ))}
                    </div>

                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <span className="text-[10.5px] uppercase tracking-wide text-slate-400">
                        liveness {face.liveness?.passed ? 'passed' : 'failed'}
                      </span>
                      {face.liveness?.reasons?.length ? (
                        <span className="text-[10.5px] text-amber-600 dark:text-amber-400">{face.liveness.reasons[0]}</span>
                      ) : null}
                      {face.decision === 'matched' && face.match?.already_marked ? (
                        <Badge className="bg-slate-500/10 text-slate-500">already marked</Badge>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}

            {result?.faces?.some((f) => f.decision === 'uncertain' || f.decision === 'low_quality') ? (
              <div className="mt-3 flex items-start gap-2 rounded-lg bg-amber-500/10 px-3 py-2 text-[12px] text-amber-700 dark:text-amber-300">
                <Info size={14} className="mt-0.5 shrink-0" />
                Uncertain matches are never auto-marked. Confirm the identity visually, then use Manual fallback.
              </div>
            ) : null}
          </Card>

          <Card>
            <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-white">Session log</h2>
            {log.length === 0 ? (
              <p className="text-xs muted">Check-ins recorded in this session appear here.</p>
            ) : (
              <ul className="divide-y divide-slate-100 dark:divide-white/5">
                {log.map((entry, i) => (
                  <li key={`${entry.name}-${i}`} className="flex items-start gap-2 py-2">
                    {entry.kind === 'success' ? (
                      <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-emerald-500" />
                    ) : (
                      <Zap size={15} className="mt-0.5 shrink-0 text-brand-500" />
                    )}
                    <div className="min-w-0">
                      <p className="text-[13px] font-medium text-slate-800 dark:text-slate-100">{entry.name}</p>
                      <p className="text-[11px] muted">
                        {entry.message} · {fmtDateTime(entry.at)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>

      <Modal
        open={manualOpen}
        onClose={() => setManualOpen(false)}
        title="Manual attendance"
        description="Use this when recognition is uncertain, the camera is unavailable, or a student needs human verification."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setManualOpen(false)}>
              Cancel
            </Button>
            <Button onClick={manualCheckIn} loading={manualBusy} disabled={!manualStudent}>
              Mark present
            </Button>
          </>
        }
      >
        <Field label="Student" hint="Only for a student whose identity you have confirmed in person.">
          <Select value={manualStudent} onChange={(e) => setManualStudent(e.target.value)}>
            <option value="">Select a student…</option>
            {students.map((s) => (
              <option key={s.id} value={s.id}>
                {s.roll_number} — {s.full_name} ({s.class_name})
              </option>
            ))}
          </Select>
        </Field>
        <p className="mt-3 rounded-lg bg-slate-100/70 px-3 py-2 text-[11.5px] muted dark:bg-white/5">
          Manual entries are stored with method <span className="font-mono">manual</span> and are auditable. They are never
          presented as AI-verified.
        </p>
      </Modal>
    </div>
  );
}

// ─── pages/Attendance.jsx ───
const EMPTY_MARK = { student_id: '', status: 'present', date: todayISO(), session_label: 'daily', notes: '' };

export function Attendance() {
  const { isStaff, isAdmin } = useAuth();
  const toast = useToast();

  const [filters, setFilters] = useState({
    date_from: daysAgoISO(14),
    date_to: todayISO(),
    class_name: '',
    department_id: '',
    status: '',
    q: '',
  });
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], total: 0, page: 1, pages: 1 });
  const [loading, setLoading] = useState(true);
  const [departments, setDepartments] = useState([]);
  const [classes, setClasses] = useState([]);
  const [students, setStudents] = useState([]);
  const [summary, setSummary] = useState(null);

  const [markOpen, setMarkOpen] = useState(false);
  const [markForm, setMarkForm] = useState(EMPTY_MARK);
  const [saving, setSaving] = useState(false);
  const [correction, setCorrection] = useState(null);
  const [correctionForm, setCorrectionForm] = useState({ status: 'present', reason: '' });
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [bulkBusy, setBulkBusy] = useState(false);

  useEffect(() => {
    api.get('/departments').then(setDepartments).catch(() => {});
    api.get('/students/classes').then(setClasses).catch(() => {});
    api.get('/students?page_size=200').then((r) => setStudents(r.items)).catch(() => {});
    api.get('/attendance/summary').then(setSummary).catch(() => {});
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get(
        `/attendance${qs({
          date_from: filters.date_from,
          date_to: filters.date_to,
          class_name: filters.class_name,
          department_id: filters.department_id,
          status: filters.status,
          q: filters.q.trim(),
          page,
          page_size: 25,
        })}`,
      );
      setData(res);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setLoading(false);
    }
  }, [filters, page, toast]);

  useEffect(() => {
    load();
  }, [load]);

  const refreshAll = () => {
    load();
    api.get('/attendance/summary').then(setSummary).catch(() => {});
  };

  const submitMark = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await api.post('/attendance', {
        student_id: Number(markForm.student_id),
        status: markForm.status,
        date: markForm.date,
        session_label: markForm.session_label || 'daily',
        notes: markForm.notes || null,
      });
      toast.success(`${res.student_name} marked ${res.status}.`);
      setMarkOpen(false);
      setMarkForm(EMPTY_MARK);
      refreshAll();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  const submitCorrection = async () => {
    setSaving(true);
    try {
      await api.patch(`/attendance/${correction.id}`, correctionForm);
      toast.success('Attendance corrected and written to the audit log.');
      setCorrection(null);
      setCorrectionForm({ status: 'present', reason: '' });
      refreshAll();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  const bulkAbsent = async () => {
    setBulkBusy(true);
    try {
      const res = await api.post('/attendance/bulk-absent', {
        date: filters.date_to || todayISO(),
        class_name: filters.class_name || null,
        department_id: filters.department_id || null,
      });
      toast.success(res.detail);
      refreshAll();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBulkBusy(false);
    }
  };

  const removeRecord = async () => {
    setSaving(true);
    try {
      await api.del(`/attendance/${deleteTarget.id}`);
      toast.success('Record deleted.');
      setDeleteTarget(null);
      refreshAll();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  const exportCsv = () => {
    api
      .download(
        `/reports/attendance${qs({ format: 'csv', date_from: filters.date_from, date_to: filters.date_to, class_name: filters.class_name, department_id: filters.department_id, status: filters.status })}`,
        'attendance.csv',
      )
      .catch((err) => toast.error(err.message));
  };

  return (
    <div>
      <PageHeader
        title="Attendance"
        subtitle="Daily records with correction history and duplicate protection."
        actions={
          <>
            <Button variant="secondary" icon={Download} onClick={exportCsv}>
              Export CSV
            </Button>
            {isStaff ? (
              <>
                <Button variant="secondary" icon={UserX} onClick={bulkAbsent} loading={bulkBusy}>
                  Mark unmarked absent
                </Button>
                <Button icon={Plus} onClick={() => setMarkOpen(true)}>
                  Mark attendance
                </Button>
              </>
            ) : null}
          </>
        }
      />

      {summary ? (
        <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-5">
          {[
            ['Students', summary.total_students],
            ['Present', summary.present],
            ['Late', summary.late],
            ['Absent', summary.absent],
            ['Unmarked', summary.unmarked],
          ].map(([label, value]) => (
            <div key={label} className="surface px-3.5 py-2.5">
              <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
              <p className="text-lg font-semibold text-slate-900 dark:text-white">{value}</p>
            </div>
          ))}
        </div>
      ) : null}

      <Card className="mb-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <Field label="From">
            <Input type="date" value={filters.date_from} onChange={(e) => { setPage(1); setFilters({ ...filters, date_from: e.target.value }); }} />
          </Field>
          <Field label="To">
            <Input type="date" value={filters.date_to} onChange={(e) => { setPage(1); setFilters({ ...filters, date_to: e.target.value }); }} />
          </Field>
          <Field label="Class">
            <Select value={filters.class_name} onChange={(e) => { setPage(1); setFilters({ ...filters, class_name: e.target.value }); }}>
              <option value="">All classes</option>
              {classes.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Department">
            <Select value={filters.department_id} onChange={(e) => { setPage(1); setFilters({ ...filters, department_id: e.target.value }); }}>
              <option value="">All</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Status">
            <Select value={filters.status} onChange={(e) => { setPage(1); setFilters({ ...filters, status: e.target.value }); }}>
              <option value="">Any</option>
              <option value="present">Present</option>
              <option value="late">Late</option>
              <option value="absent">Absent</option>
            </Select>
          </Field>
          <Field label="Search">
            <div className="relative">
              <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <Input className="pl-8" placeholder="Name or roll" value={filters.q} onChange={(e) => { setPage(1); setFilters({ ...filters, q: e.target.value }); }} />
            </div>
          </Field>
        </div>
      </Card>

      <div className="surface overflow-hidden">
        {loading ? (
          <TableSkeleton rows={8} cols={6} />
        ) : data.items.length === 0 ? (
          <EmptyState
            icon={CalendarCheck}
            title="No attendance in this range"
            message="Adjust the dates, or mark attendance for the selected class."
            action={isStaff ? <Button icon={Plus} onClick={() => setMarkOpen(true)}>Mark attendance</Button> : null}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="border-b border-slate-200 bg-slate-50/60 dark:border-white/5 dark:bg-white/[0.02]">
                <tr>
                  <th className="th">Date</th>
                  <th className="th">Student</th>
                  <th className="th">Class</th>
                  <th className="th">Status</th>
                  <th className="th">Method</th>
                  <th className="th">Confidence</th>
                  <th className="th">Marked at</th>
                  <th className="th text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {data.items.map((row) => (
                  <tr key={row.id} className="row-hover">
                    <td className="td whitespace-nowrap">{fmtDate(row.date)}</td>
                    <td className="td">
                      <p className="font-medium text-slate-800 dark:text-slate-100">{row.student_name}</p>
                      <p className="text-[11px] muted">{row.roll_number}</p>
                    </td>
                    <td className="td">{row.class_name}</td>
                    <td className="td">
                      <div className="flex items-center gap-1.5">
                        <Badge className={statusTone(row.status)}>{row.status}</Badge>
                        {row.is_corrected ? <span className="text-[10px] uppercase text-slate-400">corrected</span> : null}
                      </div>
                    </td>
                    <td className="td capitalize">{row.method}</td>
                    <td className="td font-mono text-[12px]">{row.confidence != null ? `${(row.confidence * 100).toFixed(1)}%` : '—'}</td>
                    <td className="td text-[12px] muted">{fmtDateTime(row.marked_at)}</td>
                    <td className="td text-right">
                      <div className="flex justify-end gap-1">
                        {isStaff ? (
                          <Button
                            variant="ghost"
                            size="sm"
                            icon={PencilLine}
                            onClick={() => {
                              setCorrection(row);
                              setCorrectionForm({ status: row.status === 'present' ? 'absent' : 'present', reason: '' });
                            }}
                          >
                            Correct
                          </Button>
                        ) : null}
                        {isAdmin ? <Button variant="ghost" size="sm" icon={Trash2} onClick={() => setDeleteTarget(row)} aria-label="Delete record" /> : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={data.page} pages={data.pages} total={data.total} pageSize={25} onPage={setPage} />
      </div>

      <Modal
        open={markOpen}
        onClose={() => setMarkOpen(false)}
        title="Mark attendance"
        description="Manual entries are recorded with method 'manual' and are fully auditable."
        footer={
          <>
            <Button variant="secondary" onClick={() => setMarkOpen(false)}>
              Cancel
            </Button>
            <Button onClick={submitMark} loading={saving} disabled={!markForm.student_id}>
              Save
            </Button>
          </>
        }
      >
        <form onSubmit={submitMark} className="grid gap-4 sm:grid-cols-2">
          <Field label="Student" className="sm:col-span-2">
            <Select required value={markForm.student_id} onChange={(e) => setMarkForm({ ...markForm, student_id: e.target.value })}>
              <option value="">Select a student…</option>
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.roll_number} — {s.full_name} ({s.class_name})
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Status">
            <Select value={markForm.status} onChange={(e) => setMarkForm({ ...markForm, status: e.target.value })}>
              <option value="present">Present</option>
              <option value="late">Late</option>
              <option value="absent">Absent</option>
            </Select>
          </Field>
          <Field label="Date">
            <Input type="date" value={markForm.date} onChange={(e) => setMarkForm({ ...markForm, date: e.target.value })} />
          </Field>
          <Field label="Session" hint="Unique per student, date and session.">
            <Input value={markForm.session_label} onChange={(e) => setMarkForm({ ...markForm, session_label: e.target.value })} />
          </Field>
          <Field label="Notes">
            <Input value={markForm.notes} onChange={(e) => setMarkForm({ ...markForm, notes: e.target.value })} placeholder="Optional context" />
          </Field>
        </form>
      </Modal>

      <Modal
        open={Boolean(correction)}
        onClose={() => setCorrection(null)}
        title="Correct attendance"
        description="A reason is mandatory; the previous value is kept in the audit log."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setCorrection(null)}>
              Cancel
            </Button>
            <Button onClick={submitCorrection} loading={saving} disabled={correctionForm.reason.trim().length < 3}>
              Save correction
            </Button>
          </>
        }
      >
        {correction ? (
          <div className="space-y-4">
            <div className="rounded-lg bg-slate-100/70 px-3 py-2 text-[12.5px] dark:bg-white/5">
              <p className="font-medium text-slate-800 dark:text-slate-100">{correction.student_name}</p>
              <p className="muted">
                {fmtDate(correction.date)} · currently <span className="font-semibold">{correction.status}</span> via {correction.method}
              </p>
            </div>
            <Field label="New status">
              <Select value={correctionForm.status} onChange={(e) => setCorrectionForm({ ...correctionForm, status: e.target.value })}>
                <option value="present">Present</option>
                <option value="late">Late</option>
                <option value="absent">Absent</option>
              </Select>
            </Field>
            <Field label="Reason (required)">
              <Textarea
                value={correctionForm.reason}
                onChange={(e) => setCorrectionForm({ ...correctionForm, reason: e.target.value })}
                placeholder="e.g. Student was present; camera did not capture the face"
              />
            </Field>
          </div>
        ) : null}
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete attendance record"
        message={`This removes the ${deleteTarget?.status} record for ${deleteTarget?.student_name} on ${deleteTarget ? fmtDate(deleteTarget.date) : ''}. The deletion is audited.`}
        confirmLabel="Delete record"
        danger
        loading={saving}
        onConfirm={removeRecord}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
