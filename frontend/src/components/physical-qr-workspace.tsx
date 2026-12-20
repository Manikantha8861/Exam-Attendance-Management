"use client";

import { useEffect, useRef, useState } from "react";
import { request } from "./academic-transport";

type Scan = { id: string; physical_id: string; raw_payload?: string; version: number };
type Detection = { rawValue: string };
type Detector = { detect(source: HTMLVideoElement): Promise<Detection[]> };
type DetectorFactory = new (options: { formats: string[] }) => Detector;

export function PhysicalQRWorkspace() {
  const [session, setSession] = useState("");
  const [pending, setPending] = useState<Scan[]>([]);
  const [selected, setSelected] = useState("");
  const [usn, setUsn] = useState("");
  const [message, setMessage] = useState("");
  const [running, setRunning] = useState(false);
  const [review, setReview] = useState("");
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const runningRef = useRef(false);

  function stop() {
    runningRef.current = false;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    setRunning(false);
  }
  useEffect(() => () => {
    runningRef.current = false;
    stream.current?.getTracks().forEach((track) => track.stop());
  }, []);

  async function recover() {
    const rows = await request<Scan[]>(`/api/v1/physical-qr/pending/${encodeURIComponent(session)}`);
    setPending(rows);
  }

  async function start() {
    try {
      if (!session) throw new Error("Enter the open room session ID.");
      const ctor = (window as unknown as { BarcodeDetector?: DetectorFactory }).BarcodeDetector;
      if (!ctor || !navigator.mediaDevices?.getUserMedia) throw new Error("This browser does not support QR camera scanning.");
      const detector = new ctor({ formats: ["qr_code"] });
      const camera = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      if (!video.current) { camera.getTracks().forEach((t) => t.stop()); return; }
      stream.current = camera;
      video.current.srcObject = camera;
      await video.current.play();
      runningRef.current = true;
      setRunning(true);
      const poll = async () => {
        if (!runningRef.current || !video.current) return;
        try {
          const found = await detector.detect(video.current);
          if (found.length > 1) throw new Error("Multiple QR codes detected. Scan one booklet at a time.");
          if (found.length === 1) {
            const payload = found[0].rawValue;
            stop();
            const saved = await request<Scan & { pending: boolean }>("/api/v1/physical-qr/scan",
              { session_id: session, payload });
            setMessage(`Saved physical QR ${saved.physical_id}. ${saved.pending ? "Enter USN to associate." : "Already associated."}`);
            setSelected(saved.id);
            await recover();
            return;
          }
        } catch (error) {
          stop(); setMessage((error as Error).message); return;
        }
        window.setTimeout(poll, 300);
      };
      void poll();
    } catch (error) { stop(); setMessage((error as Error).message); }
  }

  async function verify() {
    try {
      const result = await request<{ usn: string; student_name: string; physical_id: string }>(
        `/api/v1/physical-qr/${encodeURIComponent(selected)}/verify-usn`, { usn });
      setMessage(`Associated ${result.physical_id} with ${result.usn} — ${result.student_name}.`);
      setUsn(""); setSelected(""); await recover();
    } catch (error) { setMessage((error as Error).message); }
  }
  async function reviewSession() {
    try {
      setReview(JSON.stringify(await request(`/api/v1/physical-qr/review/${encodeURIComponent(session)}`), null, 2));
    } catch (error) { setMessage((error as Error).message); }
  }
  async function history(id: string) {
    try {
      setReview(JSON.stringify(await request(`/api/v1/physical-qr/${encodeURIComponent(id)}/history`), null, 2));
    } catch (error) { setMessage((error as Error).message); }
  }
  async function correction(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      const id = String(data.get("scan") || "");
      await request(`/api/v1/physical-qr/${encodeURIComponent(id)}/correct`, {
        allocation_id: data.get("allocation"), usn: data.get("usn"), version: Number(data.get("version")), reason: data.get("reason"),
      });
      setMessage("QR mapping corrected. History is retained."); form.reset();
    } catch (error) { setMessage((error as Error).message); }
  }
  return <section>
    <p><a href="/academic">Sign in</a></p>
    <label>Room session ID<input value={session} onChange={(e) => { stop(); setSession(e.target.value); setPending([]); }} /></label>
    <p role="status">{message}</p>
    <video ref={video} muted playsInline style={{ width: "100%", maxWidth: "32rem" }} />
    <p><button disabled={running || !session} onClick={start}>Scan physical booklet</button>
      <button disabled={!running} onClick={stop}>Stop camera</button>
      <button disabled={!session} onClick={() => recover().catch((e: Error) => setMessage(e.message))}>Recover pending scans</button></p>
    <label>Pending QR<select value={selected} onChange={(e) => setSelected(e.target.value)}>
      <option value="">Select a pending QR</option>
      {pending.map((q) => <option key={q.id} value={q.id}>{q.physical_id}</option>)}
    </select></label>
    <label>Student USN<input value={usn} onChange={(e) => setUsn(e.target.value)} /></label>
    <button disabled={!selected || !usn} onClick={verify}>Verify and associate</button>
    <h2>Authorized review and correction</h2>
    <button disabled={!session} onClick={reviewSession}>Review session scans</button>
    <form onSubmit={correction}>
      <label>Scan ID<input name="scan" required /></label>
      <label>Verified target allocation ID<input name="allocation" required /></label>
      <label>Student USN<input name="usn" required /></label>
      <label>Mapping version<input name="version" type="number" min="1" required /></label>
      <label>Reason<input name="reason" minLength={8} maxLength={500} required /></label>
      <button>Correct mapping</button>
    </form>
    <label>Scan history ID<input id="history-id" /></label>
    <button onClick={() => {
      const input = document.getElementById("history-id") as HTMLInputElement;
      void history(input.value);
    }}>View history</button>
    {review && <pre>{review}</pre>}
  </section>;
}