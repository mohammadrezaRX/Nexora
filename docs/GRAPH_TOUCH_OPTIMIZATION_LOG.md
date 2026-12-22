# Graph Touch & Canvas Optimization

## Touch interaction
- [x] Pinch zoom follows the gesture center.
- [x] Two-finger pan moves the canvas without requiring zoom.
- [x] Returning from multi-touch to one finger continues canvas panning.
- [x] Cancelled multi-touch gestures release parent interception and clear temporary selection/connection state.
- [x] Three-or-more pointer transitions no longer leave the canvas in a stuck gesture state.
- [x] Android touch-slop thresholds distinguish taps from drags.
- [x] Sub-slop finger jitter no longer moves nodes or pans the canvas.
- [x] Long-press on empty canvas starts region selection.
- [x] Double-tap timing and movement thresholds follow Android system settings.
- [x] Parent scroll interception is disabled during an active canvas gesture and restored on release/cancel.
- [x] Tap sequences are reset after drags, multi-touch, and interactions with other elements.
- [x] Cancelled gestures restore the prior node/group selection.

## Connection interaction
- [x] A connection can be dropped on the destination block body rather than a tiny input port.
- [x] Output touch targets scale with zoom.
- [x] The nearest output branch wins when touch targets overlap at low zoom.
- [x] Edge hit testing uses a coarse bounds check before curve-distance sampling.
- [x] Edge selection tolerance remains usable across the zoom range.

## Canvas rendering
- [x] Canvas grid is included in the drawing pass.
- [x] Grid spacing adapts when zoomed far out to avoid excessive line density.
- [x] Grid stroke and dot sizes remain visually stable across zoom levels.
- [x] Visible-node culling avoids temporary bounds allocations.
- [x] Edge rendering reuses its Bézier path and avoids temporary endpoint rectangles.
- [x] Node endpoint lookups use a change-aware index instead of repeated linear scans.
- [x] Graph indexes are invalidated when switching to a different project document.
- [x] Output port definitions are reused instead of allocated repeatedly during rendering.
- [x] Connected outputs are indexed once instead of rescanning every edge for every visible port.
- [x] Bézier edge culling uses the curve's control bounds so off-screen endpoints do not hide visible curves.
- [x] Node icon paths, repeated rectangles, and dash effects are reused to reduce per-frame allocations.

## Verification
- [ ] Final branch-head Android build and APK validation.
- [ ] Device testing for one-finger, two-finger, and three-finger gestures.
