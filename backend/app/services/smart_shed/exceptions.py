"""Domain exceptions for the Phase 2 Smart Shed video storage and ML pipeline."""


class SmartShedError(Exception):
    """Base exception for all Smart Shed video storage and processing errors."""


class UnsupportedVideoFormatError(SmartShedError):
    """Raised when an uploaded video file extension is not permitted."""


class UploadTooLargeError(SmartShedError):
    """Raised when a streamed upload exceeds the configured byte size limit."""


class VideoDurationExceededError(SmartShedError):
    """Raised when a video's duration exceeds SMART_SHED_MAX_DURATION_SECONDS."""


class CorruptedVideoError(SmartShedError):
    """Raised when a video file is empty, unreadable, or fails decoding."""


class InvalidVideoMetadataError(SmartShedError):
    """Raised when OpenCV reports missing, non-finite, or invalid video metadata."""


class InvalidVideoIdError(SmartShedError):
    """Raised when a video identifier fails canonical UUID validation or path checks."""


class InvalidJobIdError(SmartShedError):
    """Raised when a processing job identifier fails canonical UUID validation."""


class VideoNotFoundError(SmartShedError):
    """Raised when a referenced video ID does not exist in local storage."""


class JobNotFoundError(SmartShedError):
    """Raised when a referenced processing job ID does not exist."""


class OutputNotReadyError(SmartShedError):
    """Raised when requesting an annotated output video before job completion."""


class ModelLoadError(SmartShedError):
    """Raised when the YOLO detection model or tracking dependency fails to load."""


class VideoProcessingError(SmartShedError):
    """Raised when frame detection, tracking, or annotated output encoding fails."""


class StorageError(SmartShedError):
    """Raised when local filesystem storage or atomic metadata persistence fails."""


class InvalidZoneConfigError(SmartShedError):
    """Raised when feeding or water zone coordinates fail validation."""


class TrackNotFoundError(SmartShedError):
    """Raised when a requested temporary tracking ID does not exist in a job."""
