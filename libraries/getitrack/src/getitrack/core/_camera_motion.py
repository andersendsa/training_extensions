# Copyright (C) 2026 Intel Corporation
# SPDX-License-Identifier: Apache-2.0
"""Shared camera-motion compensation for Kalman-based trackers."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import numpy as np

from getitrack.algorithms.bytetrack import ByteTrackTracker
from getitrack.algorithms.configs.bytetrack import CameraMotionTrackerConfig
from getitrack.utils import xyah_to_xyxy

if TYPE_CHECKING:
    from getitrack.motion.gmc import BaseMotionEstimator


class CameraMotionTracker(ByteTrackTracker):
    """Warp predicted boxes and Kalman states before association when GMC is enabled."""

    def __init__(self, config: CameraMotionTrackerConfig) -> None:
        super().__init__(config)
        self._cmc: BaseMotionEstimator | None = None
        self._pending_warp: np.ndarray | None = None

    def reset(self) -> None:
        """Clear staged camera motion and the estimator's frame history."""
        super().reset()
        self._pending_warp = None
        if self._cmc is not None:
            self._cmc.reset()

    @property
    def cmc(self) -> BaseMotionEstimator | None:
        """Lazily-built camera-motion estimator from ``config.gmc``, or None if disabled."""
        gmc = cast("CameraMotionTrackerConfig", self.config).gmc
        if self._cmc is None and gmc.enabled:
            from getitrack.motion.gmc import BaseMotionEstimator

            self._cmc = BaseMotionEstimator.from_config(gmc)
        return self._cmc

    def apply_camera_motion(self, frame_bgr: np.ndarray) -> np.ndarray | None:
        """Estimate camera motion from ``frame_bgr`` and stage it for the next `update`.

        Call once per frame before `update` when GMC is enabled::

            tracker.apply_camera_motion(frame)
            out = tracker.update(dets)

        The staged warp is consumed and cleared during the next `update`'s
        prediction step. Returns the ``2x3`` affine, or None when GMC is disabled.
        """
        estimator = self.cmc
        if estimator is None:
            return None
        self._pending_warp = estimator.estimate(frame_bgr)
        return self._pending_warp

    def _predict_all(self) -> None:
        # Warp the just-predicted track states by the staged camera motion.
        # The warp is consumed once; a frame without a staged warp gets no
        # compensation.
        super()._predict_all()
        if self._pending_warp is not None:
            self._apply_cmc(self._pending_warp)
            self._pending_warp = None

    def _apply_cmc(self, warp: np.ndarray) -> None:
        """Transform every Kalman state (mean and covariance) by the affine ``warp``.

        The ``xyah`` state is mapped by an aspect-preserving Jacobian: position
        ``(x, y)`` and velocity ``(vx, vy)`` are transformed by the ``2x2`` linear
        part, height ``h`` and its velocity ``vh`` are scaled by ``sqrt(|det|)``,
        and the aspect ratio ``a`` (and ``va``) is left unchanged. The translation
        is added to the position afterwards.
        """
        if not self._kalman_states:
            return
        linear = np.asarray(warp[:2, :2], dtype=np.float64)
        translation = np.asarray(warp[:2, 2], dtype=np.float64)
        scale = float(np.sqrt(abs(np.linalg.det(linear))))
        jacobian = np.eye(8, dtype=np.float64)
        jacobian[:2, :2] = linear
        jacobian[3, 3] = scale
        jacobian[4:6, 4:6] = linear
        jacobian[7, 7] = scale
        tids = list(self._kalman_states)
        for tid in tids:
            mean, cov = self._kalman_states[tid]
            mean = jacobian @ mean
            mean[:2] += translation
            cov = jacobian @ cov @ jacobian.T
            self._kalman_states[tid] = (mean, cov)
        boxes = xyah_to_xyxy(np.stack([self._kalman_states[tid][0][:4] for tid in tids], axis=0)).astype(np.float32)
        for i, tid in enumerate(tids):
            self._tracks[tid].bbox = boxes[i]
