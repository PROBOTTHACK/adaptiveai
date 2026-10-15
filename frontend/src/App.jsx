import { useEffect, useState } from "react";
import { getHealth } from "./api.js";

export default function App() {
  const [status, setStatus] = useState("checking...");

  useEffect(() => {
    getHealth()
      .then((d) => setStatus(d.status))
      .catch((e) => setStatus(`unreachable (${e.message})`));
  }, []);

  const ok = status === "ok";
  return (
    <main className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow p-8 max-w-md w-full">
        <h1 className="text-2xl font-semibold text-slate-800">AdaptiveAI Lite</h1>
        <p className="mt-2 text-slate-500">Placeholder page. Real views arrive in L3.</p>
        <p className="mt-6">
          API health:{" "}
          <span className={ok ? "text-green-600 font-medium" : "text-red-600 font-medium"}>{status}</span>
        </p>
      </div>
    </main>
  );
}
