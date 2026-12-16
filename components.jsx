// Layout shell, camera capture and the student profile dialog
import { api, cn, fmtDate, fmtDateTime, pct, statusTone } from './api';
import { Avatar, Badge, Button, ConfirmDialog, EmptyState, Field, Input, Modal, Select, Skeleton, Tabs, Textarea, useAuth, useTheme, useToast } from './ui';
import { Activity, BarChart3, BrainCircuit, CalendarCheck, Camera, CameraOff, CheckCircle2, FileSpreadsheet, ImageOff, LayoutDashboard, LogOut, Menu, Moon, RefreshCw, ScanFace, Settings, ShieldCheck, ShieldOff, Sun, SwitchCamera, Trash2, UserCog, Users, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';

// ─── components/Layout.jsx ───
const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/students', label: 'Students', icon: Users },
  { to: '/recognition', label: 'Face Attendance', icon: ScanFace, staffOnly: true },
  { to: '/attendance', label: 'Attendance', icon: CalendarCheck },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/ml', label: 'ML Studio', icon: BrainCircuit },
  { to: '/reports', label: 'Reports', icon: FileSpreadsheet },
  { to: '/audit', label: 'Audit Log', icon: ShieldCheck, adminOnly: true },
  { to: '/settings', label: 'Settings', icon: Settings },
];

const TITLES = {
  '/': 'Dashboard',
  '/students': 'Students',
  '/recognition': 'Face Attendance',
  '/attendance': 'Attendance',
  '/analytics': 'Analytics',
  '/ml': 'ML Studio',
  '/reports': 'Reports',
  '/audit': 'Audit Log',
  '/settings': 'Settings',
};

function Brand({ compact }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="relative grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-brand-500 to-violet-500 text-white shadow-glow">
        <ScanFace size={18} />
      </span>
      {!compact ? (
        <div className="leading-tight">
          <p className="text-sm font-semibold tracking-tight text-slate-900 dark:text-white">SmartAttend AI</p>
          <p className="text-[10.5px] font-medium uppercase tracking-[0.14em] text-slate-400">Attendance intelligence</p>
        </div>
      ) : null}
    </div>
  );
}

