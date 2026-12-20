"use client";
import { useEffect, useState, useRef, type FormEvent } from "react";
import { request } from "./academic-transport";

const types = {
  sessionOpen: { label: "Open room session", path: "/api/v1/allocation/sessions/open", fields: ["exam_room_id"] },
  sessionReopen: { label: "Reopen room session", path: "/api/v1/allocation/sessions/{id}/reopen", fields: ["id", "version", "reason"] },
  sessionClose: { label: "Close room session", path: "/api/v1/allocation/sessions/{id}/close", fields: ["id", "version", "reason"] },
  room: { label: "Create room", path: "/api/v1/allocation/rooms", fields: ["code", "name", "capacity"] },
  roomCorrection: { label: "Correct room", path: "/api/v1/allocation/rooms/{id}/correct", fields: ["id", "name", "capacity", "active", "version", "reason"] },
  examRoom: { label: "Configure examination room", path: "/api/v1/allocation/exam-rooms", fields: ["exam_id", "room_id", "capacity"] },
  examRoomCorrection: { label: "Correct examination room", path: "/api/v1/allocation/exam-rooms/{id}/correct", fields: ["id", "capacity", "active", "version", "reason"] },
  invigilator: { label: "Create invigilator profile", path: "/api/v1/allocation/invigilators", fields: ["membership_id", "eligible"] },
  profileCorrection: { label: "Correct invigilator profile", path: "/api/v1/allocation/invigilators/{id}/correct", fields: ["id", "active", "eligible", "version", "reason"] },
  assignment: { label: "Assign invigilator", path: "/api/v1/allocation/assignments", fields: ["exam_room_id", "invigilator_id", "reason"] },
  replace: { label: "Replace assignment", path: "/api/v1/allocation/assignments/replace", fields: ["exam_room_id", "invigilator_id", "version", "reason"] },
  revoke: { label: "Revoke assignment", path: "/api/v1/allocation/assignments/{id}/revoke", fields: ["id", "version", "reason"] },
  correction: { label: "Correct allocation", path: "/api/v1/allocation/allocations/{id}/correct", fields: ["id", "exam_room_id", "seat", "version", "reason", "evidence"] },
  cancel: { label: "Cancel allocation", path: "/api/v1/allocation/allocations/{id}/cancel", fields: ["id", "version", "reason", "evidence"] },
} as const;
type Kind = keyof typeof types;

