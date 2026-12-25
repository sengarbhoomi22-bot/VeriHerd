"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Video, Upload, Play, RefreshCw, Info, Film } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  AnimalBehaviorTimeline,
  AnimalWelfareAssessment,
  JobWelfareAssessmentResponse,
  SmartShedJobResponse,
  SmartShedVideoMetadata,
  VideoBehaviorAnalytics,
  WelfareAnalyticsResponse,
} from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  DisabledFeatureState,
  EmptyFarmState,
  ErrorState,
  PermissionNotice,
} from "@/components/shared/state-views";

const WELFARE_SCORING_ENABLED = false;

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
  const [farmAnalytics, setFarmAnalytics] = useState<WelfareAnalyticsResponse | null>(null);
  const [selectedTrackId, setSelectedTrackId] = useState<number | null>(null);
  const [timeline, setTimeline] = useState<AnimalBehaviorTimeline | null>(null);
  const [trackWelfare, setTrackWelfare] = useState<AnimalWelfareAssessment | null>(null);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [lookupJobId, setLookupJobId] = useState("");

  const canWrite =
    selectedFarmRole === "owner" ||
    selectedFarmRole === "farmer" ||
    selectedFarmRole === "veterinarian";

  const loadFarmAnalytics = useCallback(async (signal?: AbortSignal) => {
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
  }, [selectedFarmId]);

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
    try {
      const [an, jw] = await Promise.all([
        vatasaraApi.smartShed.getJobAnalytics(jobId),
        vatasaraApi.smartShed.getJobWelfare(jobId, {
          enable_scoring: WELFARE_SCORING_ENABLED,
        }),
      ]);
      setAnalytics(an);
      setJobWelfare(jw);
      const assessments = jw.assessments ?? [];
      if (assessments.length > 0) {
        setSelectedTrackId(assessments[0].track_id);
      }
      const blob = await vatasaraApi.smartShed.getJobOutputBlob(jobId);
      setVideoUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(blob);
      });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to load job results.");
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
        setError(
          err instanceof ApiError
            ? err.detail
            : "Processing job not found or inaccessible."
        );
      }
    },
    [loadCompletedResults, selectedFarmId]
  );

  // M-4: Reset job state on farm change and restore last job for selected farm
  useEffect(() => {
    setVideoMeta(null);
    setJob(null);
    setAnalytics(null);
    setJobWelfare(null);
    setSelectedTrackId(null);
    setTimeline(null);
    setTrackWelfare(null);
    setVideoUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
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

  if (!selectedFarmId) return <EmptyFarmState />;

  return (
    <div className="space-y-4">
      <div className="rounded-md border border-border bg-white p-3.5 flex items-start gap-2.5 text-xs text-muted-foreground">
        <Info className="h-4 w-4 text-forest shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-charcoal">Recorded-Video Prototype Scope:</span>{" "}
          Supports cow detection (COCO class 19) and temporary ByteTrack IDs (not permanent animal identities).
          Posture covers <code className="font-mono">LYING</code> / <code className="font-mono">STANDING</code> /{" "}
          <code className="font-mono">WALKING</code> / <code className="font-mono">INACTIVE</code>;{" "}
          <code className="font-mono">FEEDING</code> &amp; <code className="font-mono">DRINKING</code> remain{" "}
          <strong className="text-charcoal">UNAVAILABLE</strong>, and welfare scoring is <strong className="text-charcoal">DISABLED</strong> by default.
        </div>
      </div>

      {disabledMessage && (
        <DisabledFeatureState
          title="Smart Shed Video Pipeline Disabled"
          description={disabledMessage}
        />
      )}
      {error && <ErrorState message={error} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Upload className="h-4 w-4 text-forest" />
              Upload Recorded Shed Video
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {!canWrite ? (
              <PermissionNotice requiredRole="owner, farmer, or veterinarian" currentRole={selectedFarmRole} />
            ) : (
              <form onSubmit={handleUpload} className="space-y-3">
                <div className="space-y-1">
                  <Label className="text-xs">Video File (.mp4, .avi, .mov, .mkv)</Label>
                  <Input
                    type="file"
                    accept=".mp4,.avi,.mov,.mkv,video/*"
                    onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                    className="text-xs"
                  />
                </div>
                <Button type="submit" size="sm" className="w-full bg-forest text-white" disabled={!file || uploading}>
                  {uploading ? "Uploading & Validating..." : "Upload Video"}
                </Button>
              </form>
            )}

            {videoMeta && (
              <div className="rounded-md border border-border bg-warm/60 p-3 text-xs space-y-1.5">
                <p className="font-semibold text-charcoal">{videoMeta.original_filename}</p>
                <p className="text-muted-foreground">
                  {videoMeta.width}×{videoMeta.height} · {videoMeta.fps.toFixed(1)} FPS ·{" "}
                  {videoMeta.duration_seconds.toFixed(1)}s
                </p>
                {canWrite && (
                  <Button
                    size="sm"
                    variant="outline"
                    className="w-full h-7 text-xs"
                    disabled={processing}
                    onClick={() => void handleProcess()}
                  >
                    <Play className="h-3.5 w-3.5 mr-1 text-forest" />
                    {processing ? "Queueing..." : "Run Detection & Tracking"}
                  </Button>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-white lg:col-span-2">
          <CardHeader className="pb-2 flex flex-row items-center justify-between">
            <CardTitle className="text-sm flex items-center gap-2">
              <Video className="h-4 w-4 text-forest" />
              Recorded-Video Observation Summary
            </CardTitle>
            <Button size="sm" variant="ghost" onClick={() => void loadFarmAnalytics()}>
              <RefreshCw className="h-3.5 w-3.5" />
            </Button>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void loadJobById(lookupJobId);
              }}
              className="flex gap-2"
            >
              <Input
                value={lookupJobId}
                onChange={(e) => setLookupJobId(e.target.value)}
                placeholder="Load existing Job ID (32-char hex)..."
                className="font-mono text-xs"
              />
              <Button type="submit" size="sm" variant="outline" className="shrink-0">
                Load Job
              </Button>
            </form>

            <div className="rounded-md border border-sage/40 bg-sage-soft/30 px-3 py-2 text-muted-foreground">
              <span className="font-semibold text-charcoal">Scoring disabled.</span> Counts below describe recorded-video processing and evidence completeness only; they are not animal welfare scores or permanent identities.
            </div>

            {!farmAnalytics ? (
              <p className="text-muted-foreground">No completed recorded-video jobs are available for this farm yet.</p>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div className="rounded border border-border p-2.5">
                  <p className="text-muted-foreground">Videos Processed</p>
                  <p className="text-lg font-semibold">{farmAnalytics.total_jobs_evaluated}</p>
                </div>
                <div className="rounded border border-border p-2.5">
                  <p className="text-muted-foreground">Temporary Tracks</p>
                  <p className="text-lg font-semibold">{farmAnalytics.total_tracks_assessed}</p>
                </div>
                <div className="rounded border border-border p-2.5">
                  <p className="text-muted-foreground">Insufficient Evidence</p>
                  <p className="text-lg font-semibold">
                    {farmAnalytics.status_counts.INSUFFICIENT_EVIDENCE ?? 0}
                  </p>
                </div>
                <div className="rounded border border-border p-2.5">
                  <p className="text-muted-foreground">Review Signals</p>
                  <p className="text-lg font-semibold text-amber-muted">
                    {farmAnalytics.status_counts.ATTENTION_REQUIRED ?? 0}
                  </p>
                </div>
              </div>
            )}

            {job && (
              <div className="rounded-md border border-border p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px]">Job {job.job_id}</span>
                  <Badge variant="outline" className="capitalize">{job.status}</Badge>
                </div>
                {job.summary && (
                  <p className="text-muted-foreground">
                    Frames: {job.summary.total_frames_processed} · Detections: {job.summary.total_detections} ·
                    Temporary Track IDs: {job.summary.unique_tracking_ids} · Unknown:{" "}
                    {job.summary.unknown_behavior_percentage?.toFixed(1) ?? "0.0"}%
                  </p>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {job?.status === "completed" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <Film className="h-4 w-4 text-forest" />
                Annotated Output Video
              </CardTitle>
            </CardHeader>
            <CardContent>
              {videoUrl ? (
                <video src={videoUrl} controls className="w-full rounded border border-border bg-black" />
              ) : (
                <p className="text-xs text-muted-foreground">Loading annotated MP4...</p>
              )}
              {analytics && (
                <div className="mt-3 text-xs text-muted-foreground space-y-1">
                  <p>
                    Observed Animal-Time: {analytics.total_observed_animal_time_seconds.toFixed(1)}s ·
                    Transitions: {analytics.total_transitions} · Unknown:{" "}
                    {analytics.unknown_observation_percentage.toFixed(1)}%
                  </p>
                </div>
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Temporary Track Observations &amp; Timeline</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {jobWelfare && (
                <div className="flex flex-wrap gap-1.5">
                  {(jobWelfare.assessments ?? []).map((a) => (
                    <Button
                      key={a.track_id}
                      size="sm"
                      variant={selectedTrackId === a.track_id ? "default" : "outline"}
                      className={selectedTrackId === a.track_id ? "bg-forest text-white h-7 text-xs" : "h-7 text-xs"}
                      onClick={() => setSelectedTrackId(a.track_id)}
                    >
                      Track #{a.track_id} ({a.status} evidence)
                    </Button>
                  ))}
                </div>
              )}

              {trackWelfare && (
                <div className="rounded-md border border-border p-3 space-y-1.5 bg-warm/40">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">Temporary Track #{trackWelfare.track_id}</span>
                    <Badge variant="outline">{trackWelfare.status} evidence</Badge>
                  </div>
                  <p className="text-muted-foreground">{trackWelfare.explanation}</p>
                  <p className="text-muted-foreground">Welfare scoring is disabled; this is observation evidence only.</p>
                  {(trackWelfare.insufficiency_reasons ?? []).length > 0 && (
                    <p className="text-amber-muted">
                      Insufficiency: {(trackWelfare.insufficiency_reasons ?? []).join("; ")}
                    </p>
                  )}
                </div>
              )}

              {timeline && (
                <div className="space-y-1 max-h-48 overflow-y-auto">
                  {(timeline.segments ?? []).map((seg, idx) => (
                    <div key={idx} className="flex justify-between border-b border-border/60 py-1">
                      <span className="font-medium">{seg.behavior}</span>
                      <span className="text-muted-foreground">
                        {seg.start_time_seconds.toFixed(1)}s – {seg.end_time_seconds.toFixed(1)}s (
                        {seg.duration_seconds.toFixed(1)}s)
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
