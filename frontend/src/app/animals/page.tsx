"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Plus, Search, ArrowUpDown, ExternalLink } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { veriherdApi } from "@/services/veriherd-api";
import type { AnimalResponse } from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  EmptyFarmState,
  ErrorState,
  LoadingState,
  PermissionNotice,
} from "@/components/shared/state-views";

export default function AnimalsPage() {
  const { selectedFarmId, selectedFarmRole } = useAuth();
  const [items, setItems] = useState<AnimalResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [speciesFilter, setSpeciesFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortAsc, setSortAsc] = useState(true);
  const [offset, setOffset] = useState(0);
  const limit = 25;

  const [addOpen, setAddOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [tag, setTag] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [species, setSpecies] = useState<"cow" | "buffalo">("cow");
  const [breed, setBreed] = useState("");
  const [sex, setSex] = useState<"female" | "male" | "unknown">("female");
  const [dob, setDob] = useState("");
  const [dobEstimated, setDobEstimated] = useState(false);

  const canRegister =
    selectedFarmRole === "owner" || selectedFarmRole === "farmer";

  const loadAnimals = useCallback(async (signal?: AbortSignal) => {
    if (!selectedFarmId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await veriherdApi.animals.listForFarm(
        selectedFarmId,
        {
          limit,
          offset,
          status: statusFilter === "all" ? undefined : statusFilter,
          species: speciesFilter === "all" ? undefined : speciesFilter,
        },
        signal
      );
      if (signal?.aborted) return;
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setError(err instanceof ApiError ? err.detail : "Failed to load animals.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [offset, selectedFarmId, speciesFilter, statusFilter]);

  useEffect(() => {
    setOffset(0);
  }, [selectedFarmId]);

  useEffect(() => {
    const ac = new AbortController();
    void loadAnimals(ac.signal);
    return () => ac.abort();
  }, [loadAnimals]);

  const filteredItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = q
      ? items.filter(
          (a) =>
            (a.pashu_aadhaar_tag ?? "").toLowerCase().includes(q) ||
            (a.display_name ?? "").toLowerCase().includes(q) ||
            (a.breed ?? "").toLowerCase().includes(q) ||
            a.id.toLowerCase().includes(q)
        )
      : [...items];
    list.sort((a, b) => {
      const aKey = a.pashu_aadhaar_tag || a.display_name || a.id;
      const bKey = b.pashu_aadhaar_tag || b.display_name || b.id;
      return sortAsc ? aKey.localeCompare(bKey) : bKey.localeCompare(aKey);
    });
    return list;
  }, [items, searchQuery, sortAsc]);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId) return;
    setSubmitting(true);
    try {
      await veriherdApi.animals.register(selectedFarmId, {
        pashu_aadhaar_tag: tag.trim() || null,
        display_name: displayName.trim() || null,
        species,
        breed: breed.trim() || null,
        sex,
        dob: dob || null,
        dob_is_estimated: dobEstimated,
      });
      toast.success("Animal registered");
      setAddOpen(false);
      setTag("");
      setDisplayName("");
      setBreed("");
      setDob("");
      setDobEstimated(false);
      await loadAnimals();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to register animal.");
    } finally {
      setSubmitting(false);
    }
  };

  if (!selectedFarmId) return <EmptyFarmState />;

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-charcoal">
            Farm Herd Registry ({total})
          </h2>
          <p className="text-xs text-muted-foreground">
            Registered cattle and buffalo scoped to your selected farm.
          </p>
        </div>
        {canRegister ? (
          <Button
            size="sm"
            className="bg-forest hover:bg-deep-green text-white"
            onClick={() => setAddOpen(true)}
          >
            <Plus className="h-4 w-4 mr-1.5" />
            Register Animal
          </Button>
        ) : (
          <PermissionNotice requiredRole="owner or farmer" currentRole={selectedFarmRole} />
        )}
      </div>

      <Card className="border-border bg-white">
        <CardContent className="p-3 flex flex-col sm:flex-row gap-2.5">
          <div className="relative flex-1">
            <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-2.5 top-2.5" />
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search Pashu Aadhaar tag, name, breed..."
              className="pl-8 h-8 text-xs"
            />
          </div>
          <Select
            value={speciesFilter}
            onValueChange={(v) => {
              setOffset(0);
              setSpeciesFilter(v);
            }}
          >
            <SelectTrigger className="h-8 w-full sm:w-36 text-xs">
              <SelectValue placeholder="Species" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All species</SelectItem>
              <SelectItem value="cow">Cow</SelectItem>
              <SelectItem value="buffalo">Buffalo</SelectItem>
            </SelectContent>
          </Select>
          <Select
            value={statusFilter}
            onValueChange={(v) => {
              setOffset(0);
              setStatusFilter(v);
            }}
          >
            <SelectTrigger className="h-8 w-full sm:w-40 text-xs">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              <SelectItem value="active">Active</SelectItem>
              <SelectItem value="transferred">Transferred</SelectItem>
              <SelectItem value="sold">Sold</SelectItem>
              <SelectItem value="deceased">Deceased</SelectItem>
              <SelectItem value="inactive">Inactive</SelectItem>
            </SelectContent>
          </Select>
          <Button
            variant="outline"
            size="sm"
            className="h-8 text-xs"
            onClick={() => setSortAsc((s) => !s)}
          >
            <ArrowUpDown className="h-3.5 w-3.5 mr-1.5" />
            Tag {sortAsc ? "A-Z" : "Z-A"}
          </Button>
        </CardContent>
      </Card>

      {error && <ErrorState message={error} onRetry={() => void loadAnimals()} />}

      {loading ? (
        <LoadingState label="Loading farm animals..." />
      ) : (
        <Card className="border-border bg-white overflow-hidden">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="bg-warm/60">
                  <TableHead className="text-xs">Pashu Aadhaar Tag</TableHead>
                  <TableHead className="text-xs">Display Name</TableHead>
                  <TableHead className="text-xs">Species / Breed</TableHead>
                  <TableHead className="text-xs">Sex</TableHead>
                  <TableHead className="text-xs">Date of Birth</TableHead>
                  <TableHead className="text-xs">Status</TableHead>
                  <TableHead className="text-xs text-right">Profile</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredItems.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center text-xs text-muted-foreground py-8">
                      No animals recorded matching the current filters.
                    </TableCell>
                  </TableRow>
                ) : (
                  filteredItems.map((animal) => (
                    <TableRow key={animal.id}>
                      <TableCell className="font-mono text-xs font-medium">
                        {animal.pashu_aadhaar_tag || "Not Recorded"}
                      </TableCell>
                      <TableCell className="text-xs">
                        {animal.display_name || "Not Recorded"}
                      </TableCell>
                      <TableCell className="text-xs capitalize">
                        {animal.species}
                        {animal.breed ? ` · ${animal.breed}` : ""}
                      </TableCell>
                      <TableCell className="text-xs capitalize">{animal.sex}</TableCell>
                      <TableCell className="text-xs">
                        {animal.dob || "Not Recorded"}
                        {animal.dob && animal.dob_is_estimated ? " (est.)" : ""}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline" className="text-[11px] capitalize">
                          {animal.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">
                        <Button asChild size="sm" variant="ghost" className="h-7 text-xs text-forest">
                          <Link href={`/animals/${animal.id}`}>
                            Open <ExternalLink className="h-3 w-3 ml-1" />
                          </Link>
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
          {total > limit && (
            <div className="flex items-center justify-between border-t border-border px-4 py-2.5 text-xs text-muted-foreground">
              <span>
                Showing {offset + 1}–{Math.min(offset + limit, total)} of {total}
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  className="h-7 text-xs"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - limit))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  className="h-7 text-xs"
                  disabled={offset + limit >= total}
                  onClick={() => setOffset(offset + limit)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Register Animal</DialogTitle>
            <DialogDescription className="text-xs">
              Creates a farm-scoped animal record via POST /farms/{"{farm_id}"}/animals.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleRegister} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label htmlFor="tag">Pashu Aadhaar Tag</Label>
                <Input
                  id="tag"
                  value={tag}
                  onChange={(e) => setTag(e.target.value)}
                  placeholder="Optional 12-digit tag"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="display_name">Display Name</Label>
                <Input
                  id="display_name"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Optional"
                />
              </div>
              <div className="space-y-1.5">
                <Label>Species *</Label>
                <Select value={species} onValueChange={(v) => setSpecies(v as "cow" | "buffalo")}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="cow">Cow</SelectItem>
                    <SelectItem value="buffalo">Buffalo</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Sex *</Label>
                <Select value={sex} onValueChange={(v) => setSex(v as "female" | "male" | "unknown")}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="female">Female</SelectItem>
                    <SelectItem value="male">Male</SelectItem>
                    <SelectItem value="unknown">Unknown</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="breed">Breed</Label>
                <Input
                  id="breed"
                  value={breed}
                  onChange={(e) => setBreed(e.target.value)}
                  placeholder="e.g. Gir / Murrah"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="dob">Date of Birth</Label>
                <Input
                  id="dob"
                  type="date"
                  value={dob}
                  onChange={(e) => setDob(e.target.value)}
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-xs text-muted-foreground">
              <input
                type="checkbox"
                checked={dobEstimated}
                onChange={(e) => setDobEstimated(e.target.checked)}
              />
              Date of birth is estimated
            </label>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setAddOpen(false)}>
                Cancel
              </Button>
              <Button
                type="submit"
                className="bg-forest hover:bg-deep-green text-white"
                disabled={submitting}
              >
                {submitting ? "Registering..." : "Register Animal"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
