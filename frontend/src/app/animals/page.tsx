"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  ArrowUpDown,
  Check,
  Minus,
  Plus,
  Search,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/auth-context";
import {
  formatBreedLabel,
  formatDynamicStatusLabel,
  formatSexLabel,
  formatSpeciesLabel,
  useLanguage,
  useTranslations,
} from "@/i18n";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import { formatShortDate } from "@/lib/today-tasks";
import type { AnimalResponse } from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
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
import { AnimalIdBadge } from "@/components/shared/animal-id-badge";
import { PageHeader } from "@/components/shared/page-header";
import {
  EmptyFarmState,
  ErrorState,
  LoadingState,
  PermissionNotice,
} from "@/components/shared/state-views";

function AnimalStatusBadge({ animal }: { animal: AnimalResponse }) {
  const t = useTranslations();
  
  if (animal.death_verification_status === "pending_vet_verification") {
    return (
      <Badge variant="danger">
        <AlertCircle className="h-3 w-3" aria-hidden="true" />
        {t.animals.deathPendingVet}
      </Badge>
    );
  }
  switch (animal.status) {
    case "active":
      return (
        <Badge variant="success">
          <Check className="h-3 w-3" aria-hidden="true" />
          {t.animals.statusActive}
        </Badge>
      );
    case "deceased":
      return (
        <Badge variant="danger">
          <AlertCircle className="h-3 w-3" aria-hidden="true" />
          {t.animals.statusDeceased}
        </Badge>
      );
    default:
      return (
        <Badge variant="neutral" className="capitalize">
          <Minus className="h-3 w-3" aria-hidden="true" />
          {formatDynamicStatusLabel(animal.status, t)}
        </Badge>
      );
  }
}

function badgeToneForAnimal(animal: AnimalResponse): "gold" | "urgent" | "neutral" {
  if (animal.death_verification_status === "pending_vet_verification") {
    return "urgent";
  }
  return animal.status === "active" ? "gold" : "neutral";
}

