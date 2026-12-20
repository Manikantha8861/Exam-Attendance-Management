"use client";

import { useState, type FormEvent } from "react";
import { request } from "./academic-transport";

type Preview = { rows: unknown[]; errors: { row: number; message: string }[]; valid: boolean; token: string | null; input_rows?: unknown[]; batch_id?: string; unallocated?: unknown[] };

export function AllocationWorkspace() {
  const [kind, setKind] = useState("rooms");
  const [records, setRecords] = useState("");
  const [rows, setRows] = useState('[{"registration_id":"","exam_room_id":"","seat":1}]');
  const [preview, setPreview] = useState<Preview | null>(null);
  const [key, setKey] = useState("");
  const [message, setMessage] = useState("");
  const [examFilter, setExamFilter] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [simulationExam, setSimulationExam] = useState("");
  const [simulationRegistrations, setSimulationRegistrations] = useState("");
  const [simulationRooms, setSimulationRooms] = useState("");
  async function load() {
    try {
      setRecords(JSON.stringify(await request(`/api/v1/allocation/catalog/${kind}`), null, 2));
    } catch (error) { setMessage((error as Error).message); }
  }
  async function searchAllocations() {
    try {
      const query = new URLSearchParams();
      if (examFilter) query.set("exam_id", examFilter);
      if (activeFilter) query.set("active", activeFilter);
      setRecords(JSON.stringify(await request(`/api/v1/allocation/allocations/search?${query}`), null, 2));
    } catch (error) { setMessage((error as Error).message); }
  }
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPreview(null); setKey("");
    const form = new FormData(event.currentTarget);
    const file = form.get("file");
    if (!(file instanceof File)) return;
    try {
      await fetch("/api/v1/auth/csrf", { credentials: "same-origin", cache: "no-store" });
      const token = document.cookie.split("; ").find((part) =>
        part.startsWith("admiezo_attendance_csrf="))?.split("=")[1];
      const data = new FormData();
      data.set("file", file);
      const mappings = String(form.get("mappings") || "").trim();
      if (mappings) data.set("mappings", mappings);
      const response = await fetch("/api/v1/allocation/imports/preview", {
        method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": decodeURIComponent(token || "") }, body: data,
      });
      const result = await response.json() as Preview & { detail?: string };
      if (!response.ok) throw new Error(result.detail || "Workbook preview failed");
      setPreview(result);
      if (result.input_rows) setRows(JSON.stringify(result.input_rows, null, 2));
      setKey(crypto.randomUUID());
      setMessage(result.valid ? "Review the complete workbook before confirmation." : "Correct workbook errors and retry.");
    } catch (error) { setMessage((error as Error).message); }
  }
  async function check() {
    try {
      const result = await request<Preview>("/api/v1/allocation/allocations/preview", { rows: JSON.parse(rows) });
      setPreview(result);
      setKey(crypto.randomUUID());
      setMessage(result.valid ? "Preview valid. Review before confirming." : "Correct the listed rows.");
    } catch (error) { setPreview(null); setMessage((error as Error).message); }
  }
  async function simulate() {
    try {
      const ids = (value: string) => value.split(/[\s,]+/).filter(Boolean);
      const result = await request<Preview>("/api/v1/allocation/allocations/simulate", {
        exam_id: simulationExam, registration_ids: ids(simulationRegistrations), exam_room_ids: ids(simulationRooms),
      });
      setPreview(result);
      if (result.input_rows) setRows(JSON.stringify(result.input_rows, null, 2));
      setKey(crypto.randomUUID());
      setMessage(result.valid ? "Review the complete proposed seating." : "Some registrations could not be allocated.");
    } catch (error) { setPreview(null); setMessage((error as Error).message); }
  }
  async function abandon() {
    if (!preview?.token) return;
    try {
      await request(preview.batch_id ? "/api/v1/allocation/imports/abandon" : "/api/v1/allocation/allocations/preview/revoke",
        { token: preview.token, ...(preview.batch_id ? { batch_id: preview.batch_id } : {}) });
      setPreview(null); setKey(""); setMessage("Preview revoked.");
    } catch (error) { setMessage((error as Error).message); }
  }
  async function confirm() {
    try {
      const result = await request(preview?.batch_id ? "/api/v1/allocation/imports/commit" : "/api/v1/allocation/allocations/commit",
        { rows: JSON.parse(rows), key, token: preview?.token, ...(preview?.batch_id ? { batch_id: preview.batch_id } : {}) });
      setMessage(JSON.stringify(result));
      setPreview(null);
    } catch (error) { setMessage((error as Error).message); }
  }
  return <section>
    <p><a href="/academic">Sign in and complete privileged verification</a></p>
    <p role="status">{message}</p>
    <label>Records<select value={kind} onChange={(event) => setKind(event.target.value)}>
      {["rooms", "exam-rooms", "invigilators", "assignments", "allocations"].map((value) =>
        <option key={value}>{value}</option>)}</select></label>
    <button onClick={load}>Load</button><pre>{records}</pre>
    <h2>Allocation search</h2>
    <label>Examination ID<input value={examFilter} onChange={(e) => setExamFilter(e.target.value)} /></label>
    <label>Status<select value={activeFilter} onChange={(e) => setActiveFilter(e.target.value)}>
      <option value="">All</option><option value="true">Active</option><option value="false">Cancelled</option>
    </select></label>
    <button onClick={searchAllocations}>Search</button>
    <h2>Workbook preview</h2>
    <p>Use XLSX columns Registration ID, Exam Room ID and Seat.</p>
    <form onSubmit={upload}><input type="file" name="file" accept=".xlsx" required />
      <label>Legacy row mappings as JSON, optional<textarea name="mappings" rows={4} cols={70}
        placeholder={'{"2":{"registration_id":"...","exam_room_id":"...","seat":1}}'} /></label>
      <button>Preview workbook</button></form>
    <h2>Automatic seating simulation</h2>
    <label>Examination ID<input value={simulationExam} onChange={(e) => setSimulationExam(e.target.value)} /></label>
    <label>Registration IDs, separated by commas<textarea value={simulationRegistrations}
      onChange={(e) => setSimulationRegistrations(e.target.value)} /></label>
    <label>Examination room IDs, separated by commas<textarea value={simulationRooms}
      onChange={(e) => setSimulationRooms(e.target.value)} /></label>
    <button onClick={simulate}>Simulate seating</button>
    <h2>Allocation preview</h2>
    <p>Supply registration ID, examination room ID and seat for each row.</p>
    <textarea rows={10} cols={70} value={rows} onChange={(event) => {
      setRows(event.target.value); setPreview(null); setKey("");
    }} />
    <p><button onClick={check}>Validate preview</button>
      <button disabled={!preview?.valid || !key} onClick={confirm}>Confirm all rows</button>
      <button disabled={!preview?.token} onClick={abandon}>Abandon preview</button></p>
    {preview && <pre>{JSON.stringify(preview, null, 2)}</pre>}
  </section>;
}