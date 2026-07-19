"""Pluggable analysis rules for force, posture, trajectory, and fusion."""

from .force import ForceAnalysis, ForceAnalyzer, classify_force, normalize_peak
from .fusion import FusionAnalyzer, FusionResult, fuse_feedback, fuse_results
from .posture import (
    PostureAnalysis,
    PostureAnalyzer,
    PostureHitResult,
    analyze_posture,
    classify_posture,
)
from .trajectory import (
    TrajectoryAnalysis,
    TrajectoryAnalyzer,
    TrajectoryPoint,
    path_length,
    trajectory_similarity,
)

__all__ = [
    "ForceAnalysis",
    "ForceAnalyzer",
    "FusionAnalyzer",
    "FusionResult",
    "PostureAnalysis",
    "PostureAnalyzer",
    "PostureHitResult",
    "TrajectoryAnalysis",
    "TrajectoryAnalyzer",
    "TrajectoryPoint",
    "analyze_posture",
    "classify_force",
    "classify_posture",
    "fuse_feedback",
    "fuse_results",
    "normalize_peak",
    "path_length",
    "trajectory_similarity",
]