export default function AnimalsPage() {
  const t = useTranslations();
  const { locale } = useLanguage();
  const { selectedFarmId, selectedFarmMembership, selectedFarmRole } = useAuth();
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

  // Clear previous farm rows immediately on farm switch so stale herd data never flashes.
  useEffect(() => {
    setItems([]);
    setTotal(0);
    setOffset(0);
    setError(null);
  }, [selectedFarmId]);

  const loadAnimals = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedFarmId) return;
      setLoading(true);
      setError(null);
      try {
        const res = await vatasaraApi.animals.listForFarm(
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
        setError(err instanceof ApiError ? err.detail : t.animals.failedToLoad);
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [offset, selectedFarmId, speciesFilter, statusFilter]
    // t.animals is stable from useTranslations hook
  );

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

  const pageCounts = useMemo(() => {
    return items.reduce(
      (acc, a) => {
        if (a.species === "cow") acc.cows += 1;
        if (a.species === "buffalo") acc.buffaloes += 1;
        if (a.status === "active") acc.active += 1;
        return acc;
      },
      { cows: 0, buffaloes: 0, active: 0 }
    );
  }, [items]);

  const hasActiveFilters =
    statusFilter !== "all" || speciesFilter !== "all" || searchQuery.trim() !== "";

  const resetFilters = () => {
    setStatusFilter("all");
    setSpeciesFilter("all");
    setSearchQuery("");
    setOffset(0);
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId) return;
    setSubmitting(true);
    try {
      await vatasaraApi.animals.register(selectedFarmId, {
        pashu_aadhaar_tag: tag.trim() || null,
        display_name: displayName.trim() || null,
        species,
        breed: breed.trim() || null,
        sex,
        dob: dob || null,
        dob_is_estimated: dobEstimated,
      });
      toast.success(t.animals.animalRegistered);
      setAddOpen(false);
      setTag("");
      setDisplayName("");
      setBreed("");
      setDob("");
      setDobEstimated(false);
      await loadAnimals();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animals.failedToRegister);
    } finally {
      setSubmitting(false);
    }
  };

  if (!selectedFarmId) return <EmptyFarmState />;

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.animals.pageTitle}
        description={
          selectedFarmMembership
            ? t.animals.pageDescription.replace(
                "{farm}",
                selectedFarmMembership.farm_name
              )
            : t.animals.pageDescriptionFallback
        }
        badge={
          !error ? (
            <Badge variant="gold" className="tabular-nums text-xs">
              {total} {t.animals.totalBadge}
            </Badge>
          ) : undefined
        }
        actions={
          canRegister ? (
            <Button size="touch" onClick={() => setAddOpen(true)}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              {t.animals.registerAnimal}
            </Button>
          ) : undefined
        }
      />

      {!canRegister && (
        <PermissionNotice
          requiredRole="owner or farmer"
          currentRole={selectedFarmRole}
        />
      )}

      {/* Compact real-count breakdown bar */}
      {!error && items.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-sm border border-rule-strong bg-surface px-4 py-2.5 text-xs">
          <span className="font-bold text-ink tabular-nums">
            {t.animals.showing} {items.length} {t.animals.of} {total}
          </span>
          <span className="text-muted-foreground tabular-nums">
            {t.animals.activeOnPage} <strong className="text-ink">{pageCounts.active}</strong>
          </span>
          <span className="text-muted-foreground tabular-nums">
            {t.animals.cows} <strong className="text-ink">{pageCounts.cows}</strong>
          </span>
          <span className="text-muted-foreground tabular-nums">
            {t.animals.buffaloes} <strong className="text-ink">{pageCounts.buffaloes}</strong>
          </span>
        </div>
      )}

      {/* Filter Toolbar */}
      <Card emphasis="default" className="bg-surface">
        <CardContent className="p-3 sm:p-4 flex flex-col lg:flex-row gap-2.5">
          <div className="relative flex-1 min-w-0">
            <Search
              className="h-4 w-4 text-muted-foreground absolute left-3 top-3"
              aria-hidden="true"
            />
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={t.animals.searchPlaceholder}
              aria-label={t.animals.searchAriaLabel}
              className="pl-9"
            />
          </div>

          <div className="flex flex-wrap sm:flex-nowrap gap-2.5">
            <Select
              value={speciesFilter}
              onValueChange={(v) => {
                setOffset(0);
                setSpeciesFilter(v);
              }}
            >
              <SelectTrigger
                className="w-full sm:w-40"
                aria-label={t.animals.filterBySpecies}
              >
                <SelectValue placeholder={t.animals.species} />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t.animals.allSpecies}</SelectItem>
                <SelectItem value="cow">{t.animals.cow}</SelectItem>
                <SelectItem value="buffalo">{t.animals.buffalo}</SelectItem>
              </SelectContent>
            </Select>

            <Select
              value={statusFilter}
              onValueChange={(v) => {
                setOffset(0);
                setStatusFilter(v);
              }}
            >
              <SelectTrigger
                className="w-full sm:w-44"
                aria-label={t.animals.filterByStatus}
              >
                <SelectValue placeholder={t.animals.status} />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t.animals.allStatuses}</SelectItem>
                <SelectItem value="active">{t.animals.active}</SelectItem>
                <SelectItem value="transferred">{t.animals.transferred}</SelectItem>
                <SelectItem value="sold">{t.animals.sold}</SelectItem>
                <SelectItem value="deceased">{t.animals.deceased}</SelectItem>
                <SelectItem value="inactive">{t.animals.inactive}</SelectItem>
              </SelectContent>
            </Select>

            <Button
              variant="outline"
              onClick={() => setSortAsc((s) => !s)}
              className="shrink-0"
              aria-label={sortAsc ? t.animals.sortDescending : t.animals.sortAscending}
            >
              <ArrowUpDown className="h-4 w-4" aria-hidden="true" />
              {sortAsc ? t.animals.tagAZ : t.animals.tagZA}
            </Button>

            {hasActiveFilters && (
              <Button variant="ghost" onClick={resetFilters} className="shrink-0">
                <X className="h-4 w-4" aria-hidden="true" />
                {t.animals.clear}
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {error && (
        <ErrorState
          title={t.animals.unableToLoad}
          message={error}
          onRetry={() => void loadAnimals()}
        />
      )}

      {loading ? (
        <LoadingState label={t.stateViews.loadingRecords} />
      ) : !error && filteredItems.length === 0 ? (
        <EmptyState
          icon={Search}
          title={hasActiveFilters ? t.animals.noMatchingAnimals : t.animals.noAnimalsYet}
          description={
            hasActiveFilters
              ? t.animals.noMatchingDescription
              : t.animals.noAnimalsDescription
          }
          actionLabel={
            hasActiveFilters
              ? t.animals.clearFilters
              : canRegister
              ? t.animals.registerAnimal
              : undefined
          }
          onAction={
            hasActiveFilters
              ? resetFilters
              : canRegister
              ? () => setAddOpen(true)
              : undefined
          }
        />
      ) : !error ? (
        <Card emphasis="strong" className="bg-surface overflow-hidden">
          {/* Desktop table view */}
          <div className="hidden md:block">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>{t.animals.animal}</TableHead>
                  <TableHead>{t.animals.pashuAadhaarTag}</TableHead>
                  <TableHead>{t.animals.speciesAndBreed}</TableHead>
                  <TableHead>{t.animals.sex}</TableHead>
                  <TableHead>{t.animals.dateOfBirth}</TableHead>
                  <TableHead>{t.animals.status}</TableHead>
                  <TableHead className="text-right">{t.animals.action}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredItems.map((animal) => {
                  const name =
                    animal.display_name?.trim() ||
                    animal.pashu_aadhaar_tag ||
                    `${t.animals.animalFallback} ${animal.id.slice(0, 8)}`;
                  return (
                    <TableRow key={animal.id}>
                      <TableCell>
                        <div className="flex items-center gap-3 min-w-0">
                          <AnimalIdBadge
                            code={animal.pashu_aadhaar_tag ?? animal.id}
                            fullTag={animal.pashu_aadhaar_tag ?? animal.id}
                            tone={badgeToneForAnimal(animal)}
                            size="sm"
                            href={`/animals/${animal.id}`}
                          />
                          <Link
                            href={`/animals/${animal.id}`}
                            className="font-display text-[16px] font-bold text-ink hover:underline truncate"
                          >
                            {name}
                          </Link>
                        </div>
                      </TableCell>
                      <TableCell className="font-mono text-xs font-medium text-ink/90 whitespace-nowrap">
                        {animal.pashu_aadhaar_tag || t.animals.notRecorded}
                      </TableCell>
                      <TableCell className="text-xs">
                        <span className="font-semibold text-ink">{formatSpeciesLabel(animal.species, t)}</span>
                        <span className="text-muted-foreground">
                          {animal.breed ? ` · ${formatBreedLabel(animal.breed, t)}` : ` · ${t.animals.breedNotRecorded}`}
                        </span>
                      </TableCell>
                      <TableCell className="text-xs text-ink">
                        {formatSexLabel(animal.sex, t)}
                      </TableCell>
                      <TableCell className="text-xs tabular-nums text-ink whitespace-nowrap">
                        {animal.dob ? formatShortDate(animal.dob, locale) : t.animals.notRecorded}
                        {animal.dob && animal.dob_is_estimated ? ` (${t.animals.estimated})` : ""}
                      </TableCell>
                      <TableCell>
                        <AnimalStatusBadge animal={animal} />
                      </TableCell>
                      <TableCell className="text-right">
                        <Button asChild size="sm" variant="outline">
                          <Link href={`/animals/${animal.id}`}>
                            {t.animals.open}
                            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                          </Link>
                        </Button>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>

          {/* Mobile stacked card view */}
          <ul className="divide-y divide-rule md:hidden" aria-label={t.animals.registeredAnimalsLabel}>
            {filteredItems.map((animal) => {
              const name =
                animal.display_name?.trim() ||
                animal.pashu_aadhaar_tag ||
                `${t.animals.animalFallback} ${animal.id.slice(0, 8)}`;
              return (
                <li key={animal.id} className="p-4 space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3 min-w-0">
                      <AnimalIdBadge
                        code={animal.pashu_aadhaar_tag ?? animal.id}
                        fullTag={animal.pashu_aadhaar_tag ?? animal.id}
                        tone={badgeToneForAnimal(animal)}
                        size="md"
                        href={`/animals/${animal.id}`}
                      />
                      <div className="min-w-0">
                        <Link
                          href={`/animals/${animal.id}`}
                          className="font-display text-lg font-extrabold text-ink hover:underline block truncate"
                        >
                          {name}
                        </Link>
                        <p className="font-mono text-[11px] text-muted-foreground truncate">
                          {animal.pashu_aadhaar_tag || t.animals.noTagRecorded}
                        </p>
                      </div>
                    </div>
                    <AnimalStatusBadge animal={animal} />
                  </div>

                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                    <span>
                      <strong className="text-ink">{formatSpeciesLabel(animal.species, t)}</strong>
                      {animal.breed ? ` · ${formatBreedLabel(animal.breed, t)}` : ""}
                    </span>
                    <span>{formatSexLabel(animal.sex, t)}</span>
                    <span className="tabular-nums">
                      {t.animals.dob} {animal.dob ? formatShortDate(animal.dob, locale) : t.animals.notRecorded}
                      {animal.dob && animal.dob_is_estimated ? ` (${t.animals.estimated})` : ""}
                    </span>
                  </div>

                  <Button asChild variant="outline" size="touch" className="w-full">
                    <Link href={`/animals/${animal.id}`}>
                      {t.animals.openProfile}
                      <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </Link>
                  </Button>
                </li>
              );
            })}
          </ul>

          {total > limit && (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-t-2 border-rule bg-[#F3ECDF] px-4 py-3 text-xs text-ink">
              <span className="font-semibold tabular-nums">
                {t.animals.showing} {offset + 1}–{Math.min(offset + limit, total)} {t.animals.of} {total} {t.animals.pageTitle.toLowerCase()}
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - limit))}
                >
                  {t.animals.previous}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={offset + limit >= total}
                  onClick={() => setOffset(offset + limit)}
                >
                  {t.animals.next}
                </Button>
              </div>
            </div>
          )}
        </Card>
      ) : null}

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.animals.registerDialogTitle}</DialogTitle>
            <DialogDescription>
              {t.animals.registerDialogDescription}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleRegister} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label htmlFor="tag">{t.animals.pashuAadhaarTagLabel}</Label>
                <Input
                  id="tag"
                  value={tag}
                  onChange={(e) => setTag(e.target.value)}
                  placeholder={t.animals.pashuAadhaarTagPlaceholder}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="display_name">{t.animals.animalNameLabel}</Label>
                <Input
                  id="display_name"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder={t.animals.animalNamePlaceholder}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="species-select">{t.animals.speciesLabel}</Label>
                <Select
                  value={species}
                  onValueChange={(v) => setSpecies(v as "cow" | "buffalo")}
                >
                  <SelectTrigger id="species-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="cow">{t.animals.cow}</SelectItem>
                    <SelectItem value="buffalo">{t.animals.buffalo}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="sex-select">{t.animals.sexLabel}</Label>
                <Select
                  value={sex}
                  onValueChange={(v) => setSex(v as "female" | "male" | "unknown")}
                >
                  <SelectTrigger id="sex-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="female">{t.animals.female}</SelectItem>
                    <SelectItem value="male">{t.animals.male}</SelectItem>
                    <SelectItem value="unknown">{t.animals.unknown}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="breed">{t.animals.breedLabel}</Label>
                <Input
                  id="breed"
                  value={breed}
                  onChange={(e) => setBreed(e.target.value)}
                  placeholder={t.animals.breedPlaceholder}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="dob">{t.animals.dobLabel}</Label>
                <Input
                  id="dob"
                  type="date"
                  value={dob}
                  onChange={(e) => setDob(e.target.value)}
                />
              </div>
            </div>

            <label className="flex items-center gap-2.5 text-xs font-medium text-ink cursor-pointer">
              <input
                type="checkbox"
                checked={dobEstimated}
                onChange={(e) => setDobEstimated(e.target.checked)}
                className="h-4 w-4 rounded-sm border-2 border-ink accent-header"
              />
              {t.animals.dobEstimated}
            </label>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setAddOpen(false)}
              >
                {t.animals.cancel}
              </Button>
              <Button type="submit" disabled={submitting}>
                {submitting ? t.animals.registering : t.animals.registerAnimal}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
