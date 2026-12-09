import React, { useEffect, useState } from 'react';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

/**
 * Demo only: shows the app at once with a banner over every page. If the backend is slow to
 * answer its first request (a cold start), the banner says so until it is up.
 */
const DemoGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const [ready, setReady] = useState(false);
    const [slow, setSlow] = useState(false);

    useEffect(() => {
        let stop = false;
        const slowTimer = setTimeout(() => setSlow(true), 2500);
        const ping = async () => {
            while (!stop) {
                try {
                    const r = await fetch(`${API_BASE_URL}/health`, { cache: 'no-store' });
                    if (r.ok) { setReady(true); return; }
                } catch { /* still starting */ }
                await new Promise(res => setTimeout(res, 2000));
            }
        };
        ping();
        return () => { stop = true; clearTimeout(slowTimer); };
    }, []);

    const starting = !ready && slow;

    return (
        <>
            <div className="fixed bottom-3 left-1/2 -translate-x-1/2 z-[100] flex items-center gap-2 rounded-full bg-amber-500/95 text-slate-900 text-xs sm:text-sm font-medium px-4 py-1.5 shadow-lg pointer-events-none text-center">
                {starting && <span className="h-3 w-3 rounded-full border-2 border-slate-900/30 border-t-slate-900 animate-spin" />}
                {starting
                    ? 'Starting the demo server, data will appear in a few seconds…'
                    : 'Demo with made-up sample data. Changes may reset at any time.'}
            </div>
            {children}
        </>
    );
};

export default DemoGate;
