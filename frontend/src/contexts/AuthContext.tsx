import React, { createContext, useContext, useEffect, useState } from 'react';
import { supabase } from '../supabaseClient';
import { DEMO } from '../demo/demo';
import type { Session, User } from '@supabase/supabase-js';

type AuthContextType = {
    session: Session | null;
    user: User | null;
    userName: string | null;
    dbUserId: number | null;
    roleId: number | null;
    userRole: string | null;
    loading: boolean;
    signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    // Demo build: already signed in as an admin, no Supabase Auth involved.
    const demoUser = DEMO ? ({ id: 'demo', email: 'demo@eduflow.app', user_metadata: { full_name: 'Demo Admin' } } as unknown as User) : null;
    const [session, setSession] = useState<Session | null>(DEMO ? ({ user: demoUser } as unknown as Session) : null);
    const [user, setUser] = useState<User | null>(demoUser);
    const [userName, setUserName] = useState<string | null>(DEMO ? 'Demo Admin' : null);
    const [dbUserId, setDbUserId] = useState<number | null>(DEMO ? 1 : null);
    const [roleId, setRoleId] = useState<number | null>(DEMO ? 1 : null);
    const [userRole, setUserRole] = useState<string | null>(DEMO ? 'admin' : null);
    const [loading, setLoading] = useState(!DEMO);

    useEffect(() => {
        if (DEMO) return;
        supabase.auth.getSession().then(({ data: { session } }) => {
            setSession(session);
            setUser(session?.user ?? null);
            if (session?.user) {
                fetchUserProfile(session.user.id);
            } else {
                setLoading(false);
            }
        });

        const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
            setSession(session);
            setUser(session?.user ?? null);
            if (session?.user) {
                setLoading(true);
                fetchUserProfile(session.user.id);
            } else {
                clearProfile();
                setLoading(false);
            }
        });

        return () => subscription.unsubscribe();
    }, []);

    const fetchUserProfile = async (authId: string) => {
        try {
            const { data, error } = await supabase
                .from('users')
                .select('user_id, role_id, user_name')
                .eq('auth_id', authId)
                .single();

            if (error || !data) {
                console.error("Error fetching user profile:", error);
                clearProfile();
            } else {
                setUserName(data.user_name);
                setDbUserId(data.user_id);
                setRoleId(data.role_id);

                // Map role_id to name (1=Admin, 2=Teacher, 3=Student)
                const roleMap: { [key: number]: string } = { 1: 'admin', 2: 'teacher', 3: 'student' };
                setUserRole(roleMap[data.role_id] || 'unknown');
            }
        } catch (err) {
            console.error("Unexpected error fetching profile:", err);
            clearProfile();
        } finally {
            setLoading(false);
        }
    };

    const clearProfile = () => {
        setUserName(null);
        setDbUserId(null);
        setRoleId(null);
        setUserRole(null);
    };

    const signOut = async () => {
        if (DEMO) return;
        await supabase.auth.signOut();
        clearProfile();
    };

    return (
        <AuthContext.Provider value={{ session, user, userName, dbUserId, roleId, userRole, loading, signOut }}>
            {children}
        </AuthContext.Provider>
    );
};

export const useAuth = () => {
    const context = useContext(AuthContext);
    if (context === undefined) {
        throw new Error('useAuth must be used within an AuthProvider');
    }
    return context;
};
