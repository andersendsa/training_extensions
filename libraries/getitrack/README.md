# getitrack

Multi-object tracking toolkit.

getitrack turns per frame detections into stable object tracks. It is detector agnostic: bring bounding boxes from any detection framework and get track ids back.

## Installation

Requires Python 3.11.5 through 3.14.

<!-- prettier-ignore -->
> [!NOTE]
> `getitrack` is not yet available through PyPI.

```bash
pip install -e .
```

For development:

```bash
just venv
```

## SparseTrack

SparseTrack estimates relative depth from the bottom edge of each bounding box.
It matches Kalman-predicted tracks to detections from near to far, carrying
unmatched candidates into the next depth level. The high- and low-confidence
passes have separate depth settings.

```python
from getitrack.algorithms import SparseTrackTracker
from getitrack.algorithms.configs.sparsetrack import SparseTrackConfig

tracker = SparseTrackTracker(SparseTrackConfig(depth_levels=1, depth_levels_low=3))
# Call once per frame, including frames with no detections.
tracked = tracker.update(detections)
```

The [YAML recipe](configs/sparsetrack.yaml) also works with
`BaseTracker.from_config`. For a moving camera, enable `gmc.enabled` and call
`tracker.apply_camera_motion(frame_bgr)` before each update.

[Paper](https://arxiv.org/abs/2306.05238) and [reference implementation](https://github.com/hustvl/SparseTrack).

## Development

```bash
just lint        # ruff + pyrefly
just test-unit   # pytest
```

## License

Apache License 2.0. See [LICENSE](../../LICENSE) for details.
