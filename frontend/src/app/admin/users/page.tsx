"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";

export default function AdminUsersPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadUsers = useCallback(() => {
    api
      .listUsers()
      .then(setUsers)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load users."));
  }, []);

  useEffect(() => {
    if (user?.role.name === "admin") {
      loadUsers();
    }
  }, [user, loadUsers]);

  const handleRoleChange = async (userId: string, roleName: string) => {
    setError(null);
    try {
      await api.updateUserRole(userId, roleName);
      loadUsers();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Role update failed.");
    }
  };

  const handleToggleStatus = async (userId: string, isActive: boolean) => {
    setError(null);
    try {
      await api.updateUserStatus(userId, !isActive);
      loadUsers();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update failed.");
    }
  };

  return (
    <AppShell
      title="User & Role Management"
      subtitle="Manage plant supervisors, role assignments, and account activation"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {user?.role.name !== "admin" ? (
        <Card>
          <CardContent className="py-8 text-center text-sm text-slate-600">
            Admin privileges are required to manage users and roles.
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Registered Accounts ({users.length})</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Email</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="py-2.5 pr-3 font-medium">{u.full_name}</td>
                      <td className="py-2.5 pr-3 text-slate-600">{u.email}</td>
                      <td className="py-2.5 pr-3">
                        <Select
                          value={u.role.name}
                          onChange={(e) => handleRoleChange(u.id, e.target.value)}
                          className="w-48"
                        >
                          <option value="outgoing_supervisor">outgoing_supervisor</option>
                          <option value="incoming_supervisor">incoming_supervisor</option>
                          <option value="admin">admin</option>
                        </Select>
                      </td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={
                            u.is_active
                              ? "text-xs font-medium text-emerald-700"
                              : "text-xs font-medium text-red-700"
                          }
                        >
                          {u.is_active ? "Active" : "Deactivated"}
                        </span>
                      </td>
                      <td className="py-2.5">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleToggleStatus(u.id, u.is_active)}
                          disabled={u.id === user?.id}
                        >
                          {u.is_active ? "Deactivate" : "Activate"}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </AppShell>
  );
}
