export interface RouteMeta {
  title: string;
  breadcrumbs: Array<{ label: string; href?: string }>;
}

export function getRouteMeta(pathname: string): RouteMeta {
  if (pathname === "/dashboard" || pathname === "/") {
    return {
      title: "Dashboard",
      breadcrumbs: [{ label: "VeriHerd" }, { label: "Dashboard" }],
    };
  }
  if (pathname === "/animals") {
    return {
      title: "Animals",
      breadcrumbs: [{ label: "VeriHerd", href: "/dashboard" }, { label: "Animals" }],
    };
  }
  if (pathname.startsWith("/animals/")) {
    const id = pathname.split("/")[2];
    return {
      title: "Animal Profile",
      breadcrumbs: [
        { label: "VeriHerd", href: "/dashboard" },
        { label: "Animals", href: "/animals" },
        { label: id },
      ],
    };
  }
  if (pathname === "/reproductive-care") {
    return {
      title: "Reproductive Care",
      breadcrumbs: [
        { label: "VeriHerd", href: "/dashboard" },
        { label: "Reproductive Care" },
      ],
    };
  }
  if (pathname === "/smart-shed") {
    return {
      title: "Smart Shed",
      breadcrumbs: [
        { label: "VeriHerd", href: "/dashboard" },
        { label: "Smart Shed" },
      ],
    };
  }
  if (pathname === "/welfare") {
    return {
      title: "Welfare",
      breadcrumbs: [{ label: "VeriHerd", href: "/dashboard" }, { label: "Welfare" }],
    };
  }
  if (pathname === "/alerts") {
    return {
      title: "Alerts & Follow-ups",
      breadcrumbs: [
        { label: "VeriHerd", href: "/dashboard" },
        { label: "Alerts & Follow-ups" },
      ],
    };
  }
  if (pathname === "/calfcare") {
    return {
      title: "CalfCare",
      breadcrumbs: [{ label: "VeriHerd", href: "/dashboard" }, { label: "CalfCare" }],
    };
  }
  if (pathname === "/traceability") {
    return {
      title: "Traceability",
      breadcrumbs: [
        { label: "VeriHerd", href: "/dashboard" },
        { label: "Traceability" },
      ],
    };
  }
  if (pathname.startsWith("/traceability/")) {
    const batchId = pathname.split("/")[2];
    return {
      title: "Consumer Batch View",
      breadcrumbs: [
        { label: "VeriHerd", href: "/dashboard" },
        { label: "Traceability", href: "/traceability" },
        { label: batchId },
      ],
    };
  }
  if (pathname === "/reports") {
    return {
      title: "Reports",
      breadcrumbs: [{ label: "VeriHerd", href: "/dashboard" }, { label: "Reports" }],
    };
  }
  if (pathname === "/settings") {
    return {
      title: "Settings",
      breadcrumbs: [{ label: "VeriHerd", href: "/dashboard" }, { label: "Settings" }],
    };
  }
  return {
    title: "VeriHerd",
    breadcrumbs: [{ label: "VeriHerd" }],
  };
}
