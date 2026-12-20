"use client";

import { useState, type FormEvent } from "react";
import { type CatalogRow, request } from "./academic-transport";
import { SubjectSelector } from "./subject-selector";
import { verifyPasskey } from "./webauthn-client";

export function AcademicCatalog() {
  const [programmes, setProgrammes] = useState<CatalogRow[]>([]);
  const [courses, setCourses] = useState<CatalogRow[]>([]);
  const [subjects, setSubjects] = useState<CatalogRow[]>([]);
  const [programme, setProgramme] = useState("");
  const [course, setCourse] = useState("");
  const [selected, setSelected] = useState("");
  const [message, setMessage] = useState("");

  async function reload() {
    const [p, c, s] = await Promise.all(["programmes", "courses", "subjects"].map(
      (kind) => request<CatalogRow[]>(`/api/v1/academic/catalog/${kind}`)));
    setProgrammes(p); setCourses(c); setSubjects(s);
    setSelected("");
  }
  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await request("/api/v1/auth/login", {
        username: data.get("username"), password: data.get("password"), membership_id: data.get("membership"),
      });
      await fetch("/api/v1/auth/csrf", { credentials: "same-origin", cache: "no-store" });
      form.reset();
      await reload();
      setMessage("Signed in.");
    } catch (err) { setMessage((err as Error).message); }
  }
  async function stepUp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await request("/api/v1/auth/step-up/password-totp", {
        password: data.get("password"), code: data.get("code"), authenticator_id: data.get("authenticator"),
      });
      setMessage("Step-up verified.");
    } catch (err) { setMessage((err as Error).message); }
    finally { form.reset(); }
  }
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await request("/api/v1/academic/catalog/subjects", { values: {
        programme, course: course || null, code: data.get("code"), name: data.get("name"),
        semester: Number(data.get("semester")),
      } });
      form.reset();
      await reload();
      setMessage("Subject created.");
    } catch (err) { setMessage((err as Error).message); }
  }
  async function availability(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const row = subjects.find((item) => item.id === data.get("subject"));
    if (!row) return;
    try {
      await request(`/api/v1/academic/catalog/subjects/${row.id}/availability`, {
        active: !row.is_active, version: row.version, reason: data.get("reason"),
      });
      form.reset(); await reload(); setMessage("Availability updated.");
    } catch (err) { setMessage((err as Error).message); }
  }
  async function logout() {
    try {
      await request("/api/v1/auth/logout", {});
      setProgrammes([]); setCourses([]); setSubjects([]);
      setProgramme(""); setCourse(""); setSelected(""); setMessage("Signed out.");
    } catch (err) { setMessage((err as Error).message); }
  }
  return <section>
    <p role="status">{message}</p>
    <details><summary>Sign in</summary><form onSubmit={login}>
      <label>Username<input name="username" autoComplete="username" required /></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
      <label>Membership ID<input name="membership" required /></label>
      <button>Sign in</button>
    </form></details>
    <details><summary>Privileged verification</summary>
    <button onClick={() => verifyPasskey().then(() => setMessage("Passkey verified."))
      .catch((err: Error) => setMessage(err.message))}>Verify with passkey</button>
    <form onSubmit={stepUp}>
      <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
      <label>Authenticator ID<input name="authenticator" required /></label>
      <label>MFA code<input name="code" inputMode="numeric" autoComplete="one-time-code" required /></label>
      <button>Verify</button>
    </form></details>
    <button onClick={() => reload().catch((err: Error) => setMessage(err.message))}>Load catalog</button>
    <button onClick={logout}>Sign out</button>
    <h2>Subject selection</h2>
    <label>Programme<select value={programme} onChange={(event) => {
      setProgramme(event.target.value); setCourse(""); setSelected("");
    }}>
      <option value="">Select a programme</option>
      {programmes.filter((p) => p.is_active).map((p) => <option key={p.id} value={p.id}>{p.code} — {p.name}</option>)}
    </select></label>
    <label>Course<select value={course} onChange={(event) => { setCourse(event.target.value); setSelected(""); }}>
      <option value="">No course</option>
      {courses.filter((c) => c.is_active && c.programme_id === programme)
        .map((c) => <option key={c.id} value={c.id}>{c.code} — {c.name}</option>)}
    </select></label>
    <SubjectSelector programmeId={programme} courseId={course} value={selected} onChange={setSelected} />
    <h2>Create subject</h2>
    <form onSubmit={create}>
      <label>Code<input name="code" maxLength={32} required /></label>
      <label>Name<input name="name" maxLength={180} required /></label>
      <label>Semester<input name="semester" type="number" min="1" max="32767" required /></label>
      <button disabled={!programme}>Create in selected scope</button>
    </form>
    <h2>Subject availability</h2>
    <form onSubmit={availability}>
      <label>Subject<select name="subject" required><option value="">Select a subject</option>
        {subjects.map((s) => <option key={s.id} value={s.id}>{s.code} — {s.name} ({s.is_active ? "active" : "inactive"})</option>)}
      </select></label>
      <label>Reason<input name="reason" minLength={8} maxLength={500} required /></label>
      <button>Change availability</button>
    </form>
  </section>;
}