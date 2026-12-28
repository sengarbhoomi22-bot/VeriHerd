"use client";

import React from "react";
import { VideoOff, Cpu, Info } from "lucide-react";
import type { ShedCamera } from "@/types";
import { useLanguage } from "@/i18n";
import { formatDateTime } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";

/**
 * Clearly labelled simulated camera feed placeholder for Phase 2 Smart Shed.
 * Never claims live RTSP/CCTV footage is connected.
 * Designed so a real MJPEG/HLS/WebRTC player can replace the canvas later.
 */
export function SimulatedCameraFeed({
  camera,
  showOverlays,
}: {
  camera: ShedCamera;
  showOverlays: boolean;
}) {
  const { locale } = useLanguage();
  const isPlanned = camera.status === "Planned Integration";

  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-xl border border-[#2C3A33] bg-[#16201B] text-white">
      {/* Subtle architectural grid lines to depict camera perspective without faking real video */}
      <div
        className="absolute inset-0 opacity-20"
        style={{
          backgroundImage:
            "linear-gradient(to right, #A8B9A0 1px, transparent 1px), linear-gradient(to bottom, #A8B9A0 1px, transparent 1px)",
          backgroundSize: "48px 48px",
        }}
      />

      {/* Center placeholder content */}
      <div className="absolute inset-0 flex flex-col items-center justify-center px-6 text-center z-10">
        {isPlanned ? (
          <>
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-white/10 ring-1 ring-white/15">
              <VideoOff className="h-5 w-5 text-[#C6D5BE]" />
            </div>
            <p className="text-sm font-semibold text-white">
              Camera Hardware Not Connected
            </p>
            <p className="mt-1 max-w-md text-xs text-white/70 leading-relaxed">
              This shed is slated for Phase 2 edge-camera onboarding. Clinical, reproductive, and manual welfare workflows continue operating normally without Smart Shed hardware.
            </p>
          </>
        ) : (
          <>
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-[#C28A1A]/20 ring-1 ring-[#E6B85C]/40">
              <Cpu className="h-5 w-5 text-[#F6DFAA]" />
            </div>
            <Badge className="mb-2 border-[#E6B85C]/50 bg-[#C28A1A]/25 text-[#F6DFAA] hover:bg-[#C28A1A]/25">
              SIMULATED DEMO FEED — NOT LIVE CCTV
            </Badge>
            <p className="text-sm font-semibold text-white">{camera.name}</p>
            <p className="mt-1 max-w-md text-xs text-white/70 leading-relaxed">
              Placeholder viewport demonstrating the planned Phase 2 Smart Shed integration contract (`POST /api/v1/integrations/smart-shed/observations`). No physical camera stream is attached.
            </p>
          </>
        )}
      </div>

      {/* Simulated illustrative bounding boxes when toggled on */}
      {!isPlanned && showOverlays && (
        <>
          <div className="hidden sm:block absolute left-[10%] top-[24%] h-[34%] w-[24%] rounded-md border border-dashed border-[#A8B9A0]/60 bg-[#A8B9A0]/5 pointer-events-none">
            <span className="absolute -top-5 left-0 rounded bg-[#10392E]/90 px-1.5 py-0.5 text-[9px] font-mono text-[#D8E5D1]">
              SIMULATED · ZONE: FEED ALLEY
            </span>
          </div>
          <div className="hidden sm:block absolute right-[10%] bottom-[16%] h-[30%] w-[26%] rounded-md border border-dashed border-[#A8B9A0]/60 bg-[#A8B9A0]/5 pointer-events-none">
            <span className="absolute -top-5 left-0 rounded bg-[#10392E]/90 px-1.5 py-0.5 text-[9px] font-mono text-[#D8E5D1]">
              SIMULATED · ZONE: REST AREA
            </span>
          </div>
        </>
      )}

      {/* Top HUD */}
      <div className="absolute left-3 right-3 top-3 flex items-center justify-between text-[10px] font-mono z-20">
        <div className="flex items-center gap-2 rounded bg-black/50 px-2 py-1 backdrop-blur-xs">
          <span
            className={
              isPlanned
                ? "h-2 w-2 rounded-full bg-neutral-400"
                : "h-2 w-2 rounded-full bg-[#E6B85C]"
            }
          />
          <span>{camera.id}</span>
          <span className="text-white/60">|</span>
          <span className="text-white/80">
            {isPlanned ? "OFFLINE" : "SIMULATED"}
          </span>
        </div>
        <div className="rounded bg-black/50 px-2 py-1 text-white/80 backdrop-blur-xs">
          {formatDateTime(camera.lastSampleTimestamp, locale)}
        </div>
      </div>

      {/* Bottom HUD */}
      <div className="absolute left-3 right-3 bottom-3 flex flex-wrap items-center justify-between gap-2 text-[10px] text-white/75 z-20">
        <span className="inline-flex items-center gap-1 rounded bg-black/45 px-2 py-1">
          <Info className="h-3 w-3 text-[#A8B9A0]" />
          {camera.resolution} · Pipeline: {camera.pipelineVersion}
        </span>
        <span className="rounded bg-black/45 px-2 py-1 font-mono">
          {camera.tetheringVisible
            ? "Tethering Check: Visible (Demo)"
            : "Tethering Check: Not Visible"}
        </span>
      </div>
    </div>
  );
}
