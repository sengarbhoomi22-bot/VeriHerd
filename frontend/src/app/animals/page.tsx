"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  Search,
  Plus,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Eye,
  FilterX,
  PawPrint,
} from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import {
  VerificationBadge,
  WelfareTierBadge,
} from "@/components/shared/status-badge";
import { EmptyState } from "@/components/ui/empty-state";
import { AddAnimalDialog } from "@/components/animals/add-animal-dialog";
import { formatAgeFromMonths, formatDate } from "@/lib/utils";

type SortKey = "id" | "name" | "ageMonths" | "breed" | "lastVetCheck";
const PAGE_SIZE = 8;

export default function AnimalsPage() {
  const { animals, getFarmById, getFilteredFarmIds } = useVeriHerd();
  const scopeFarmIds = getFilteredFarmIds();

  const [query, setQuery] = useState("");
  const [speciesFilter, setSpeciesFilter] = useState("all");
  const [breedFilter, setBreedFilter] = useState("all");
  const [reproFilter, setReproFilter] = useState("all");
  const [tierFilter, setTierFilter] = useState("all");
  const [sortKey, setSortKey] = useState<SortKey>("id");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [addOpen, setAddOpen] = useState(false);

  const uniqueBreeds = useMemo(
    () => Array.from(new Set(animals.map((a) => a.breed))).sort(),
    [animals]
  );
  const uniqueRepro = useMemo(
    () => Array.from(new Set(animals.map((a) => a.reproductiveStatus))).sort(),
    [animals]
  );
  const uniqueTiers = useMemo(
    () => Array.from(new Set(animals.map((a) => a.welfareTier))).sort(),
    [animals]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return animals
      .filter((a) => scopeFarmIds.includes(a.farmId))
      .filter((a) => {
        if (!q) return true;
        return (
          a.name.toLowerCase().includes(q) ||
          a.id.toLowerCase().includes(q) ||
          a.earTagId.toLowerCase().includes(q) ||
          a.breed.toLowerCase().includes(q)
        );
      })
      .filter((a) => speciesFilter === "all" || a.species === speciesFilter)
      .filter((a) => breedFilter === "all" || a.breed === breedFilter)
      .filter((a) => reproFilter === "all" || a.reproductiveStatus === reproFilter)
      .filter((a) => tierFilter === "all" || a.welfareTier === tierFilter)
      .sort((a, b) => {
        let cmp = 0;
        if (sortKey === "ageMonths") cmp = a.ageMonths - b.ageMonths;
        else if (sortKey === "lastVetCheck")
          cmp = (a.lastVetCheck ?? "").localeCompare(b.lastVetCheck ?? "");
        else cmp = String(a[sortKey]).localeCompare(String(b[sortKey]));
        return sortDir === "asc" ? cmp : -cmp;
      });
  }, [
    animals,
    scopeFarmIds,
    query,
    speciesFilter,
    breedFilter,
    reproFilter,
    tierFilter,
    sortKey,
    sortDir,
  ]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pageItems = filtered.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE
  );

  const handleSort = (key: SortKey) => {
    if (sortKey === key) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  const hasFilters =
    query.trim() !== "" ||
    speciesFilter !== "all" ||
    breedFilter !== "all" ||
    reproFilter !== "all" ||
    tierFilter !== "all";

  const clearFilters = () => {
    setQuery("");
    setSpeciesFilter("all");
    setBreedFilter("all");
    setReproFilter("all");
    setTierFilter("all");
    setPage(1);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Animal Directory"
        description="Lifetime identification, reproductive status, provisional welfare tier, and veterinary check history for registered dairy cows and buffaloes."
        badge={<Badge variant="secondary">{filtered.length} animals</Badge>}
        actions={
          <Button onClick={() => setAddOpen(true)}>
            <Plus className="h-4 w-4" />
            Add Animal
          </Button>
        }
      />

      {/* Search & Filters */}
      <Card>
        <CardContent className="p-4">
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-6">
            <div className="relative lg:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                placeholder="Search name, Animal ID, or ear tag…"
                className="pl-9 text-xs h-9"
              />
            </div>

            <select
              aria-label="Filter by species"
              value={speciesFilter}
              onChange={(e) => {
                setSpeciesFilter(e.target.value);
                setPage(1);
              }}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs focus:border-primary focus:outline-none"
            >
              <option value="all">All Species</option>
              <option value="Cow">Cow</option>
              <option value="Buffalo">Buffalo</option>
            </select>

            <select
              aria-label="Filter by breed"
              value={breedFilter}
              onChange={(e) => {
                setBreedFilter(e.target.value);
                setPage(1);
              }}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs focus:border-primary focus:outline-none"
            >
              <option value="all">All Breeds</option>
              {uniqueBreeds.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by reproductive status"
              value={reproFilter}
              onChange={(e) => {
                setReproFilter(e.target.value);
                setPage(1);
              }}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs focus:border-primary focus:outline-none"
            >
              <option value="all">All Reproductive Statuses</option>
              {uniqueRepro.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by welfare tier"
              value={tierFilter}
              onChange={(e) => {
                setTierFilter(e.target.value);
                setPage(1);
              }}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs focus:border-primary focus:outline-none"
            >
              <option value="all">All Welfare Tiers</option>
              {uniqueTiers.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          {hasFilters && (
            <div className="mt-3 flex items-center justify-between border-t border-border/60 pt-2.5">
              <p className="text-[11px] text-muted-foreground">
                Showing {filtered.length} matching record{filtered.length === 1 ? "" : "s"}.
              </p>
              <Button variant="ghost" size="sm" onClick={clearFilters}>
                <FilterX className="h-3.5 w-3.5" />
                Clear filters
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Animals Table */}
      <Card>
        {pageItems.length === 0 ? (
          <CardContent className="p-6">
            <EmptyState
              icon={PawPrint}
              title="No matching animals found"
              description="Try clearing search or filter selections, or register a new animal into the directory."
              actionLabel={hasFilters ? "Clear filters" : "Add Animal"}
              onAction={hasFilters ? clearFilters : () => setAddOpen(true)}
            />
          </CardContent>
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>
                    <button
                      type="button"
                      onClick={() => handleSort("id")}
                      className="inline-flex items-center gap-1 hover:text-charcoal cursor-pointer"
                    >
                      Animal ID
                      <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </TableHead>
                  <TableHead>
                    <button
                      type="button"
                      onClick={() => handleSort("name")}
                      className="inline-flex items-center gap-1 hover:text-charcoal cursor-pointer"
                    >
                      Name
                      <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </TableHead>
                  <TableHead>Species</TableHead>
                  <TableHead>
                    <button
                      type="button"
                      onClick={() => handleSort("breed")}
                      className="inline-flex items-center gap-1 hover:text-charcoal cursor-pointer"
                    >
                      Breed
                      <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </TableHead>
                  <TableHead>
                    <button
                      type="button"
                      onClick={() => handleSort("ageMonths")}
                      className="inline-flex items-center gap-1 hover:text-charcoal cursor-pointer"
                    >
                      Age
                      <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </TableHead>
                  <TableHead>Farm</TableHead>
                  <TableHead>Reproductive Status</TableHead>
                  <TableHead>Welfare Tier</TableHead>
                  <TableHead>
                    <button
                      type="button"
                      onClick={() => handleSort("lastVetCheck")}
                      className="inline-flex items-center gap-1 hover:text-charcoal cursor-pointer"
                    >
                      Last Vet Check
                      <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </TableHead>
                  <TableHead className="text-right">Profile</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {pageItems.map((animal) => {
                  const farm = getFarmById(animal.farmId);
                  return (
                    <TableRow key={animal.id}>
                      <TableCell className="font-mono text-xs font-medium text-forest whitespace-nowrap">
                        <Link href={`/animals/${animal.id}`} className="hover:underline">
                          {animal.id}
                        </Link>
                      </TableCell>
                      <TableCell className="font-medium text-charcoal whitespace-nowrap">
                        <div>
                          <Link
                            href={`/animals/${animal.id}`}
                            className="hover:text-forest transition-colors"
                          >
                            {animal.name}
                          </Link>
                          <p className="text-[10px] text-muted-foreground font-mono">
                            Tag {animal.earTagId}
                          </p>
                        </div>
                      </TableCell>
                      <TableCell className="text-xs">{animal.species}</TableCell>
                      <TableCell className="text-xs whitespace-nowrap">
                        {animal.breed}
                      </TableCell>
                      <TableCell className="text-xs tabular-nums whitespace-nowrap">
                        {formatAgeFromMonths(animal.ageMonths)}
                      </TableCell>
                      <TableCell className="text-xs max-w-[180px]">
                        <span className="block truncate" title={farm?.name}>
                          {farm?.name ?? animal.farmId}
                        </span>
                      </TableCell>
                      <TableCell className="text-xs whitespace-nowrap">
                        <Badge
                          variant={
                            animal.reproductiveStatus === "Under Recovery"
                              ? "warning"
                              : animal.reproductiveStatus === "Pregnant"
                              ? "success"
                              : animal.reproductiveStatus === "Not Recorded"
                              ? "outline"
                              : "neutral"
                          }
                        >
                          {animal.reproductiveStatus}
                        </Badge>
                      </TableCell>
                      <TableCell className="whitespace-nowrap">
                        <WelfareTierBadge tier={animal.welfareTier} />
                      </TableCell>
                      <TableCell className="text-xs whitespace-nowrap">
                        <div className="space-y-0.5">
                          <span className="block tabular-nums text-charcoal">
                            {formatDate(animal.lastVetCheck)}
                          </span>
                          <VerificationBadge status={animal.verificationStatus} />
                        </div>
                      </TableCell>
                      <TableCell className="text-right">
                        <Button variant="outline" size="sm" asChild>
                          <Link href={`/animals/${animal.id}`}>
                            <Eye className="h-3.5 w-3.5" />
                            View
                          </Link>
                        </Button>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>

            {/* Pagination Footer */}
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-t border-border px-4 py-3 text-xs text-muted-foreground">
              <span>
                Showing {(currentPage - 1) * PAGE_SIZE + 1}–
                {Math.min(currentPage * PAGE_SIZE, filtered.length)} of{" "}
                {filtered.length} animals
              </span>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={currentPage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Previous
                </Button>
                <span className="px-2 tabular-nums text-charcoal font-medium">
                  Page {currentPage} of {totalPages}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={currentPage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  Next
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>

      <AddAnimalDialog open={addOpen} onOpenChange={setAddOpen} />
    </div>
  );
}
