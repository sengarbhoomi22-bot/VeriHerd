"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Download,
  Film,
  Info,
  Play,
  RefreshCw,
  Upload,
  Video,
} from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  AnimalBehaviorTimeline,
  AnimalWelfareAssessment,
  BehaviorObservation,
  JobWelfareAssessmentResponse,
  SmartShedJobResponse,
  SmartShedVideoMetadata,
  VideoBehaviorAnalytics,
  WelfareAnalyticsResponse,
} from "@/types/api";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
import { PageHeader } from "@/components/shared/page-header";
import {
  DisabledFeatureState,
  EmptyFarmState,
  ErrorState,
  PermissionNotice,
} from "@/components/shared/state-views";

const WELFARE_SCORING_ENABLED = false;

const SUPPORTED_BEHAVIORS = [
  "STANDING",
  "LYING",
  "WALKING",
  "INACTIVE",
  "UNKNOWN",
] as const;

const UNAVAILABLE_BEHAVIORS = ["FEEDING", "DRINKING"] as const;

const BEHAVIOR_BAR_COLOR: Record<string, string> = {
  WALKING: "bg-header",
  STANDING: "bg-[#4A7C59]",
  LYING: "bg-[#6B8E9B]",
  INACTIVE: "bg-accent-gold",
  UNKNOWN: "bg-[#B5AA9C]",
};

function statusBadgeVariant(status: AnimalWelfareAssessment["status"]) {
  if (status === "ATTENTION_REQUIRED") return "danger" as const;
  if (status === "OBSERVATIONS_AVAILABLE") return "success" as const;
  return "warning" as const;
}

