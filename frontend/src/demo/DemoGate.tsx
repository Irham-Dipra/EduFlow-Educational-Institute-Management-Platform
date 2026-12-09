import React, { useEffect, useState } from 'react';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

/**
 * Demo only: waits for the backend to answer before showing the app (the free host puts it
 * to sleep when idle, and the first request wakes it), and shows a banner over every page.
 */
const DemoGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const [ready, setReady] = useState(false);
    const [seconds, setSeconds] = useState(0);

    useEffect(() => {
        let stop = false;
        const ping = async () => {
            while (!stop) {
                try {
                    const r = await fetch(`${API_BASE_URL}/health`, { cache: 'no-store' });
                    if (r.ok) { setReady(true); return; }
                } catch { /* still waking up */ }
                await new Promise(res => setTimeout(res, 3000));
            }
        };
        ping();
        const t = setInterval(() => setSeconds(s => s + 1), 1000);
        return () => { stop = true; clearInterval(t); };
    }, []);

    if (!ready) {
        return (
            <div className="h-screen flex flex-col items-center justify-center gap-4 bg-slate-900 text-slate-100 px-6 text-center">
                <div className="h-10 w-10 rounded-full border-4 border-slate-700 border-t-blue-500 animate-spin" />
                <h1 className="text-xl font-semibold">Starting the EduFlow demo…</h1>
                <p className="text-slate-400 max-w-md">
                    The demo server sleeps when nobody is using it. Waking it up takes up to a minute
                    the first time{seconds > 5 ? ` (${seconds} s so far)` : ''}.
                </p>
            </div>
        );
    }

    return (
        <>
            <div className="fixed bottom-3 left-1/2 -translate-x-1/2 z-[100] rounded-full bg-amber-500/95 text-slate-900 text-xs sm:text-sm font-medium px-4 py-1.5 shadow-lg pointer-events-none text-center">
                Demo with made-up sample data. Changes reset when the demo server restarts.
            </div>
            {children}
        </>
    );
};

export default DemoGate;
