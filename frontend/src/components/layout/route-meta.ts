import { BRAND } from "@/lib/brand";

export interface RouteMeta {
  title: string;
  breadcrumbs: Array<{ label: string; href?: string }>;
}

export function getRouteMeta(pathname: string): RouteMeta {
  if (pathname === "/login") {
    return {
      title: "Sign In",
      breadcrumbs: [{ label: BRAND.name }, { label: "Sign In" }],
    };
  }
  if (pathname === "/dashboard" || pathname === "/") {
    return {
      title: "Today",
      breadcrumbs: [{ label: BRAND.name }, { label: "Today" }],
    };
  }
  if (pathname === "/animals") {
    return {
      title: "Animals",
      breadcrumbs: [{ label: BRAND.name, href: "/dashboard" }, { label: "Animals" }],
    };
  }
  if (pathname.startsWith("/animals/")) {
    const id = pathname.split("/")[2];
    return {
      title: "Animal Profile",
      breadcrumbs: [
        { label: BRAND.name, href: "/dashboard" },
        { label: "Animals", href: "/animals" },
        { label: id.slice(0, 8) },
      ],
    };
  }
  if (pathname === "/welfare") {
    return {
      title: "Welfare",
      breadcrumbs: [{ label: BRAND.name, href: "/dashboard" }, { label: "Welfare" }],
    };
  }
  if (pathname === "/reproductive-care") {
    return {
      title: "Breeding & Reproductive Care",
      breadcrumbs: [
        { label: BRAND.name, href: "/dashboard" },
        { label: "Breeding" },
      ],
    };
  }
  if (pathname === "/recovery" || pathname === "/alerts") {
    return {
      title: "Recovery & Interventions",
      breadcrumbs: [
        { label: BRAND.name, href: "/dashboard" },
        { label: "Recovery" },
      ],
    };
  }
  if (pathname === "/calfcare") {
    return {
      title: "Calf Care",
      breadcrumbs: [
        { label: BRAND.name, href: "/dashboard" },
        { label: "Calf Care" },
      ],
    };
  }
  if (pathname === "/smart-shed") {
    return {
      title: "Smart Shed",
      breadcrumbs: [
        { label: BRAND.name, href: "/dashboard" },
        { label: "Smart Shed" },
      ],
    };
  }
  if (pathname === "/traceability") {
    return {
      title: "Traceability",
      breadcrumbs: [
        { label: BRAND.name, href: "/dashboard" },
        { label: "Traceability" },
      ],
    };
  }
  if (pathname.startsWith("/traceability/")) {
    const code = pathname.split("/")[2];
    return {
      title: "Milk Batch Verification",
      breadcrumbs: [
        { label: BRAND.name, href: "/dashboard" },
        { label: "Traceability", href: "/traceability" },
        { label: decodeURIComponent(code) },
      ],
    };
  }
  if (pathname === "/reports") {
    return {
      title: "Reports",
      breadcrumbs: [{ label: BRAND.name, href: "/dashboard" }, { label: "Reports" }],
    };
  }
  if (pathname === "/settings") {
    return {
      title: "Settings",
      breadcrumbs: [{ label: BRAND.name, href: "/dashboard" }, { label: "Settings" }],
    };
  }
  return {
    title: BRAND.name,
    breadcrumbs: [{ label: BRAND.name }],
  };
}