export function AllocationManagement() {
  const [kind, setKind] = useState<Kind>("room");
  const [message, setMessage] = useState("");
  const [historyId, setHistoryId] = useState("");
  const [history, setHistory] = useState("");
  const [scopeId, setScopeId] = useState("");
  const [capabilities, setCapabilities] = useState<{ assignment_change: boolean; allocation_change: boolean; session_state: string } | null>(null);
  const retryKey = useRef("");
  const capabilityRequest = useRef(0);
  const operationRequest = useRef(0);
  const currentScope = useRef("");
  const mounted = useRef(false);
  const [checkedScope, setCheckedScope] = useState("");
  const [scopeAssignments, setScopeAssignments] = useState<{ id: string; exam_room_id: string; active: boolean }[]>([]);
  const [revocationId, setRevocationId] = useState("");

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; capabilityRequest.current += 1; operationRequest.current += 1; };
  }, []);

  async function checkCapabilities() {
    operationRequest.current += 1;
    const room = currentScope.current.trim();
    const requestId = ++capabilityRequest.current;
    setCapabilities(null); setCheckedScope(""); setScopeAssignments([]); setRevocationId("");
    const current = () => mounted.current && capabilityRequest.current === requestId && currentScope.current.trim() === room;
    try {
      const result = await request<{ assignment_change: boolean; allocation_change: boolean; session_state: string }>(
        `/api/v1/allocation/capabilities?exam_room_id=${encodeURIComponent(room)}`);
      if (!current()) return;
      setCapabilities(result); setCheckedScope(room);
      if (result.assignment_change) {
        try {
          const assignments = await request<{ id: string; exam_room_id: string; active: boolean }[]>(
            "/api/v1/allocation/catalog/assignments");
          if (current()) setScopeAssignments(assignments.filter((item) => item.active && item.exam_room_id.toLowerCase() === room.toLowerCase()));
        } catch {
          if (current()) setMessage("Unable to verify assignments for this room. Revocation is unavailable.");
        }
      }
    } catch (error) {
      if (current()) { setCapabilities(null); setCheckedScope(""); setMessage((error as Error).message); }
    }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const operationId = ++operationRequest.current;
    const operationScope = checkedScope;
    const isAssignmentChange = kind === "replace" || kind === "revoke";
    const operationIsCurrent = () => !isAssignmentChange ||
      (mounted.current && operationRequest.current === operationId && currentScope.current.trim() === operationScope);
    if (kind === "correction" || kind === "cancel") {
      setMessage("Allocation correction and cancellation are unavailable until the approved evidence workflow is implemented.");
      return;
    }
    const form = event.currentTarget, data = new FormData(form);
    const values: Record<string, string | number | boolean> = {};
    for (const field of types[kind].fields) {
      const value = String(data.get(field) ?? "").trim();
      values[field] = ["active", "eligible"].includes(field) ? value === "true" :
        ["capacity", "version", "seat"].includes(field) ? Number(value) : value;
    }
    if (kind === "replace" || kind === "revoke") {
      const checked = capabilities?.assignment_change && checkedScope === currentScope.current.trim();
      const targetMatches = kind === "replace"
        ? String(values.exam_room_id).trim().toLowerCase() === checkedScope.toLowerCase()
        : scopeAssignments.some((item) => item.id === values.id && item.exam_room_id.toLowerCase() === checkedScope.toLowerCase());
      if (!checked || !targetMatches) {
        setMessage("Check permissions for the target examination room before changing its assignment.");
        return;
      }
    }
    if (["replace", "revoke", "correction", "cancel"].includes(kind)) {
      if (!retryKey.current) retryKey.current = crypto.randomUUID();
      values.key = retryKey.current;
    }
    const path = types[kind].path.replace("{id}", encodeURIComponent(String(values.id ?? "")));
    delete values.id;
    try {
      const response = await request(path, values);
      if (!operationIsCurrent()) return;
      setMessage(JSON.stringify(response)); retryKey.current = ""; capabilityRequest.current += 1; setCapabilities(null); setCheckedScope(""); setScopeAssignments([]); setRevocationId(""); form.reset();
    } catch (error) { if (operationIsCurrent()) setMessage((error as Error).message); }
  }
  async function loadHistory() {
    operationRequest.current += 1;
    try {
      setHistory(JSON.stringify(await request(`/api/v1/allocation/history/${encodeURIComponent(historyId)}`), null, 2));
    } catch (error) { setMessage((error as Error).message); }
  }
  return <section><h2>Rooms and invigilators</h2>
    <p>Select an operation. IDs can be obtained from the record viewer below.</p>
    <label>Examination room ID<input value={scopeId} onChange={(e) => {
      const room = e.target.value; currentScope.current = room; capabilityRequest.current += 1; operationRequest.current += 1;
      setScopeId(room); setCapabilities(null); setCheckedScope(""); setScopeAssignments([]); setRevocationId("");
    }} /></label>
    <button onClick={checkCapabilities}>Check permitted changes</button>
    {capabilities && <p>Session state: {capabilities.session_state}</p>}
    <label>Operation<select value={kind} onChange={(e) => { setKind(e.target.value as Kind); retryKey.current = ""; operationRequest.current += 1; }}>
      {(Object.keys(types) as Kind[]).map((k) => <option key={k} value={k}>{types[k].label}</option>)}
    </select></label>
    {(kind === "correction" || kind === "cancel") && <p role="note">
      Allocation correction and cancellation are unavailable until the approved evidence workflow is implemented.
    </p>}
    <form key={kind} onSubmit={submit}>
      {types[kind].fields.map((field) => <label key={field}>{field.replaceAll("_", " ")}
        {kind === "revoke" && field === "id" ?
          <select name="id" required value={revocationId} onChange={(e) => setRevocationId(e.target.value)}>
            <option value="">Select an active assignment in the checked room</option>
            {scopeAssignments.map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}
          </select> : kind === "replace" && field === "exam_room_id" ?
          <input name={field} value={scopeId.trim()} readOnly required /> :
          ["active", "eligible"].includes(field) ?
          <select name={field} required><option value="true">Yes</option><option value="false">No</option></select> :
          <input name={field} type={["capacity", "version", "seat"].includes(field) ? "number" : "text"}
            min={["capacity", "version", "seat"].includes(field) ? 1 : undefined} required />}
      </label>)}
      <button disabled={["replace", "revoke"].includes(kind) ? !capabilities?.assignment_change || checkedScope !== scopeId.trim() || (kind === "revoke" && !scopeAssignments.some((item) => item.id === revocationId)) :
        ["correction", "cancel"].includes(kind) ? true : false}>{types[kind].label}</button>
    </form>
    <p role="status">{message}</p>
    <h2>Change history</h2>
    <label>Record ID<input value={historyId} onChange={(e) => setHistoryId(e.target.value)} /></label>
    <button disabled={!historyId} onClick={loadHistory}>Load history</button><pre>{history}</pre>
  </section>;
}