import type { TranslationKeys } from "@/i18n/types";
import { BRAND } from "@/lib/brand";

export interface RouteMeta {
  title: string;
  breadcrumbs: Array<{ label: string; href?: string }>;
}

export function getRouteMeta(pathname: string, t?: TranslationKeys): RouteMeta {
  const brandName = t?.brand.name ?? BRAND.name;
  if (pathname === "/login") {
    const label = t?.routeMeta.signIn ?? "Sign In";
    return {
      title: label,
      breadcrumbs: [{ label: brandName }, { label }],
    };
  }
  if (pathname === "/dashboard" || pathname === "/") {
    const label = t?.routeMeta.today ?? "Today";
    return {
      title: label,
      breadcrumbs: [{ label: brandName }, { label }],
    };
  }
  if (pathname === "/animals") {
    const label = t?.routeMeta.animals ?? "Animals";
    return {
      title: label,
      breadcrumbs: [{ label: brandName, href: "/dashboard" }, { label }],
    };
  }
  if (pathname.startsWith("/animals/")) {
    const id = pathname.split("/")[2];
    return {
      title: t?.routeMeta.animalProfile ?? "Animal Profile",
      breadcrumbs: [
        { label: brandName, href: "/dashboard" },
        { label: t?.routeMeta.animals ?? "Animals", href: "/animals" },
        { label: id.slice(0, 8) },
      ],
    };
  }
  if (pathname === "/welfare") {
    const label = t?.routeMeta.welfare ?? "Welfare";
    return {
      title: label,
      breadcrumbs: [{ label: brandName, href: "/dashboard" }, { label }],
    };
  }
  if (pathname === "/reproductive-care") {
    return {
      title: t?.routeMeta.breedingTitle ?? "Breeding & Reproductive Care",
      breadcrumbs: [
        { label: brandName, href: "/dashboard" },
        { label: t?.routeMeta.breedingCrumb ?? "Breeding" },
      ],
    };
  }
  if (pathname === "/recovery" || pathname === "/alerts") {
    return {
      title: t?.routeMeta.recoveryTitle ?? "Recovery & Interventions",
      breadcrumbs: [
        { label: brandName, href: "/dashboard" },
        { label: t?.routeMeta.recoveryCrumb ?? "Recovery" },
      ],
    };
  }
  if (pathname === "/calfcare") {
    const label = t?.routeMeta.calfCare ?? "Calf Care";
    return {
      title: label,
      breadcrumbs: [{ label: brandName, href: "/dashboard" }, { label }],
    };
  }
  if (pathname === "/smart-shed") {
    const label = t?.routeMeta.smartShed ?? "Smart Shed";
    return {
      title: label,
      breadcrumbs: [{ label: brandName, href: "/dashboard" }, { label }],
    };
  }
  if (pathname === "/traceability") {
    const label = t?.routeMeta.traceability ?? "Traceability";
    return {
      title: label,
      breadcrumbs: [{ label: brandName, href: "/dashboard" }, { label }],
    };
  }
  if (pathname.startsWith("/traceability/")) {
    const code = pathname.split("/")[2];
    return {
      title: t?.routeMeta.milkBatchVerification ?? "Milk Batch Verification",
      breadcrumbs: [
        { label: brandName, href: "/dashboard" },
        { label: t?.routeMeta.traceability ?? "Traceability", href: "/traceability" },
        { label: decodeURIComponent(code) },
      ],
    };
  }
  if (pathname === "/reports") {
    const label = t?.routeMeta.reports ?? "Reports";
    return {
      title: label,
      breadcrumbs: [{ label: brandName, href: "/dashboard" }, { label }],
    };
  }
  if (pathname === "/settings") {
    const label = t?.routeMeta.settings ?? "Settings";
    return {
      title: label,
      breadcrumbs: [{ label: brandName, href: "/dashboard" }, { label }],
    };
  }
  return {
    title: brandName,
    breadcrumbs: [{ label: brandName }],
  };
}
