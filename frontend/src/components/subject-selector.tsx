"use client";

import { useEffect, useState } from "react";
import { type CatalogRow, request } from "./academic-transport";

export function SubjectSelector({ programmeId, courseId, value, onChange }: {
  programmeId: string;
  courseId: string;
  value: string;
  onChange: (id: string) => void;
}) {
  const [rows, setRows] = useState<CatalogRow[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    setRows([]);
    setError("");
    if (programmeId) {
      const query = new URLSearchParams({ programme_id: programmeId });
      if (courseId) query.set("course_id", courseId);
      request<CatalogRow[]>(`/api/v1/academic/subjects?${query}`)
        .then((items) => { if (current) setRows(items.filter((item) => (item.course_id || "") === courseId)); })
        .catch((err: Error) => { if (current) setError(err.message); });
    }
    return () => { current = false; };
  }, [programmeId, courseId]);
  return <label>Subject
    <select value={value} disabled={!programmeId} onChange={(event) => onChange(event.target.value)}>
      <option value="">Select a subject</option>
      {rows.map((row) => <option key={row.id} value={row.id}>{row.code} — {row.name}</option>)}
    </select>
    {error && <span role="alert">{error}</span>}
  </label>;
}