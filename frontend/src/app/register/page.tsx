"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Factory } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

export default function RegisterPage() {
  const { setSession } = useAuth();
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [roleName, setRoleName] = useState("outgoing_supervisor");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.register({
        full_name: fullName,
        email,
        password,
        role_name: roleName,
      });
      setSession(res.access_token, res.user);
      router.push(
        res.user.role.name === "incoming_supervisor" ? "/incoming" : "/dashboard"
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-2 text-center">
          <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-lg bg-slate-900 text-white">
            <Factory className="h-5 w-5" />
          </div>
          <CardTitle className="text-xl">Register Supervisor Account</CardTitle>
          <CardDescription>
            Create an Outgoing or Incoming Supervisor profile
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {error}
              </div>
            )}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-700" htmlFor="fullName">
                Full Name
              </label>
              <Input
                id="fullName"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Marcus Vance"
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-700" htmlFor="email">
                Work Email
              </label>
              <Input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="marcus@shiftpilot.io"
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-700" htmlFor="password">
                Password (min 8 chars)
              </label>
              <Input
                id="password"
                type="password"
                minLength={8}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-700" htmlFor="role">
                Operational Role
              </label>
              <Select
                id="role"
                value={roleName}
                onChange={(e) => setRoleName(e.target.value)}
              >
                <option value="outgoing_supervisor">Outgoing Supervisor</option>
                <option value="incoming_supervisor">Incoming Supervisor</option>
              </Select>
            </div>
            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting ? "Creating account..." : "Create Account"}
            </Button>
          </form>

          <div className="mt-4 text-center text-xs text-slate-500">
            Already registered?{" "}
            <Link href="/login" className="font-medium text-slate-900 underline">
              Sign in
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