export function Layout() {
  const { user, logout, isAdmin, isStaff } = useAuth();
  const { theme, toggle } = useTheme();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  const items = NAV.filter((item) => (!item.adminOnly || isAdmin) && (!item.staffOnly || isStaff));
  const title = TITLES[location.pathname] || 'SmartAttend AI';

  const navList = (
    <nav className="flex flex-1 flex-col gap-1 px-3">
      {items.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            cn(
              'group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition',
              isActive
                ? 'bg-brand-500/10 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-white',
            )
          }
        >
          <Icon size={18} className="shrink-0" />
          <span className="truncate">{label}</span>
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-[#070b16]">
      {/* desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col border-r border-slate-200 bg-white/70 py-5 backdrop-blur-xl dark:border-white/5 dark:bg-white/[0.02] lg:flex">
        <div className="mb-6 px-5">
          <Brand />
        </div>
        {navList}
        <div className="mt-4 px-3">
          <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 dark:border-white/5 dark:bg-white/[0.03]">
            <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              <Activity size={12} /> System
            </p>
            <p className="mt-1 text-xs muted">Face templates stay on your server. Nothing leaves the deployment.</p>
          </div>
        </div>
      </aside>

      {/* mobile drawer */}
      {open ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={() => setOpen(false)} />
          <div className="relative z-10 flex h-full w-[264px] animate-slide-in flex-col border-r border-slate-200 bg-white py-5 dark:border-white/10 dark:bg-[#0b1220]">
            <div className="mb-6 flex items-center justify-between px-4">
              <Brand />
              <button onClick={() => setOpen(false)} aria-label="Close menu" className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-white/10">
                <X size={18} />
              </button>
            </div>
            {navList}
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-slate-200 bg-white/80 px-4 backdrop-blur-xl dark:border-white/5 dark:bg-[#070b16]/80 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button onClick={() => setOpen(true)} aria-label="Open menu" className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-white/10 lg:hidden">
              <Menu size={18} />
            </button>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-900 dark:text-white">{title}</p>
              <p className="hidden text-[11px] uppercase tracking-wider text-slate-400 sm:block">
                {new Date().toLocaleDateString('en-IN', { weekday: 'long', day: '2-digit', month: 'long', year: 'numeric' })}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2">
            <button
              onClick={toggle}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
              className="rounded-xl border border-slate-200 bg-white p-2 text-slate-600 transition hover:bg-slate-50 dark:border-white/10 dark:bg-white/5 dark:text-slate-300 dark:hover:bg-white/10"
            >
              {theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
            </button>

            <div className="hidden items-center gap-2 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 dark:border-white/10 dark:bg-white/5 sm:flex">
              <Avatar name={user?.full_name} size={28} />
              <div className="leading-tight">
                <p className="max-w-[140px] truncate text-[13px] font-medium text-slate-800 dark:text-slate-100">{user?.full_name}</p>
                <p className="text-[10px] uppercase tracking-wider text-slate-400">{user?.role}</p>
              </div>
            </div>

            <Button variant="ghost" size="sm" icon={LogOut} onClick={() => { logout(); navigate('/login'); }} aria-label="Sign out">
              <span className="hidden sm:inline">Sign out</span>
            </Button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-5 pb-24 sm:px-6 sm:py-6 lg:pb-8">
          <Outlet />
        </main>
      </div>

      {/* mobile bottom nav */}
      <nav className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-slate-200 bg-white/95 px-1 py-1.5 backdrop-blur-xl dark:border-white/10 dark:bg-[#0b1220]/95 lg:hidden">
        {items.slice(0, 5).map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              cn(
                'flex min-w-0 flex-1 flex-col items-center gap-0.5 rounded-lg px-1 py-1.5 text-[10px] font-medium transition',
                isActive ? 'text-brand-600 dark:text-brand-300' : 'text-slate-500 dark:text-slate-400',
              )
            }
          >
            <Icon size={19} />
            <span className="truncate">{label.split(' ')[0]}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

// ─── components/CameraCapture.jsx ───
/**
 * Browser camera with capture-to-base64 and an optional live capture loop.
 * Works on Android Chrome and desktop; switches between front and rear cameras
 * when the device exposes more than one video input.
 */
export function CameraCapture({
  onFrame,
  live = false,
  intervalMs = 1600,
  className,
  overlay,
  captureLabel = 'Capture',
  height = 'h-[300px] sm:h-[360px]',
}) {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const timerRef = useRef(null);
  const busyRef = useRef(false);

  const [active, setActive] = useState(false);
  const [error, setError] = useState('');
  const [devices, setDevices] = useState([]);
  const [deviceIndex, setDeviceIndex] = useState(0);
  const [starting, setStarting] = useState(false);

  const stop = useCallback(() => {
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setActive(false);
  }, []);

  const start = useCallback(
    async (deviceId) => {
      setStarting(true);
      setError('');
      try {
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error('This browser does not expose a camera API. Use HTTPS or localhost.');
        }
        streamRef.current?.getTracks().forEach((t) => t.stop());
        const constraints = {
          audio: false,
          video: deviceId
            ? { deviceId: { exact: deviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
            : { facingMode: { ideal: 'user' }, width: { ideal: 1280 }, height: { ideal: 720 } },
        };
        const stream = await navigator.mediaDevices.getUserMedia(constraints);
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => {});
        }
        setActive(true);
        const list = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput');
        setDevices(list);
      } catch (err) {
        const message =
          err?.name === 'NotAllowedError'
            ? 'Camera permission was blocked. Allow camera access in the browser settings and try again.'
            : err?.name === 'NotFoundError'
              ? 'No camera was found on this device.'
              : err?.message || 'Could not start the camera.';
        setError(message);
        setActive(false);
      } finally {
        setStarting(false);
      }
    },
    [],
  );

  const grabFrame = useCallback(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || !video.videoWidth) return null;
    const maxWidth = 960;
    const scale = Math.min(1, maxWidth / video.videoWidth);
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.86);
  }, []);

  const capture = useCallback(async () => {
    if (busyRef.current) return;
    const frame = grabFrame();
    if (!frame || !onFrame) return;
    busyRef.current = true;
    try {
      await onFrame(frame);
    } finally {
      busyRef.current = false;
    }
  }, [grabFrame, onFrame]);

  useEffect(() => {
    if (!live || !active) {
      if (timerRef.current) clearInterval(timerRef.current);
      timerRef.current = null;
      return undefined;
    }
    capture();
    timerRef.current = setInterval(capture, intervalMs);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      timerRef.current = null;
    };
  }, [live, active, intervalMs, capture]);

  useEffect(() => () => stop(), [stop]);

  const switchCamera = () => {
    if (devices.length < 2) {
      start();
      return;
    }
    const next = (deviceIndex + 1) % devices.length;
    setDeviceIndex(next);
    start(devices[next].deviceId);
  };

  return (
    <div className={cn('surface overflow-hidden', className)}>
      <div className={cn('relative w-full bg-slate-900', height)}>
        <video ref={videoRef} playsInline muted autoPlay className={cn('h-full w-full object-cover', !active && 'opacity-0')} />
        <canvas ref={canvasRef} className="hidden" />

        {!active ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 px-6 text-center text-slate-300">
            <span className="rounded-2xl bg-white/5 p-3">
              <CameraOff size={22} />
            </span>
            <p className="max-w-xs text-sm">{error || 'Camera is off. Start it to take attendance with face recognition.'}</p>
            <Button onClick={() => start(devices[deviceIndex]?.deviceId)} loading={starting} icon={Camera}>
              Start camera
            </Button>
          </div>
        ) : (
          <>
            <div className="pointer-events-none absolute inset-0">
              <div className="absolute inset-x-[12%] inset-y-[10%] rounded-3xl border-2 border-white/25" />
              {live ? <div className="absolute inset-x-[12%] h-0.5 animate-scanline bg-brand-400/80 shadow-[0_0_18px_2px_rgba(99,102,241,0.7)]" /> : null}
            </div>
            {overlay}
            <div className="absolute right-3 top-3 flex items-center gap-1.5">
              {devices.length > 1 ? (
                <button
                  onClick={switchCamera}
                  aria-label="Switch camera"
                  className="rounded-lg bg-black/45 p-2 text-white backdrop-blur transition hover:bg-black/60"
                >
                  <SwitchCamera size={16} />
                </button>
              ) : null}
              <button onClick={() => start(devices[deviceIndex]?.deviceId)} aria-label="Restart camera" className="rounded-lg bg-black/45 p-2 text-white backdrop-blur transition hover:bg-black/60">
                <RefreshCw size={16} />
              </button>
            </div>
            {live ? (
              <span className="absolute left-3 top-3 flex items-center gap-1.5 rounded-full bg-rose-600/90 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wide text-white">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" /> Live
              </span>
            ) : null}
          </>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-4 py-3 dark:border-white/10">
        <p className="text-xs muted">{active ? 'Frame is processed on your server — no third-party upload.' : 'Camera idle'}</p>
        <div className="flex gap-2">
          {active ? (
            <Button variant="secondary" size="sm" onClick={stop}>
              Stop
            </Button>
          ) : null}
          <Button size="sm" icon={Camera} onClick={capture} disabled={!active}>
            {captureLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}

// ─── components/StudentDetail.jsx ───
export function StudentDetail({ studentId, open, onClose, departments = [] }) {
  const { isStaff, isAdmin } = useAuth();
  const toast = useToast();

  const [tab, setTab] = useState('overview');
  const [student, setStudent] = useState(null);
  const [loading, setLoading] = useState(false);
  const [samples, setSamples] = useState([]);
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState(false);
  const [confirmDeleteSamples, setConfirmDeleteSamples] = useState(false);
  const [edit, setEdit] = useState(null);
  const [consentRef, setConsentRef] = useState('');

  const loadStudent = useCallback(async () => {
    if (!studentId) return;
    setLoading(true);
    try {
      const [detail, faces, attendance] = await Promise.all([
        api.get(`/students/${studentId}`),
        isStaff ? api.get(`/students/${studentId}/faces`).catch(() => []) : Promise.resolve([]),
        api.get(`/students/${studentId}/attendance?days=45`).catch(() => []),
      ]);
      setStudent(detail);
      setSamples(faces);
      setHistory(attendance);
      setEdit({
        full_name: detail.full_name,
        email: detail.email || '',
        phone: detail.phone || '',
        department_id: detail.department_id || '',
        class_name: detail.class_name,
        year: detail.year,
        roll_number: detail.roll_number,
      });
    } catch (err) {
      toast.error(err.message);
      onClose?.();
    } finally {
      setLoading(false);
    }
  }, [studentId, isStaff, toast, onClose]);

  useEffect(() => {
    if (open && studentId) {
      setTab('overview');
      loadStudent();
    }
  }, [open, studentId, loadStudent]);

  const grantConsent = async () => {
    setBusy(true);
    try {
      await api.post(`/students/${studentId}/consent`, { granted: true, reference: consentRef || null });
      toast.success('Consent recorded. Face samples can now be captured.');
      setConsentRef('');
      loadStudent();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };

  const revokeConsent = async () => {
    setBusy(true);
    try {
      await api.post(`/students/${studentId}/consent`, { granted: false });
      toast.success('Consent revoked and all face templates deleted.');
      loadStudent();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };

  const enrollFrame = async (dataUrl) => {
    try {
      const form = new FormData();
      form.append('image_base64', dataUrl);
      form.append('source', 'enrollment');
      const res = await api.postForm(`/students/${studentId}/faces`, form);
      toast.success(`Sample ${res.face_samples} stored${res.messages?.length ? ` — ${res.messages[0]}` : ''}`);
      loadStudent();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const deleteAllSamples = async () => {
    setBusy(true);
    try {
      await api.del(`/students/${studentId}/faces`);
      toast.success('All face templates deleted.');
      setConfirmDeleteSamples(false);
      loadStudent();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };

  const deleteSample = async (id) => {
    try {
      await api.del(`/students/${studentId}/faces/${id}`);
      toast.success('Sample deleted.');
      loadStudent();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const saveEdit = async () => {
    setBusy(true);
    try {
      await api.patch(`/students/${studentId}`, {
        ...edit,
        email: edit.email || null,
        phone: edit.phone || null,
        department_id: edit.department_id ? Number(edit.department_id) : null,
        year: Number(edit.year),
      });
      toast.success('Student updated.');
      loadStudent();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Modal open={open} onClose={onClose} title="Student profile" size="xl">
        {loading || !student ? (
          <div className="space-y-3">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-40 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-center gap-3">
                <Avatar name={student.full_name} size={52} />
                <div>
                  <p className="text-base font-semibold text-slate-900 dark:text-white">{student.full_name}</p>
                  <p className="text-xs muted">
                    {student.roll_number} · {student.class_name} · {student.department_name || 'Unassigned'}
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    <Badge
                      className={
                        student.consent_status === 'granted'
                          ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                          : student.consent_status === 'revoked'
                            ? 'bg-rose-500/10 text-rose-600 dark:text-rose-400'
                            : 'bg-amber-500/10 text-amber-600 dark:text-amber-400'
                      }
                    >
                      consent: {student.consent_status}
                    </Badge>
                    <Badge className="bg-slate-500/10 text-slate-600 dark:text-slate-300">{student.face_samples} samples</Badge>
                    <Badge className="bg-brand-500/10 text-brand-600 dark:text-brand-300">{pct(student.attendance_percentage)} attendance</Badge>
                  </div>
                </div>
              </div>
              <div className="text-right text-xs muted">
                <p>Student ID: <span className="font-mono text-slate-700 dark:text-slate-200">{student.student_id}</span></p>
                <p>Joined {fmtDate(student.created_at)}</p>
                <p>{student.present_days}/{student.total_days} sessions attended</p>
              </div>
            </div>

            <div className="mt-5">
              <Tabs
                tabs={[
                  { value: 'overview', label: 'Overview' },
                  { value: 'faces', label: `Face samples (${samples.length})` },
                  { value: 'attendance', label: 'Attendance' },
                ]}
                active={tab}
                onChange={setTab}
              />
            </div>

            <div className="mt-4">
              {tab === 'overview' ? (
                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-slate-200 p-4 dark:border-white/10">
                    <p className="mb-3 flex items-center gap-1.5 text-[13px] font-semibold text-slate-800 dark:text-slate-100">
                      <ShieldCheck size={15} /> Biometric consent
                    </p>
                    {student.consent_status === 'granted' ? (
                      <div className="space-y-3">
                        <p className="text-xs muted">
                          Granted {student.consent_at ? fmtDate(student.consent_at) : ''}
                          {student.consent_reference ? ` · ref ${student.consent_reference}` : ''}
                        </p>
                        <Button variant="secondary" size="sm" icon={ShieldOff} onClick={revokeConsent} loading={busy}>
                          Revoke consent & delete templates
                        </Button>
                      </div>
                    ) : (
                      <div className="space-y-3">
                        <p className="text-xs muted">
                          No face sample can be stored until consent is recorded. Ask the student to read and sign the
                          biometric consent form first.
                        </p>
                        <Field label="Consent reference (form ID / date)">
                          <Input value={consentRef} onChange={(e) => setConsentRef(e.target.value)} placeholder="CONSENT-2026-014" />
                        </Field>
                        <Button size="sm" icon={ShieldCheck} onClick={grantConsent} loading={busy}>
                          Record consent
                        </Button>
                      </div>
                    )}
                  </div>

                  <div className="rounded-xl border border-slate-200 p-4 dark:border-white/10">
                    <p className="mb-3 flex items-center gap-1.5 text-[13px] font-semibold text-slate-800 dark:text-slate-100">
                      <UserCog size={15} /> Edit details
                    </p>
                    {isStaff && edit ? (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <Field label="Full name" className="sm:col-span-2">
                          <Input value={edit.full_name} onChange={(e) => setEdit({ ...edit, full_name: e.target.value })} />
                        </Field>
                        <Field label="Email">
                          <Input value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} />
                        </Field>
                        <Field label="Phone">
                          <Input value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} />
                        </Field>
                        <Field label="Department">
                          <Select value={edit.department_id} onChange={(e) => setEdit({ ...edit, department_id: e.target.value })}>
                            <option value="">Unassigned</option>
                            {departments.map((d) => (
                              <option key={d.id} value={d.id}>
                                {d.code}
                              </option>
                            ))}
                          </Select>
                        </Field>
                        <Field label="Class">
                          <Input value={edit.class_name} onChange={(e) => setEdit({ ...edit, class_name: e.target.value })} />
                        </Field>
                        <div className="sm:col-span-2">
                          <Button size="sm" onClick={saveEdit} loading={busy}>
                            Save changes
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <p className="text-xs muted">Only staff accounts can edit student records.</p>
                    )}
                  </div>
                </div>
              ) : null}

              {tab === 'faces' ? (
                <div className="space-y-4">
                  {student.consent_status !== 'granted' ? (
                    <EmptyState
                      icon={ShieldOff}
                      title="Consent required"
                      message="Record biometric consent in the Overview tab before capturing face samples."
                    />
                  ) : (
                    <>
                      <CameraCapture
                        captureLabel="Capture sample"
                        onFrame={enrollFrame}
                        height="h-[260px] sm:h-[300px]"
                      />
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs muted">
                        <span>
                          Aim for {Math.max(3, samples.length)} samples: front, slight left, slight right, with and without glasses.
                          Each capture stores a numeric template only.
                        </span>
                        {samples.length ? (
                          <Button variant="secondary" size="sm" icon={Trash2} onClick={() => setConfirmDeleteSamples(true)}>
                            Delete all templates
                          </Button>
                        ) : null}
                      </div>
                      {samples.length ? (
                        <ul className="grid gap-2 sm:grid-cols-2">
                          {samples.map((sample) => (
                            <li key={sample.id} className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 px-3 py-2 dark:border-white/10">
                              <div className="min-w-0">
                                <p className="truncate text-[13px] font-medium text-slate-800 dark:text-slate-100">
                                  {sample.model_name} · {sample.dimension}-d
                                </p>
                                <p className="text-[11px] muted">
                                  quality {(sample.quality * 100).toFixed(0)}% · {sample.source} · {fmtDate(sample.created_at)}
                                </p>
                              </div>
                              <Button variant="ghost" size="sm" icon={Trash2} onClick={() => deleteSample(sample.id)} aria-label="Delete sample" />
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <EmptyState icon={ImageOff} title="No face templates yet" message="Capture at least 3 samples so recognition has enough evidence." />
                      )}
                    </>
                  )}
                </div>
              ) : null}

              {tab === 'attendance' ? (
                history.length ? (
                  <ul className="divide-y divide-slate-100 dark:divide-white/5">
                    {history.map((rec) => (
                      <li key={rec.id} className="flex items-center justify-between gap-3 py-2.5">
                        <div>
                          <p className="text-[13px] font-medium text-slate-800 dark:text-slate-100">{fmtDate(rec.date)}</p>
                          <p className="text-[11px] muted">
                            {rec.method}
                            {rec.confidence != null ? ` · ${(rec.confidence * 100).toFixed(1)}%` : ''} · {fmtDateTime(rec.marked_at)}
                            {rec.is_corrected ? ' · corrected' : ''}
                          </p>
                        </div>
                        <Badge className={statusTone(rec.status)}>{rec.status}</Badge>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <EmptyState icon={CheckCircle2} title="No attendance recorded" message="This student has no attendance in the last 45 days." />
                )
              ) : null}
            </div>
          </>
        )}
      </Modal>

      <ConfirmDialog
        open={confirmDeleteSamples}
        title="Delete all face templates"
        message="Recognition will stop working for this student until new samples are captured. Attendance history is kept."
        confirmLabel="Delete templates"
        danger
        loading={busy}
        onConfirm={deleteAllSamples}
        onCancel={() => setConfirmDeleteSamples(false)}
      />
    </>
  );
}
