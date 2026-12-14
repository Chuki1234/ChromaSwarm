"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ReferenceInspection, type InspectionReport } from "@/components/reference-inspection";
import { Button } from "@/components/ui/button";

const HTTP = (process.env.NEXT_PUBLIC_BACKEND_WS ?? "ws://localhost:8100").replace(/^ws/, "http");

function InspectionPage() {
  const { session } = useParams<{ session: string }>();
  const [report, setReport] = useState<InspectionReport | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    fetch(`${HTTP}/sessions/${encodeURIComponent(session)}/inspection/inspection.json`, { signal: abort.signal, cache: "no-store" })
      .then(async r => {
        if (!r.ok) throw new Error("Chưa có kết quả dò trang cho phiên này.");
        const data = await r.json();
        if (!Array.isArray(data.sections)) throw new Error("Báo cáo chưa hợp lệ.");
        setReport(data); setError("");
      }).catch(e => { if (e.name !== "AbortError") setError(e.message); });
    return () => abort.abort();
  }, [session, retry]);
  return <main className="mx-auto w-full max-w-6xl space-y-5 p-4 sm:p-8">
    <Link href="/" className="text-sm text-accent underline underline-offset-4">← Chroma</Link>
    <h1 className="text-xl font-semibold">Thành phần trang mẫu</h1>
    {error ? <div role="alert" className="space-y-3"><p>{error}</p><Button variant="outline" onClick={() => setRetry(n => n + 1)}>Thử tải lại</Button></div>
      : report ? <ReferenceInspection key={session} summary={report} session={session} initialReport={report} />
        : <p role="status" className="text-sm text-fg-2">Đang tải kết quả dò…</p>}
  </main>;
}

export default function Page() {
  return <Suspense fallback={<p role="status" className="p-8">Đang mở trình xem component…</p>}><InspectionPage /></Suspense>;
}
