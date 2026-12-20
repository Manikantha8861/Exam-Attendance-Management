"use client";

import { useState, type FormEvent } from "react";
import { request, type CatalogRow } from "./academic-transport";

type Student = { id: string; usn: string; student_name: string; student_email: string;
  academic_year_id: string; programme_id: string; course_id: string | null; is_active: boolean; version: number };
type Registration = { id: string; student_id: string; exam_id: string; subject_id: string;
  status: string; version: number; currently_eligible: boolean; snapshot: { usn: string; student_name: string; exam_name: string; subject_code: string } };
type Page<T> = { total: number; items: T[] };
type Eligibility = { id: string; version: number; status: string };
type ImportInput = { [key: string]: string | number };
type PreviewRow = { input: ImportInput; resolved: unknown; errors: string[] };
type Preview = { batch_id: string; rows: PreviewRow[]; expires_at: string };

async function uploadWorkbook(exam: string, file: File): Promise<Preview> {
  await fetch("/api/v1/auth/csrf", { credentials: "same-origin", cache: "no-store" });
  const token = document.cookie.split("; ").find((part) => part.startsWith("admiezo_attendance_csrf="))?.split("=")[1];
  const body = new FormData();
  body.set("exam_id", exam);
  body.set("file", file);
  const response = await fetch("/api/v1/registry/imports/preview-file", {
    method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": decodeURIComponent(token || "") }, body,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Workbook preview failed.");
  return data as Preview;
}

export function StudentRegistry() {
  const [catalog, setCatalog] = useState<Record<string, CatalogRow[]>>({});
  const [students, setStudents] = useState<Page<Student>>({ total: 0, items: [] });
  const [registrations, setRegistrations] = useState<Page<Registration>>({ total: 0, items: [] });
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [filterExam, setFilterExam] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [exam, setExam] = useState("");
  const [student, setStudent] = useState("");
  const [subject, setSubject] = useState("");
  const [eligibility, setEligibility] = useState<Eligibility | null>(null);
  const [editStudent, setEditStudent] = useState("");
  const [editRegistration, setEditRegistration] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [message, setMessage] = useState("");
  const [history, setHistory] = useState("");
  const [programme, setProgramme] = useState("");
  const [course, setCourse] = useState("");

  async function run(action: () => Promise<void>) {
    try { await action(); } catch (err) { setMessage((err as Error).message); }
  }
  async function loadCatalog() {
    const kinds = ["years", "programmes", "courses", "subjects", "exam-sessions"];
    const values = await Promise.all(kinds.map((kind) => request<CatalogRow[]>(`/api/v1/academic/catalog/${kind}`)));
    setCatalog(Object.fromEntries(kinds.map((kind, i) => [kind, values[i]])));
  }
  async function loadLists(nextOffset = 0) {
    const query = new URLSearchParams({ search, offset: String(nextOffset), limit: "50" });
    const regQuery = new URLSearchParams(query);
    if (filterExam) regQuery.set("exam_id", filterExam);
    if (filterStatus) regQuery.set("status", filterStatus);
    const [s, r] = await Promise.all([
      request<Page<Student>>(`/api/v1/registry/students?${query}`),
      request<Page<Registration>>(`/api/v1/registry/registrations?${regQuery}`),
    ]);
    setStudents(s); setRegistrations(r); setOffset(nextOffset);
  }
  async function load() {
    await Promise.all([loadCatalog(), loadLists()]); setMessage("Records loaded.");
  }
  async function createStudent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget, data = new FormData(form);
    await run(async () => {
      await request("/api/v1/registry/students", { values: {
        usn: data.get("usn"), student_name: data.get("name"), student_email: data.get("email"),
        academic_year: data.get("year"), programme, course: course || null,
        semester: data.get("semester") ? Number(data.get("semester")) : null,
      } });
      form.reset(); setProgramme(""); setCourse(""); await loadLists(); setMessage("Student created.");
    });
  }
  async function correctStudent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget, data = new FormData(form);
    const row = students.items.find((item) => item.id === editStudent);
    if (!row) return;
    await run(async () => {
      await request(`/api/v1/registry/students/${row.id}/correct`, {
        values: { student_name: data.get("name"), is_active: data.get("active") === "yes" },
        version: row.version, reason: data.get("reason"),
      });
      setEditStudent(""); await loadLists(); setMessage("Student corrected.");
    });
  }
  async function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget, data = new FormData(form);
    await run(async () => {
      await request("/api/v1/registry/eligibilities", {
        student_id: student, exam_id: exam, subject_id: subject, status: data.get("status"),
        reason: data.get("reason"), version: eligibility?.version ?? null,
      });
      setEligibility(null); form.reset(); setMessage("Eligibility reviewed.");
    });
  }
  async function findEligibility() {
    const query = new URLSearchParams({ student_id: student, exam_id: exam, subject_id: subject });
    const result = await request<Page<Eligibility>>(`/api/v1/registry/eligibilities?${query}`);
    setEligibility(result.items[0] ?? null);
    setMessage(result.items.length ? "Existing eligibility loaded." : "No existing eligibility.");
  }
  async function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await run(async () => {
      await request("/api/v1/registry/registrations", { student_id: student, exam_id: exam, subject_id: subject });
      await loadLists(); setMessage("Registration created.");
    });
  }
  async function correctRegistration(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget, data = new FormData(form);
    const row = registrations.items.find((item) => item.id === editRegistration);
    if (!row) return;
    await run(async () => {
      await request(`/api/v1/registry/registrations/${row.id}/correct`, {
        status: data.get("status"), reason: data.get("reason"), version: row.version,
      });
      setEditRegistration(""); await loadLists(); setMessage("Registration corrected.");
    });
  }
  async function previewFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = new FormData(event.currentTarget).get("file");
    if (!(file instanceof File) || !exam) return;
    setPreview(null);
    await run(async () => { setPreview(await uploadWorkbook(exam, file)); setMessage("Review all rows before commit."); });
  }
  async function revalidate() {
    if (!preview || !exam) return;
    const rows = preview.rows.map((row) => row.input);
    setPreview(null);
    await run(async () => {
      setPreview(await request<Preview>("/api/v1/registry/imports/preview", { exam_id: exam, rows }));
      setMessage("Rows revalidated.");
    });
  }
  async function commit() {
    if (!preview) return;
    await run(async () => {
      const result = await request<{ created: number }>(`/api/v1/registry/imports/${preview.batch_id}/commit`, {});
      setPreview(null); await loadLists(); setMessage(`Imported ${result.created} registrations.`);
    });
  }
  const chosenStudent = students.items.find((item) => item.id === editStudent);
  const availableSubjects = (catalog.subjects ?? []).filter((s) => s.is_active);
  const selectedStudent = students.items.find((s) => s.id === student);
  const matchingSubjects = availableSubjects.filter((s) => !selectedStudent ||
    (s.programme_id === selectedStudent.programme_id && (!s.course_id || s.course_id === selectedStudent.course_id)));
  const complete = preview && preview.rows.length > 0 && preview.rows.every((r) => !r.errors.length && r.resolved);

  return <section className="registry">
    <p><a href="/academic">Sign in or complete privileged verification</a></p>
    <p role="status">{message}</p>
    <button onClick={() => run(load)}>Load workspace</button>
    <h2>Search</h2>
    <form onSubmit={(e) => { e.preventDefault(); run(() => loadLists()); }}>
      <input aria-label="Search USN, name or subject" value={search} onChange={(e) => setSearch(e.target.value)} />
      <label>Registration examination<select value={filterExam} onChange={(e) => setFilterExam(e.target.value)}>
        <option value="">All examinations</option>{(catalog["exam-sessions"] ?? []).map((r) =>
          <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
      <label>Registration status<select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}>
        <option value="">All statuses</option>{["registered", "withdrawn", "cancelled", "pending"].map((s) =>
          <option key={s}>{s}</option>)}</select></label>
      <button>Search</button>
    </form>
    <p>Students: {students.total} · Registrations: {registrations.total} · Offset: {offset}</p>
    <button disabled={!offset} onClick={() => run(() => loadLists(Math.max(0, offset - 50)))}>Previous</button>
    <button disabled={offset + 50 >= Math.max(students.total, registrations.total)}
      onClick={() => run(() => loadLists(offset + 50))}>Next</button>
    <h3>Students</h3>
    <ul>{students.items.map((s) => <li key={s.id}>{s.usn} — {s.student_name} {s.is_active ? "" : "(inactive)"}{" "}
      <button onClick={() => setEditStudent(s.id)}>Correct</button>{" "}
      <button onClick={() => run(async () => {
        setHistory(JSON.stringify(await request(`/api/v1/registry/students/${s.id}/history`), null, 2));
      })}>History</button></li>)}</ul>
    {chosenStudent && <form key={chosenStudent.id} onSubmit={correctStudent}>
      <label>Name<input name="name" defaultValue={chosenStudent.student_name} required /></label>
      <label>Active<select name="active" defaultValue={chosenStudent.is_active ? "yes" : "no"}>
        <option value="yes">Active</option><option value="no">Inactive</option></select></label>
      <label>Reason<input name="reason" minLength={8} required /></label><button>Save correction</button>
    </form>}
    <h3>Create student</h3>
    <form onSubmit={createStudent}>
      <label>USN<input name="usn" required maxLength={40} /></label>
      <label>Name<input name="name" required maxLength={180} /></label>
      <label>Email (optional)<input name="email" type="email" /></label>
      <label>Academic year<select name="year" required><option value="">Select</option>
        {(catalog.years ?? []).filter((r) => r.is_active).map((r) => <option key={r.id} value={r.id}>{String(r.label)}</option>)}
      </select></label>
      <label>Programme<select value={programme} required onChange={(e) => { setProgramme(e.target.value); setCourse(""); }}>
        <option value="">Select</option>{(catalog.programmes ?? []).filter((r) => r.is_active)
          .map((r) => <option key={r.id} value={r.id}>{r.code} — {r.name}</option>)}</select></label>
      <label>Course<select value={course} onChange={(e) => setCourse(e.target.value)}><option value="">No course</option>
        {(catalog.courses ?? []).filter((r) => r.is_active && r.programme_id === programme)
          .map((r) => <option key={r.id} value={r.id}>{r.code} — {r.name}</option>)}</select></label>
      <label>Semester (optional)<input name="semester" type="number" min="1" max="32767" /></label>
      <button>Create student</button>
    </form>
    <h2>Examination registration</h2>
    <label>Examination<select value={exam} onChange={(e) => {
      setExam(e.target.value); setEligibility(null); setPreview(null);
    }}><option value="">Select examination</option>
      {(catalog["exam-sessions"] ?? []).filter((r) => r.is_active).map((r) =>
        <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
    <label>Student<select value={student} onChange={(e) => { setStudent(e.target.value); setSubject(""); setEligibility(null); }}>
      <option value="">Select from current results</option>{students.items.filter((s) => s.is_active)
        .map((s) => <option key={s.id} value={s.id}>{s.usn} — {s.student_name}</option>)}</select></label>
    <label>Subject<select value={subject} onChange={(e) => { setSubject(e.target.value); setEligibility(null); }}>
      <option value="">Select subject</option>{matchingSubjects.map((s) =>
        <option key={s.id} value={s.id}>{s.code} — {s.name} ({s.course_id || "course-less"})</option>)}</select></label>
    <button disabled={!student || !exam || !subject} onClick={() => run(findEligibility)}>Load eligibility</button>
    <form onSubmit={review}>
      <label>Eligibility<select name="status" required><option value="">Select decision</option>
        {["eligible", "ineligible", "conditionally_eligible", "under_review"].map((v) => <option key={v}>{v}</option>)}
      </select></label>
      <label>Reason<input name="reason" minLength={8} required /></label>
      <button disabled={!student || !exam || !subject}>Record eligibility</button>
    </form>
    <button disabled={!student || !exam || !subject} onClick={() => run(async () => {
      await request("/api/v1/registry/registrations", { student_id: student, exam_id: exam, subject_id: subject });
      await loadLists(); setMessage("Registration created.");
    })}>Register verified student</button>
    <ul>{registrations.items.map((r) => <li key={r.id}>{r.snapshot.usn} — {r.snapshot.subject_code} — {r.status} {!r.currently_eligible && "(eligibility review required)"}{" "}
      <button onClick={() => setEditRegistration(r.id)}>Correct</button>{" "}
      <button onClick={() => run(async () => {
        setHistory(JSON.stringify(await request(`/api/v1/registry/registrations/${r.id}/history`), null, 2));
      })}>History</button></li>)}</ul>
    {editRegistration && <form onSubmit={correctRegistration}>
      <label>Status<select name="status">{["registered", "withdrawn", "cancelled", "pending"].map((s) =>
        <option key={s}>{s}</option>)}</select></label>
      <label>Reason<input name="reason" minLength={8} required /></label><button>Correct registration</button>
    </form>}
    {history && <details open><summary>Correction history</summary><pre>{history}</pre>
      <button onClick={() => setHistory("")}>Close history</button></details>}
    <h2>Registration workbook</h2>
    <p>Select the examination above. Workbook exam codes are informational. Names and Subject codes must match the selected catalog.</p>
    <a href="/api/v1/registry/imports/template">Download template</a>
    <form onSubmit={previewFile}>
      <input name="file" type="file" accept=".xlsx" required />
      <button disabled={!exam}>Preview workbook</button>
    </form>
    {preview && <section>
      {preview.rows.map((r, index) => <div key={index}>
        <p>Row {String(r.input.row_number || index + 2)} · {String(r.input.usn || "")} · {String(r.input.subject_code || "")}
          {r.errors.length ? ` · ${r.errors.join(", ")}` : " · Valid"}</p>
        <label>Explicit Subject selection<select value={String(r.input.subject_id || "")} onChange={(e) => {
          const id = e.target.value;
          setPreview({ ...preview, rows: preview.rows.map((item, i) => i === index
            ? { ...item, input: { ...item.input, subject_id: id }, resolved: null } : item) });
        }}><option value="">Resolve only if unambiguous</option>
          {availableSubjects.filter((s) => s.code === String(r.input.subject_code || "").toUpperCase())
            .map((s) => <option key={s.id} value={s.id}>{s.code} — {s.name} ({s.course_id || "course-less"}, {s.id})</option>)}
        </select></label>
      </div>)}
      <button onClick={() => run(revalidate)}>Revalidate selections</button>
      <button disabled={!complete} onClick={() => run(commit)}>Commit validated batch</button>
    </section>}
  </section>;
}