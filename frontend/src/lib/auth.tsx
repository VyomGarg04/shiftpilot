"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { api, getStoredToken } from "./api";
import type { User } from "./types";

interface AuthContextValue {
  user: User | null;
  token: string | null;
  loading: boolean;
  setSession: (token: string, user: User) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const saved = getStoredToken();
    if (!saved) {
      setLoading(false);
      return;
    }
    setToken(saved);
    api
      .me(saved)
      .then((profile) => setUser(profile))
      .catch(() => {
        window.localStorage.removeItem("shiftpilot_token");
        setToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const setSession = (newToken: string, newUser: User) => {
    window.localStorage.setItem("shiftpilot_token", newToken);
    setToken(newToken);
    setUser(newUser);
  };

  const logout = () => {
    window.localStorage.removeItem("shiftpilot_token");
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, setSession, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
