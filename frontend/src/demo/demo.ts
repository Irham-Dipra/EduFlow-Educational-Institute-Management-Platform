// Public demo build: VITE_DEMO=1. Signs in as a demo admin and talks to the demo backend,
// which serves made-up sample data from memory (backend/app/core/fake_supabase.py).
export const DEMO = import.meta.env.VITE_DEMO === '1';

// Institute branding: the demo shows a generic name instead of the real centre's.
export const BRAND_NAME = DEMO ? 'EduFlow' : 'Science Point';
export const BRAND_TAG = DEMO ? 'Demo Institute' : 'by Dr. Talha';