export default function SmartShedPage() {
  const { selectedFarmId, selectedFarmRole } = useAuth();

  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [disabledMessage, setDisabledMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [videoMeta, setVideoMeta] = useState<SmartShedVideoMetadata | null>(null);
  const [job, setJob] = useState<SmartShedJobResponse | null>(null);
  const [analytics, setAnalytics] = useState<VideoBehaviorAnalytics | null>(null);
  const [jobWelfare, setJobWelfare] = useState<JobWelfareAssessmentResponse | null>(null);
  const [observations, setObservations] = useState<BehaviorObservation[]>([]);
  const [observationsTotal, setObservationsTotal] = useState(0);
  const [farmAnalytics, setFarmAnalytics] = useState<WelfareAnalyticsResponse | null>(null);

  const [selectedTrackId, setSelectedTrackId] = useState<number | null>(null);
  const [timeline, setTimeline] = useState<AnimalBehaviorTimeline | null>(null);
  const [trackWelfare, setTrackWelfare] = useState<AnimalWelfareAssessment | null>(null);

  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [videoLoading, setVideoLoading] = useState(false);
  const [videoError, setVideoError] = useState<string | null>(null);
  const [videoInfo, setVideoInfo] = useState<{ duration: number; width: number; height: number } | null>(null);
  const [lookupJobId, setLookupJobId] = useState("");

  const canWrite =
    selectedFarmRole === "owner" ||
    selectedFarmRole === "farmer" ||
    selectedFarmRole === "veterinarian";

  const loadFarmAnalytics = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedFarmId) return;
      try {
        const res = await vatasaraApi.smartShed.getWelfareAnalytics(
          { farm_id: selectedFarmId, enable_scoring: WELFARE_SCORING_ENABLED },
          signal
        );
        if (!signal?.aborted) setFarmAnalytics(res);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (err instanceof ApiError && err.status === 503) {
          setDisabledMessage(err.detail);
        }
      }
    },
    [selectedFarmId]
  );

  useEffect(() => {
    const ac = new AbortController();
    void loadFarmAnalytics(ac.signal);
    return () => ac.abort();
  }, [loadFarmAnalytics]);

  useEffect(() => {
    return () => {
      if (videoUrl) URL.revokeObjectURL(videoUrl);
    };
  }, [videoUrl]);

  const loadCompletedResults = useCallback(async (jobId: string) => {
    setVideoLoading(true);
    setVideoError(null);
    setVideoInfo(null);
    try {
      const [an, jw, beh] = await Promise.all([
        vatasaraApi.smartShed.getJobAnalytics(jobId),
        vatasaraApi.smartShed.getJobWelfare(jobId, {
          enable_scoring: WELFARE_SCORING_ENABLED,
        }),
        vatasaraApi.smartShed.getJobBehaviors(jobId, { limit: 500, offset: 0 }),
      ]);
      setAnalytics(an);
      setJobWelfare(jw);
      setObservations(beh.observations ?? []);
      setObservationsTotal(beh.total_observations ?? 0);

      const sorted = [...(jw.assessments ?? [])].sort(
        (a, b) => b.total_observed_duration_seconds - a.total_observed_duration_seconds
      );
      if (sorted.length > 0) {
        setSelectedTrackId(sorted[0].track_id);
      } else {
        setSelectedTrackId(null);
      }

      const blob = await vatasaraApi.smartShed.getJobOutputBlob(jobId);
      const mp4Blob = blob.type === "video/mp4" ? blob : new Blob([blob], { type: "video/mp4" });
      setVideoUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(mp4Blob);
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : "Failed to load job results.";
      setVideoError(msg);
      toast.error(msg);
    } finally {
      setVideoLoading(false);
    }
  }, []);

  const loadJobById = useCallback(
    async (jobId: string) => {
      const cleanId = jobId.trim();
      if (!cleanId) return;
      setError(null);
      try {
        const fetched = await vatasaraApi.smartShed.getJobStatus(cleanId);
        setJob(fetched);
        if (selectedFarmId && typeof window !== "undefined") {
          window.sessionStorage.setItem(
            `vatasara.smart_shed.last_job.${selectedFarmId}`,
            fetched.job_id
          );
        }
        if (fetched.status === "completed") {
          await loadCompletedResults(fetched.job_id);
        } else if (fetched.status === "failed") {
          setError(fetched.error_message || "Smart Shed job failed.");
        }
      } catch (err) {
        setJob(null);
        setAnalytics(null);
        setJobWelfare(null);
        setObservations([]);
        setObservationsTotal(0);
        setVideoUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return null;
        });
        setError(
          err instanceof ApiError
            ? err.detail
            : "Processing job not found or inaccessible."
        );
      }
    },
    [loadCompletedResults, selectedFarmId]
  );

  // Reset job state on farm change and restore last job for selected farm.
  useEffect(() => {
    setVideoMeta(null);
    setJob(null);
    setAnalytics(null);
    setJobWelfare(null);
    setObservations([]);
    setObservationsTotal(0);
    setSelectedTrackId(null);
    setTimeline(null);
    setTrackWelfare(null);
    setVideoUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setVideoError(null);
    setVideoInfo(null);
    setError(null);
    setDisabledMessage(null);
    if (!selectedFarmId || typeof window === "undefined") return;
    const savedJobId = window.sessionStorage.getItem(
      `vatasara.smart_shed.last_job.${selectedFarmId}`
    );
    if (savedJobId) {
      void loadJobById(savedJobId);
    }
  }, [loadJobById, selectedFarmId]);

  useEffect(() => {
    if (!job || (job.status !== "pending" && job.status !== "processing")) return;
    let active = true;
    const timer = setInterval(() => {
      void vatasaraApi.smartShed
        .getJobStatus(job.job_id)
        .then((updated) => {
          if (!active) return;
          setJob(updated);
          if (updated.status === "completed") {
            void loadCompletedResults(updated.job_id);
            void loadFarmAnalytics();
          } else if (updated.status === "failed") {
            setError(updated.error_message || "Smart Shed job failed.");
          }
        })
        .catch((err) => {
          if (!active) return;
          if (
            err instanceof ApiError &&
            (err.status === 401 || err.status === 403 || err.status === 404)
          ) {
            clearInterval(timer);
            setJob(null);
            setError(err.detail);
          }
        });
    }, 2500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [job, loadCompletedResults, loadFarmAnalytics]);

  useEffect(() => {
    if (!job || job.status !== "completed" || selectedTrackId === null) return;
    const ac = new AbortController();
    void Promise.all([
      vatasaraApi.smartShed.getAnimalTimeline(job.job_id, selectedTrackId, ac.signal),
      vatasaraApi.smartShed.getAnimalWelfare(
        selectedTrackId,
        { job_id: job.job_id, enable_scoring: WELFARE_SCORING_ENABLED },
        ac.signal
      ),
    ])
      .then(([tl, tw]) => {
        if (!ac.signal.aborted) {
          setTimeline(tl);
          setTrackWelfare(tw);
        }
      })
      .catch(() => {
        if (!ac.signal.aborted) {
          setTimeline(null);
          setTrackWelfare(null);
        }
      });
    return () => ac.abort();
  }, [job, selectedTrackId]);

  const sortedTracks = useMemo(() => {
    return [...(jobWelfare?.assessments ?? [])].sort(
      (a, b) => b.total_observed_duration_seconds - a.total_observed_duration_seconds
    );
  }, [jobWelfare]);

  // Honest diagnostics derived strictly from real returned observations.
  const obsDiagnostics = useMemo(() => {
    const n = observations.length;
    if (n === 0) return null;
    const rawCounts: Record<string, number> = {};
    const finalCounts: Record<string, number> = {};
    let edgeClipped = 0;
    let lowDetConf = 0;
    let heldBySmoothing = 0;
    let overlapBand = 0;

    for (const o of observations) {
      rawCounts[o.raw_behavior] = (rawCounts[o.raw_behavior] ?? 0) + 1;
      finalCounts[o.behavior] = (finalCounts[o.behavior] ?? 0) + 1;
      if (o.supporting_features?.edge_clipped === true) edgeClipped += 1;
      const dconf = o.supporting_features?.detection_confidence;
      if (typeof dconf === "number" && dconf < 0.35) lowDetConf += 1;
      if (o.smoothed_held) heldBySmoothing += 1;
      if ((o.notes ?? "").includes("overlap band")) overlapBand += 1;
    }

    return {
      sampled: n,
      rawCounts,
      finalCounts,
      edgeClippedPct: Math.round((edgeClipped / n) * 100),
      lowDetConfPct: Math.round((lowDetConf / n) * 100),
      overlapBandPct: Math.round((overlapBand / n) * 100),
      heldBySmoothing,
    };
  }, [observations]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId || !file) return;
    setUploading(true);
    setError(null);
    setDisabledMessage(null);
    try {
      const meta = await vatasaraApi.smartShed.uploadVideo(selectedFarmId, file);
      setVideoMeta(meta);
      setJob(null);
      setAnalytics(null);
      setJobWelfare(null);
      setObservations([]);
      setObservationsTotal(0);
      setVideoUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return null;
      });
      setVideoError(null);
      setVideoInfo(null);
      toast.success("Recorded video validated and uploaded");
    } catch (err) {
      if (err instanceof ApiError && err.status === 503) {
        setDisabledMessage(err.detail);
      } else {
        setError(err instanceof ApiError ? err.detail : "Video upload failed.");
      }
    } finally {
      setUploading(false);
    }
  };

  const handleProcess = async () => {
    if (!videoMeta) return;
    setProcessing(true);
    setError(null);
    try {
      const createdJob = await vatasaraApi.smartShed.processVideo(videoMeta.video_id, {
        behavior_enabled: true,
        show_behavior_overlay: true,
      });
      setJob(createdJob);
      if (selectedFarmId && typeof window !== "undefined") {
        window.sessionStorage.setItem(
          `vatasara.smart_shed.last_job.${selectedFarmId}`,
          createdJob.job_id
        );
      }
      toast.success("Smart Shed processing job queued");
    } catch (err) {
      if (err instanceof ApiError && err.status === 503) {
        setDisabledMessage(err.detail);
      } else {
        setError(err instanceof ApiError ? err.detail : "Unable to start processing.");
      }
    } finally {
      setProcessing(false);
    }
  };

  const handleDownloadOutput = () => {
    if (!videoUrl || !job) return;
    const a = document.createElement("a");
    a.href = videoUrl;
    a.download = `vatasara-smart-shed-${job.job_id}.mp4`;
    a.click();
  };

  if (!selectedFarmId) return <EmptyFarmState />;

  const isNonH264 =
    Boolean(job?.summary?.video_codec) &&
    job?.summary?.video_codec?.toLowerCase() !== "h264";

  return (
    <div className="space-y-5">
      <PageHeader
        title="Smart Shed"
        description="Recorded-video cow detection, temporary ByteTrack tracking, and evidence-checked observation summaries."
        badge={
          <Badge variant="warning">
            Scoring disabled
          </Badge>
        }
      />

      <Alert variant="info" title="Recorded-video prototype scope">
        <span className="text-xs">
          Detects COCO class 19 (<strong>cow</strong>) with temporary ByteTrack IDs (not permanent animal identities).{" "}
          Supported states: <code className="font-mono">STANDING</code>, <code className="font-mono">LYING</code>,{" "}
          <code className="font-mono">WALKING</code>, <code className="font-mono">INACTIVE</code>, and{" "}
          <code className="font-mono">UNKNOWN</code>.{" "}
          <code className="font-mono">FEEDING</code> and <code className="font-mono">DRINKING</code> remain{" "}
          <strong>UNAVAILABLE</strong> without a validated classifier.
        </span>
      </Alert>

      {disabledMessage && (
        <DisabledFeatureState
          title="Smart Shed Video Pipeline Disabled"
          description={disabledMessage}
        />
      )}
      {error && <ErrorState message={error} />}

      {/* Upload + Summary Strip */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card emphasis="strong" className="bg-surface">
          <CardHeader className="pb-3 border-b border-rule">
            <CardTitle className="flex items-center gap-2">
              <Upload className="h-4 w-4 text-header" aria-hidden="true" />
              Upload recorded video
            </CardTitle>
          </CardHeader>
          <CardContent className="pt-4 space-y-3">
            {!canWrite ? (
              <PermissionNotice
                requiredRole="owner, farmer, or veterinarian"
                currentRole={selectedFarmRole}
              />
            ) : (
              <form onSubmit={handleUpload} className="space-y-3">
                <div className="space-y-1.5">
                  <Label htmlFor="shed-video-file">
                    Video file (.mp4, .avi, .mov, .mkv)
                  </Label>
                  <Input
                    id="shed-video-file"
                    type="file"
                    accept=".mp4,.avi,.mov,.mkv,video/*"
                    onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                    className="text-xs"
                  />
                </div>
                <Button
                  type="submit"
                  variant="forest"
                  size="touch"
                  className="w-full"
                  disabled={!file || uploading}
                >
                  {uploading ? "Uploading & validating..." : "Upload video"}
                </Button>
              </form>
            )}

            {videoMeta && (
              <div className="rounded-sm border border-rule-strong bg-canvas p-3 text-xs space-y-2">
                <p className="font-bold text-ink truncate">{videoMeta.original_filename}</p>
                <p className="text-muted-foreground tabular-nums">
                  {videoMeta.width}×{videoMeta.height} · {videoMeta.fps.toFixed(1)} FPS ·{" "}
                  {videoMeta.duration_seconds.toFixed(1)}s
                </p>
                {canWrite && (
                  <Button
                    size="touch"
                    variant="default"
                    className="w-full"
                    disabled={processing}
                    onClick={() => void handleProcess()}
                  >
                    <Play className="h-4 w-4" aria-hidden="true" />
                    {processing ? "Queueing job..." : "Run detection & tracking"}
                  </Button>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card emphasis="strong" className="bg-surface lg:col-span-2">
          <CardHeader className="pb-3 border-b border-rule flex flex-row items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2">
              <Video className="h-4 w-4 text-header" aria-hidden="true" />
              Observation summary &amp; job lookup
            </CardTitle>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void loadFarmAnalytics()}
              aria-label="Refresh farm Smart Shed summary"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Refresh
            </Button>
          </CardHeader>
          <CardContent className="pt-4 space-y-4 text-xs">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void loadJobById(lookupJobId);
              }}
              className="flex flex-col sm:flex-row gap-2"
            >
              <Input
                value={lookupJobId}
                onChange={(e) => setLookupJobId(e.target.value)}
                placeholder="Load existing Job ID (UUID)..."
                aria-label="Load existing Smart Shed job ID"
                className="font-mono text-xs"
              />
              <Button type="submit" variant="outline" className="shrink-0">
                Load job
              </Button>
            </form>

            {!farmAnalytics ? (
              <p className="text-muted-foreground">
                No completed recorded-video jobs are available for this farm yet.
              </p>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div className="rounded-sm border border-rule-strong bg-canvas p-3">
                  <p className="text-[11px] font-bold uppercase text-muted-foreground">
                    Videos
                  </p>
                  <p className="font-display text-2xl font-extrabold text-ink tabular-nums">
                    {farmAnalytics.total_jobs_evaluated}
                  </p>
                </div>
                <div className="rounded-sm border border-rule-strong bg-canvas p-3">
                  <p className="text-[11px] font-bold uppercase text-muted-foreground">
                    Temp Tracks
                  </p>
                  <p className="font-display text-2xl font-extrabold text-ink tabular-nums">
                    {farmAnalytics.total_tracks_assessed}
                  </p>
                </div>
                <div className="rounded-sm border border-rule-strong bg-canvas p-3">
                  <p className="text-[11px] font-bold uppercase text-muted-foreground">
                    Insufficient
                  </p>
                  <p className="font-display text-2xl font-extrabold text-ink tabular-nums">
                    {farmAnalytics.status_counts.INSUFFICIENT_EVIDENCE ?? 0}
                  </p>
                </div>
                <div className="rounded-sm border border-rule-strong bg-canvas p-3">
                  <p className="text-[11px] font-bold uppercase text-muted-foreground">
                    Review Signals
                  </p>
                  <p className="font-display text-2xl font-extrabold text-amber-muted tabular-nums">
                    {farmAnalytics.status_counts.ATTENTION_REQUIRED ?? 0}
                  </p>
                </div>
              </div>
            )}

            {job && (
              <div className="rounded-sm border-2 border-ink/20 bg-canvas p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-semibold text-ink break-all">
                    Job {job.job_id}
                  </span>
                  <Badge
                    variant={
                      job.status === "completed"
                        ? "success"
                        : job.status === "failed"
                        ? "danger"
                        : "warning"
                    }
                    className="capitalize"
                  >
                    {job.status}
                  </Badge>
                </div>

                {job.summary && (
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-nums">
                    <span>
                      <strong className="text-ink">Detection:</strong>{" "}
                      {job.summary.total_frames_processed} frames ·{" "}
                      {job.summary.total_detections} boxes ·{" "}
                      {job.summary.unique_tracking_ids} temp IDs
                    </span>
                    <span>
                      <strong className="text-ink">Avg det. conf:</strong>{" "}
                      {job.summary.average_confidence != null
                        ? `${Math.round(job.summary.average_confidence * 100)}%`
                        : "Unavailable"}
                    </span>
                    <span>
                      <strong className="text-ink">Codec:</strong>{" "}
                      {job.summary.video_codec?.toUpperCase() || "Unknown"}
                    </span>
                    <span>
                      <strong className="text-ink">Duration:</strong>{" "}
                      {job.summary.video_duration_seconds.toFixed(1)}s
                    </span>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Processing indicator */}
      {job && (job.status === "pending" || job.status === "processing") && (
        <Alert variant="warning" title={`Job ${job.status}`}>
          Processing video frames with YOLO + ByteTrack and encoding browser-playable H.264 output. This page updates automatically.
        </Alert>
      )}

      {/* Completed Job Results: Video Player + Evidence Diagnostics */}
      {job?.status === "completed" && (
        <>
          {/* Distinction between Detection Success vs Welfare Assessment Eligibility */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Alert variant="success" title="Detection & tracking completed">
              <span className="tabular-nums">
                Processed <strong>{job.summary?.total_frames_processed ?? 0}</strong> frames,{" "}
                <strong>{job.summary?.total_detections ?? 0}</strong> cow detections across{" "}
                <strong>{job.summary?.unique_tracking_ids ?? 0}</strong> temporary track IDs
                {job.summary?.processing_time_seconds != null
                  ? ` in ${job.summary.processing_time_seconds.toFixed(1)}s.`
                  : "."}
              </span>
            </Alert>
            <Alert
              variant={
                (jobWelfare?.status_counts.OBSERVATIONS_AVAILABLE ?? 0) > 0 ||
                (jobWelfare?.status_counts.ATTENTION_REQUIRED ?? 0) > 0
                  ? "info"
                  : "warning"
              }
              title="Welfare assessment eligibility (scoring disabled)"
            >
              <span>
                <strong>
                  {jobWelfare?.status_counts.INSUFFICIENT_EVIDENCE ?? 0} of{" "}
                  {sortedTracks.length}
                </strong>{" "}
                temporary tracks returned <code>INSUFFICIENT_EVIDENCE</code>. Welfare scores remain suppressed until evidence thresholds are met and a validated posture model is enabled.
              </span>
            </Alert>
          </div>

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.15fr_0.85fr] items-start">
            {/* Annotated Output Video Player */}
            <Card emphasis="strong" className="bg-surface">
              <CardHeader className="pb-3 border-b border-rule flex flex-row items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2">
                  <Film className="h-4 w-4 text-header" aria-hidden="true" />
                  Annotated output video
                </CardTitle>
                <div className="flex items-center gap-2">
                  {job.summary?.video_codec && (
                    <Badge
                      variant={isNonH264 ? "warning" : "success"}
                      className="uppercase"
                    >
                      {job.summary.video_codec}
                    </Badge>
                  )}
                  {videoUrl && (
                    <Button size="sm" variant="outline" onClick={handleDownloadOutput}>
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      Download
                    </Button>
                  )}
                </div>
              </CardHeader>
              <CardContent className="pt-4 space-y-3">
                {isNonH264 && (
                  <Alert variant="warning" title="Non-H.264 output codec detected">
                    This output uses <code>{job.summary?.video_codec}</code>. Some browsers cannot play it inline — re-process the video with bundled H.264 transcoding or download the MP4.
                  </Alert>
                )}

                {videoLoading ? (
                  <div className="flex aspect-video w-full items-center justify-center rounded-sm border-2 border-dashed border-rule-strong bg-canvas text-xs font-semibold text-muted-foreground">
                    Loading annotated MP4...
                  </div>
                ) : videoError ? (
                  <div className="flex aspect-video w-full flex-col items-center justify-center gap-2 rounded-sm border-2 border-urgent bg-red-soft p-4 text-center text-xs text-[#6D1E14]">
                    <AlertCircle className="h-6 w-6 text-urgent" aria-hidden="true" />
                    <p className="font-bold">Unable to play annotated video inline</p>
                    <p>{videoError}</p>
                    {videoUrl && (
                      <Button size="sm" variant="outline" onClick={handleDownloadOutput}>
                        <Download className="h-3.5 w-3.5" aria-hidden="true" />
                        Download MP4 instead
                      </Button>
                    )}
                  </div>
                ) : videoUrl ? (
                  <video
                    key={videoUrl}
                    src={videoUrl}
                    controls
                    playsInline
                    preload="metadata"
                    onLoadedMetadata={(e) => {
                      const el = e.currentTarget;
                      setVideoInfo({
                        duration: el.duration,
                        width: el.videoWidth,
                        height: el.videoHeight,
                      });
                    }}
                    onError={() => {
                      setVideoError(
                        `Browser could not decode the output stream (codec: ${job.summary?.video_codec ?? "unknown"}). Download the MP4 or re-run with H.264 transcoding.`
                      );
                    }}
                    className="w-full aspect-video rounded-sm border-2 border-ink bg-ink object-contain"
                  />
                ) : (
                  <div className="flex aspect-video w-full items-center justify-center rounded-sm border-2 border-dashed border-rule-strong bg-canvas text-xs text-muted-foreground">
                    No annotated video loaded yet.
                  </div>
                )}

                <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-nums">
                  {videoInfo && (
                    <span>
                      <strong className="text-ink">Loaded:</strong>{" "}
                      {videoInfo.width}×{videoInfo.height} · {videoInfo.duration.toFixed(1)}s
                    </span>
                  )}
                  {analytics && (
                    <>
                      <span>
                        <strong className="text-ink">Animal-time:</strong>{" "}
                        {analytics.total_observed_animal_time_seconds.toFixed(1)}s
                      </span>
                      <span>
                        <strong className="text-ink">Transitions:</strong>{" "}
                        {analytics.total_transitions}
                      </span>
                      <span>
                        <strong className="text-ink">Unknown:</strong>{" "}
                        {analytics.unknown_observation_percentage.toFixed(1)}%
                      </span>
                    </>
                  )}
                </div>

                {(job.summary?.warnings ?? []).length > 0 && (
                  <ul className="space-y-1 rounded-sm border border-rule-strong bg-mustard-soft/60 p-3 text-xs text-ink">
                    {(job.summary?.warnings ?? []).map((w, idx) => (
                      <li key={idx} className="flex items-start gap-2">
                        <AlertTriangle className="h-3.5 w-3.5 mt-0.5 shrink-0 text-amber-muted" aria-hidden="true" />
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>

            {/* Track Selection + Evidence & Behavior Breakdown */}
            <div className="space-y-4">
              <Card emphasis="strong" className="bg-surface">
                <CardHeader className="pb-3 border-b border-rule">
                  <CardTitle>Temporary tracks ({sortedTracks.length})</CardTitle>
                </CardHeader>
                <CardContent className="pt-4 space-y-3 text-xs">
                  {sortedTracks.length === 0 ? (
                    <p className="text-muted-foreground">
                      No temporary tracks recorded in this video.
                    </p>
                  ) : (
                    <>
                      <div className="space-y-1.5">
                        <Label htmlFor="track-selector">Inspect temporary track</Label>
                        <Select
                          value={selectedTrackId !== null ? String(selectedTrackId) : undefined}
                          onValueChange={(v) => setSelectedTrackId(Number(v))}
                        >
                          <SelectTrigger id="track-selector">
                            <SelectValue placeholder="Choose temporary track" />
                          </SelectTrigger>
                          <SelectContent>
                            {sortedTracks.map((a) => (
                              <SelectItem key={a.track_id} value={String(a.track_id)}>
                                Track #{a.track_id} — {a.total_observed_duration_seconds.toFixed(1)}s ·{" "}
                                {a.known_behavior_percent.toFixed(0)}% known · {a.status}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>

                      <div className="max-h-44 overflow-y-auto rounded-sm border border-rule">
                        <Table>
                          <TableHeader>
                            <TableRow className="hover:bg-transparent">
                              <TableHead className="h-8 px-3">Track</TableHead>
                              <TableHead className="h-8 px-3">Duration</TableHead>
                              <TableHead className="h-8 px-3">Known</TableHead>
                              <TableHead className="h-8 px-3">Eligibility</TableHead>
                            </TableRow>
                          </TableHeader>
                          <TableBody>
                            {sortedTracks.map((a) => (
                              <TableRow
                                key={a.track_id}
                                data-state={selectedTrackId === a.track_id ? "selected" : undefined}
                                onClick={() => setSelectedTrackId(a.track_id)}
                                className="cursor-pointer"
                              >
                                <TableCell className="px-3 py-2 font-mono font-bold">
                                  #{a.track_id}
                                </TableCell>
                                <TableCell className="px-3 py-2 tabular-nums">
                                  {a.total_observed_duration_seconds.toFixed(1)}s
                                </TableCell>
                                <TableCell className="px-3 py-2 tabular-nums">
                                  {a.known_behavior_percent.toFixed(1)}%
                                </TableCell>
                                <TableCell className="px-3 py-2">
                                  <Badge variant={statusBadgeVariant(a.status)}>
                                    {a.status === "INSUFFICIENT_EVIDENCE"
                                      ? "Insufficient"
                                      : a.status === "ATTENTION_REQUIRED"
                                      ? "Review"
                                      : "Available"}
                                  </Badge>
                                </TableCell>
                              </TableRow>
                            ))}
                          </TableBody>
                        </Table>
                      </div>
                    </>
                  )}

                  {trackWelfare && (
                    <div className="rounded-sm border border-rule-strong bg-canvas p-3 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-display text-base font-bold text-ink">
                          Temporary Track #{trackWelfare.track_id}
                        </span>
                        <Badge variant={statusBadgeVariant(trackWelfare.status)}>
                          {trackWelfare.status}
                        </Badge>
                      </div>
                      <p className="text-muted-foreground leading-relaxed">
                        {trackWelfare.explanation}
                      </p>

                      {(trackWelfare.insufficiency_reasons ?? []).length > 0 && (
                        <div className="rounded-sm border border-amber-muted/40 bg-mustard-soft/70 p-2.5 space-y-1">
                          <p className="font-bold text-ink">
                            Why evidence is insufficient:
                          </p>
                          <ul className="list-disc list-inside space-y-0.5 text-ink/90">
                            {(trackWelfare.insufficiency_reasons ?? []).map((r, i) => (
                              <li key={i}>{r}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {timeline && (timeline.segments ?? []).length > 0 && (
                        <div className="space-y-1 pt-1">
                          <p className="font-bold text-ink">Observed segments</p>
                          <div className="max-h-36 overflow-y-auto divide-y divide-rule border border-rule bg-surface rounded-sm">
                            {(timeline.segments ?? []).map((seg, idx) => (
                              <div
                                key={idx}
                                className="flex items-center justify-between px-2.5 py-1.5 tabular-nums"
                              >
                                <span className="font-semibold text-ink">
                                  {seg.behavior}
                                </span>
                                <span className="text-muted-foreground">
                                  {seg.start_time_seconds.toFixed(1)}s–{seg.end_time_seconds.toFixed(1)}s (
                                  {seg.duration_seconds.toFixed(1)}s) ·{" "}
                                  {Math.round(seg.average_confidence * 100)}%
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Behaviour Distribution & Raw-vs-Smoothed Diagnostics */}
              {obsDiagnostics && (
                <Card emphasis="strong" className="bg-surface">
                  <CardHeader className="pb-3 border-b border-rule">
                    <CardTitle className="flex items-center gap-2">
                      <Info className="h-4 w-4 text-header" aria-hidden="true" />
                      Behaviour breakdown &amp; evidence diagnostics
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="pt-4 space-y-3 text-xs">
                    <p className="text-[11px] text-muted-foreground">
                      Based on {obsDiagnostics.sampled} sampled observation(s)
                      {observationsTotal > obsDiagnostics.sampled
                        ? ` (of ${observationsTotal} total)`
                        : ""}
                      . Smoothed labels determine eligibility; raw predictions are shown for transparency.
                    </p>

                    <div className="space-y-2">
                      {SUPPORTED_BEHAVIORS.map((label) => {
                        const fin = obsDiagnostics.finalCounts[label] ?? 0;
                        const raw = obsDiagnostics.rawCounts[label] ?? 0;
                        const pct = Math.round((fin / obsDiagnostics.sampled) * 100);
                        return (
                          <div key={label} className="space-y-1">
                            <div className="flex items-center justify-between tabular-nums">
                              <span className="font-bold text-ink">{label}</span>
                              <span className="text-muted-foreground">
                                {pct}% smoothed ({fin}) · raw: {raw}
                              </span>
                            </div>
                            <div className="h-2.5 w-full rounded-sm border border-rule bg-secondary overflow-hidden">
                              <div
                                className={`h-full ${BEHAVIOR_BAR_COLOR[label] ?? "bg-ink"}`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                          </div>
                        );
                      })}
                      <div className="flex flex-wrap gap-2 pt-1">
                        {UNAVAILABLE_BEHAVIORS.map((label) => (
                          <Badge key={label} variant="outline" className="border-dashed text-muted-foreground">
                            {label}: UNAVAILABLE
                          </Badge>
                        ))}
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2 pt-2 border-t border-rule text-center">
                      <div className="rounded-sm border border-rule bg-canvas p-2">
                        <p className="font-display text-lg font-extrabold text-ink tabular-nums">
                          {obsDiagnostics.edgeClippedPct}%
                        </p>
                        <p className="text-[10px] font-semibold text-muted-foreground">
                          Edge-clipped
                        </p>
                      </div>
                      <div className="rounded-sm border border-rule bg-canvas p-2">
                        <p className="font-display text-lg font-extrabold text-ink tabular-nums">
                          {obsDiagnostics.overlapBandPct}%
                        </p>
                        <p className="text-[10px] font-semibold text-muted-foreground">
                          AR overlap band
                        </p>
                      </div>
                      <div className="rounded-sm border border-rule bg-canvas p-2">
                        <p className="font-display text-lg font-extrabold text-ink tabular-nums">
                          {obsDiagnostics.lowDetConfPct}%
                        </p>
                        <p className="text-[10px] font-semibold text-muted-foreground">
                          Low det. conf
                        </p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
            <CheckCircle2 className="h-3.5 w-3.5 text-header shrink-0" aria-hidden="true" />
            <span>
              Pipeline method:{" "}
              <strong className="text-ink">
                {(job.summary?.behavior_classification_methods ?? ["heuristic"]).join(", ")}
              </strong>{" "}
              (no trained visual posture classifier configured). Temporary tracking IDs never link to permanent animal records.
            </span>
          </div>
        </>
      )}
    </div>
  );
}
