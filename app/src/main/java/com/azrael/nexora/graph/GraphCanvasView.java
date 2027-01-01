package com.azrael.nexora.graph;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextDirectionHeuristics;
import android.text.TextPaint;
import android.text.TextUtils;
import android.view.GestureDetector;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import android.view.ViewConfiguration;

import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.ArrayList;
import java.util.List;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

public final class GraphCanvasView extends View {
    public interface SelectionListener { void onSelected(GraphDocument.Node node); }
    public interface ConnectionListener { void onConnectionResult(boolean success, String message); }
    public interface OutputSelectionListener { void onOutputSelected(GraphDocument.Node node, String output); }
    public interface EdgeSelectionListener {
        void onEdgeSelected(GraphDocument.Node source, String output, GraphDocument.Node target);
    }
    public interface EdgeSelectionStateListener { void onEdgeSelectionStateChanged(boolean selected); }
    public interface NodeActionListener { void onNodeAction(GraphDocument.Node node); }
    public interface GraphChangedListener { void onGraphChanged(); }
    public interface MultiSelectionListener { void onSelectionChanged(int count); }

    private static final float NODE_W = 260f;
    private static final float NODE_H = 112f;
    private static final float PORT_R = 10f;
    private static final float GRID = 30f;
    private static final String[] OUTPUT_NEXT = {"next"};
    private static final String[] OUTPUT_TRUE_FALSE = {"true", "false"};
    private static final String[] OUTPUT_ALLOWED_LIMITED = {"allowed", "limited"};
    private static final String[] OUTPUT_CAPTURE = {"captured", "waiting", "invalid", "exhausted"};
    private static final String[] OUTPUT_BODY_DONE = {"body", "done"};
    private static final String[] OUTPUT_PROCEED_SKIPPED = {"proceed", "skipped"};
    private static final String[] OUTPUT_SUCCESS_FAILED = {"success", "failed"};
    private static final String[] OUTPUT_SUCCESS_NOT_FOUND = {"success", "not_found"};
    private static final String[] OUTPUT_SENT_FAILED = {"sent", "failed"};
    private static final String[] OUTPUT_EXISTS_MISSING = {"exists", "missing"};
    private static final String[] OUTPUT_DELETED_NOT_FOUND = {"deleted", "not_found"};
    private static final String[] OUTPUT_FOUND_NOT_FOUND = {"found", "not_found"};
    private static final String[] OUTPUT_UPDATED_NOT_FOUND = {"updated", "not_found"};
    private static final String[] OUTPUT_SENT_UNCONFIGURED = {"sent", "unconfigured"};
    private static final String[] OUTPUT_NONE = new String[0];

    private int workspaceAccent = 0xFFC58CF4;
    private GraphDocument graph;
    private final Map<String, GraphDocument.Node> nodeLookup = new HashMap<>();
    private long nodeLookupSignature = Long.MIN_VALUE;
    private final Map<String, Set<String>> connectedOutputsByNode = new HashMap<>();
    private long edgeLookupSignature = Long.MIN_VALUE;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path edgePath = new Path();
    private final Path iconPath = new Path();
    private final Path connectionPreviewPath = new Path();
    private final RectF scratchRect = new RectF();
    private final RectF nodeBoundsScratch = new RectF();
    private final RectF edgeLabelScratch = new RectF();
    private static final float[] EDGE_DASH_INTERVALS = {3f, 12f};
    private static final float[] SELECTION_DASH_INTERVALS = {7f, 4f};
    private static final float[] UNREACHABLE_DASH_INTERVALS = {7f, 4f};
    private static final DashPathEffect SELECTION_DASH =
            new DashPathEffect(SELECTION_DASH_INTERVALS, 0f);
    private static final DashPathEffect UNREACHABLE_DASH =
            new DashPathEffect(UNREACHABLE_DASH_INTERVALS, 0f);
    private DashPathEffect animatedEdgeDash =
            new DashPathEffect(EDGE_DASH_INTERVALS, 0f);
    private final LinkedHashMap<String, StaticLayout> textLayoutCache =
            new LinkedHashMap<String, StaticLayout>(96, 0.75f, true) {
                @Override protected boolean removeEldestEntry(java.util.Map.Entry<String, StaticLayout> eldest) {
                    return size() > 192;
                }
            };
    private final float density;
    private Bitmap textureTile;
    private final ScaleGestureDetector scaleDetector;
    private final GestureDetector gestureDetector;
    private final int touchSlop;
    private final int doubleTapSlop;
    private GraphDocument.Node selected;
    private SelectionListener selectionListener;
    private ConnectionListener connectionListener;
    private OutputSelectionListener outputSelectionListener;
    private EdgeSelectionListener edgeSelectionListener;
    private EdgeSelectionStateListener edgeSelectionStateListener;
    private NodeActionListener nodeActionListener;
    private GraphChangedListener graphChangedListener;
    private MultiSelectionListener multiSelectionListener;
    private Set<String> unreachableNodeIds = new HashSet<>();
    private final Set<String> selectedNodeIds = new LinkedHashSet<>();
    private final Map<String, float[]> dragStartPositions = new HashMap<>();
    private boolean selectionModeEnabled;
    private boolean snapToGridEnabled;
    private boolean selectingRegion;
    private float selectionAnchorX;
    private float selectionAnchorY;
    private RectF selectionRect;
    private float panX;
    private float panY;
    private float zoom = 0.88f;
    private float downX;
    private float downY;
    private float touchStartX;
    private float touchStartY;
    private float previousScaleFocusX;
    private float previousScaleFocusY;
    private float nodeStartX;
    private float nodeStartY;
    private boolean draggingNode;
    private boolean panning;
    private boolean moved;
    private boolean multiTouch;
    private boolean suppressClickAfterMultitouch;
    private boolean longPressSelecting;
    private boolean hasScaleFocus;
    private String connectingFrom;
    private String connectingOutput;
    private GraphDocument.Edge pendingEdgeSelection;
    private String selectedEdgeFrom;
    private String selectedEdgeOutput;
    private String selectedEdgeTo;
    private float pointerX;
    private float pointerY;
    private long lastTapTime;
    private String lastTapNodeId;
    private long lastBlankTapTime;
    private float lastBlankTapX;
    private float lastBlankTapY;
    private float lastTapX;
    private float lastTapY;
    private boolean darkMode;
    private ValueAnimator selectionAnimator;
    private ValueAnimator edgeAnimator;
    private ValueAnimator cameraAnimator;
    private float selectionPulse;
    private float edgePhase;

    public GraphCanvasView(Context context, GraphDocument graph) {
        super(context);
        this.graph = graph;
        refreshNodeLookup();
        refreshEdgeLookup();
        density = getResources().getDisplayMetrics().density;
        int textureResource = getResources().getIdentifier("grain_tile", "drawable", context.getPackageName());
        if (textureResource != 0) textureTile = BitmapFactory.decodeResource(getResources(), textureResource);
        touchSlop = ViewConfiguration.get(context).getScaledTouchSlop();
        doubleTapSlop = ViewConfiguration.get(context).getScaledDoubleTapSlop();
        gestureDetector = new GestureDetector(context, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent event) {
                return true;
            }

            @Override public void onLongPress(MotionEvent event) {
                if (multiTouch || connectingFrom != null) return;
                float worldX = (event.getX() - panX) / (density * zoom);
                float worldY = (event.getY() - panY) / (density * zoom);
                String[] output = new String[1];
                if (hitNode(worldX, worldY) != null
                        || hitEdge(worldX, worldY) != null
                        || hitOutput(worldX, worldY, output) != null) return;

                lastBlankTapTime = 0;
                lastTapTime = 0;
                lastTapNodeId = null;
                // Long-press on empty canvas, then drag, selects a region.
                selectionAnchorX = worldX;
                selectionAnchorY = worldY;
                selectionRect = new RectF(worldX, worldY, worldX, worldY);
                selectingRegion = true;
                longPressSelecting = true;
                draggingNode = false;
                panning = false;
                setSelectedNode(null);
                invalidate();
            }
        });
        gestureDetector.setIsLongpressEnabled(true);
        scaleDetector = new ScaleGestureDetector(context, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScaleBegin(ScaleGestureDetector detector) {
                previousScaleFocusX = detector.getFocusX();
                previousScaleFocusY = detector.getFocusY();
                hasScaleFocus = true;
                return true;
            }

            @Override public boolean onScale(ScaleGestureDetector detector) {
                float focusX = detector.getFocusX();
                float focusY = detector.getFocusY();

                // Move the canvas with the pinch centroid, even when scale stays at 1.
                if (hasScaleFocus) {
                    panX += focusX - previousScaleFocusX;
                    panY += focusY - previousScaleFocusY;
                }
                float worldX = (focusX - panX) / (density * zoom);
                float worldY = (focusY - panY) / (density * zoom);
                zoom = clamp(zoom * detector.getScaleFactor(), 0.18f, 6.0f);
                panX = focusX - worldX * density * zoom;
                panY = focusY - worldY * density * zoom;

                previousScaleFocusX = focusX;
                previousScaleFocusY = focusY;
                hasScaleFocus = true;
                invalidate();
                return true;
            }

            @Override public void onScaleEnd(ScaleGestureDetector detector) {
                hasScaleFocus = false;
            }
        });
        setLongClickable(true);
        // Keep the canvas GPU accelerated; software rendering made pan/zoom and redraws stutter.
        setBackgroundColor(0xFFF3F5FA);
        setFocusable(true);
        setContentDescription("صفحه طراحی و اتصال بلوک‌های ربات");
    }

    private float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
    public void setDarkMode(boolean value) {
        darkMode = value;
        setBackgroundColor(darkMode ? 0xFF080D17 : 0xFFF2F6FB);
        invalidate();
    }

    public void setWorkspaceAccent(int color) {
        workspaceAccent = color;
        invalidate();
    }

    private int workspaceAccentWithAlpha(int alpha) {
        return (workspaceAccent & 0x00FFFFFF) | ((alpha & 0xFF) << 24);
    }

    public void setGraph(GraphDocument value) {
        if (value == null) throw new IllegalArgumentException("Graph cannot be null.");
        graph = value;
        // A replaced document is a new cache domain even if ids and edge labels match.
        nodeLookupSignature = Long.MIN_VALUE;
        edgeLookupSignature = Long.MIN_VALUE;
        refreshNodeLookup();
        refreshEdgeLookup();
        setSelectedNode(null);
        connectingFrom = null;
        connectingOutput = null;
        pendingEdgeSelection = null;
        clearSelectedEdge();
        multiTouch = false;
        suppressClickAfterMultitouch = false;
        longPressSelecting = false;
        hasScaleFocus = false;
        lastTapTime = 0;
        lastTapNodeId = null;
        lastBlankTapTime = 0;
        selectedNodeIds.clear();
        dragStartPositions.clear();
        selectionRect = null;
        selectingRegion = false;
        draggingNode = false;
        panning = false;
        notifyMultiSelectionChanged();
        invalidate();
    }

    public void setSelectionListener(SelectionListener value) { selectionListener = value; }
    public void setConnectionListener(ConnectionListener value) { connectionListener = value; }
    public void setOutputSelectionListener(OutputSelectionListener value) { outputSelectionListener = value; }
    public void setEdgeSelectionListener(EdgeSelectionListener value) { edgeSelectionListener = value; }
    public void setEdgeSelectionStateListener(EdgeSelectionStateListener value) { edgeSelectionStateListener = value; }
    public void setNodeActionListener(NodeActionListener value) { nodeActionListener = value; }
    public void setGraphChangedListener(GraphChangedListener value) { graphChangedListener = value; }
    public void setMultiSelectionListener(MultiSelectionListener value) { multiSelectionListener = value; }
    public void setSelectionModeEnabled(boolean enabled) {
        selectionModeEnabled = enabled;
        selectingRegion = false;
        selectionRect = null;
        dragStartPositions.clear();
        invalidate();
    }
    public boolean isSelectionModeEnabled() { return selectionModeEnabled; }
    public void setSnapToGridEnabled(boolean enabled) { snapToGridEnabled = enabled; }
    public boolean isSnapToGridEnabled() { return snapToGridEnabled; }
    public int getSelectedNodeCount() { return selectedNodeIds.size(); }
    public List<String> getSelectedNodeIds() { return new ArrayList<>(selectedNodeIds); }
    public void setSelectedNodeIds(List<String> nodeIds) {
        refreshNodeLookup();
        selectedNodeIds.clear();
        if (nodeIds != null) {
            for (String id : nodeIds) {
                if (id != null && findNodeFast(id) != null) selectedNodeIds.add(id);
            }
        }
        String focusId = selectedNodeIds.isEmpty() ? null : selectedNodeIds.iterator().next();
        setSelectedNode(focusId == null ? null : findNodeFast(focusId));
        notifyMultiSelectionChanged();
        invalidate();
    }
    private void notifyMultiSelectionChanged() {
        if (multiSelectionListener != null)
            multiSelectionListener.onSelectionChanged(selectedNodeIds.size());
    }
    public void setUnreachableNodeIds(Set<String> values) {
        unreachableNodeIds = values == null ? new HashSet<>() : new HashSet<>(values);
        invalidate();
    }
    public void focusNode(String nodeId) {
        refreshNodeLookup();
        GraphDocument.Node node = findNodeFast(nodeId);
        if (node == null) return;
        if (zoom < 0.62f) zoom = 0.82f;
        panX = getWidth() / 2f - (node.x + NODE_W / 2f) * density * zoom;
        panY = getHeight() / 2f - (node.y + NODE_H / 2f) * density * zoom;
        setSelectedNode(node);
        invalidate();
    }
    public GraphDocument.Node getSelected() { return selected; }

    public void clearSelection() {
        pendingEdgeSelection = null;
        connectingFrom = null;
        connectingOutput = null;
        draggingNode = false;
        panning = false;
        multiTouch = false;
        longPressSelecting = false;
        hasScaleFocus = false;
        clearSelectedEdge();
        selectedNodeIds.clear();
        dragStartPositions.clear();
        selectionRect = null;
        selectingRegion = false;
        setSelectedNode(null);
        notifyMultiSelectionChanged();
    }

    private void clearSelectedEdge() {
        boolean wasSelected = selectedEdgeFrom != null;
        selectedEdgeFrom = null;
        selectedEdgeOutput = null;
        selectedEdgeTo = null;
        if (wasSelected && edgeSelectionStateListener != null)
            edgeSelectionStateListener.onEdgeSelectionStateChanged(false);
        invalidate();
    }

    private void setSelectedEdge(GraphDocument.Edge edge) {
        if (edge == null) {
            clearSelectedEdge();
            return;
        }
        selectedEdgeFrom = edge.from;
        selectedEdgeOutput = edge.output;
        selectedEdgeTo = edge.to;
        if (edgeSelectionStateListener != null)
            edgeSelectionStateListener.onEdgeSelectionStateChanged(true);
        invalidate();
    }

    private void setSelectedNode(GraphDocument.Node node) {
        selected = node;
        if (selectionAnimator != null) selectionAnimator.cancel();
        selectionPulse = 0f;
        if (node != null) {
            selectionAnimator = ValueAnimator.ofFloat(0f, 1f);
            selectionAnimator.setDuration(340);
            selectionAnimator.setInterpolator(new android.view.animation.DecelerateInterpolator(1.6f));
            selectionAnimator.addUpdateListener(animation -> {
                selectionPulse = (float) animation.getAnimatedValue();
                invalidate();
            });
            selectionAnimator.start();
        }
        invalidate();
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        if (selected != null) setSelectedNode(selected);
        if (!graph.edges.isEmpty()) {
            edgeAnimator = ValueAnimator.ofFloat(0f, 18f);
            edgeAnimator.setDuration(1050);
            edgeAnimator.setInterpolator(new android.view.animation.DecelerateInterpolator(1.25f));
            edgeAnimator.addUpdateListener(animation -> {
                float next = (float) animation.getAnimatedValue();
                if ((int) next != (int) edgePhase) {
                    edgePhase = next;
                    animatedEdgeDash = new DashPathEffect(EDGE_DASH_INTERVALS, edgePhase);
                    invalidate();
                }
            });
            edgeAnimator.start();
        }
    }

    @Override protected void onDetachedFromWindow() {
        if (selectionAnimator != null) selectionAnimator.cancel();
        if (edgeAnimator != null) edgeAnimator.cancel();
        if (cameraAnimator != null) cameraAnimator.cancel();
        super.onDetachedFromWindow();
    }

    public void zoomIn() {
        zoomAroundAnimated(getWidth() / 2f, getHeight() / 2f, 1.18f);
    }

    public void zoomOut() {
        zoomAroundAnimated(getWidth() / 2f, getHeight() / 2f, 1f / 1.18f);
    }

    public void resetView() {
        animateCameraTo(0.88f, dp(18), dp(30), 245L,
                new android.view.animation.DecelerateInterpolator(1.4f));
    }

    private void zoomAroundAnimated(float focusX, float focusY, float factor) {
        float worldX = (focusX - panX) / (density * zoom);
        float worldY = (focusY - panY) / (density * zoom);
        float targetZoom = clamp(zoom * factor, 0.18f, 6.0f);
        float targetPanX = focusX - worldX * density * targetZoom;
        float targetPanY = focusY - worldY * density * targetZoom;
        animateCameraTo(targetZoom, targetPanX, targetPanY, 190L,
                new android.view.animation.DecelerateInterpolator(1.55f));
    }

    private void animateCameraTo(float targetZoom, float targetPanX, float targetPanY,
                                 long durationMs, android.view.animation.Interpolator interpolator) {
        if (cameraAnimator != null) cameraAnimator.cancel();
        final float startZoom = zoom;
        final float startPanX = panX;
        final float startPanY = panY;
        cameraAnimator = ValueAnimator.ofFloat(0f, 1f);
        cameraAnimator.setDuration(durationMs);
        cameraAnimator.setInterpolator(interpolator);
        cameraAnimator.addUpdateListener(animation -> {
            float t = (float) animation.getAnimatedValue();
            zoom = startZoom + (targetZoom - startZoom) * t;
            panX = startPanX + (targetPanX - startPanX) * t;
            panY = startPanY + (targetPanY - startPanY) * t;
            invalidate();
        });
        cameraAnimator.start();
    }

    /** Smoothly frames the graph when an editor first opens. */
    public void fitToContentAnimated() {
        if (graph.nodes.isEmpty() || getWidth() <= 0 || getHeight() <= 0) return;
        float minX = Float.MAX_VALUE, minY = Float.MAX_VALUE;
        float maxX = -Float.MAX_VALUE, maxY = -Float.MAX_VALUE;
        for (GraphDocument.Node node : graph.nodes) {
            minX = Math.min(minX, node.x);
            minY = Math.min(minY, node.y);
            maxX = Math.max(maxX, node.x + NODE_W);
            maxY = Math.max(maxY, node.y + NODE_H);
        }
        float worldW = Math.max(1, maxX - minX);
        float worldH = Math.max(1, maxY - minY);
        float availableW = Math.max(dp(120), getWidth() - dp(56));
        float availableH = Math.max(dp(120), getHeight() - dp(72));
        final float targetZoom = clamp(Math.min(availableW / (worldW * density),
                availableH / (worldH * density)), 0.18f, 1.4f);
        final float targetPanX = (getWidth() - worldW * density * targetZoom) / 2f
                - minX * density * targetZoom;
        final float targetPanY = (getHeight() - worldH * density * targetZoom) / 2f
                - minY * density * targetZoom;
        animateCameraTo(targetZoom, targetPanX, targetPanY, 380L,
                new android.view.animation.DecelerateInterpolator(1.35f));
    }

    public void fitToContent() {
        if (graph.nodes.isEmpty() || getWidth() <= 0 || getHeight() <= 0) return;
        float minX = Float.MAX_VALUE, minY = Float.MAX_VALUE;
        float maxX = -Float.MAX_VALUE, maxY = -Float.MAX_VALUE;
        for (GraphDocument.Node node : graph.nodes) {
            minX = Math.min(minX, node.x);
            minY = Math.min(minY, node.y);
            maxX = Math.max(maxX, node.x + NODE_W);
            maxY = Math.max(maxY, node.y + NODE_H);
        }
        float worldW = Math.max(1, maxX - minX);
        float worldH = Math.max(1, maxY - minY);
        float availableW = Math.max(dp(120), getWidth() - dp(56));
        float availableH = Math.max(dp(120), getHeight() - dp(72));
        zoom = clamp(Math.min(availableW / (worldW * density),
                availableH / (worldH * density)), 0.18f, 1.4f);
        panX = (getWidth() - worldW * density * zoom) / 2f - minX * density * zoom;
        panY = (getHeight() - worldH * density * zoom) / 2f - minY * density * zoom;
        invalidate();
    }

    /**
     * Keep the user's current viewport during history restoration. Only refit
     * when the restored graph is completely outside the visible world area;
     * this avoids surprising zoom/pan jumps on ordinary Undo and Redo.
     */
    public void ensureContentVisible() {
        if (graph.nodes.isEmpty() || getWidth() <= 0 || getHeight() <= 0) return;
        float minX = Float.MAX_VALUE, minY = Float.MAX_VALUE;
        float maxX = -Float.MAX_VALUE, maxY = -Float.MAX_VALUE;
        for (GraphDocument.Node node : graph.nodes) {
            minX = Math.min(minX, node.x);
            minY = Math.min(minY, node.y);
            maxX = Math.max(maxX, node.x + NODE_W);
            maxY = Math.max(maxY, node.y + NODE_H);
        }
        RectF content = new RectF(minX, minY, maxX, maxY);
        float visibleLeft = -panX / (density * zoom);
        float visibleTop = -panY / (density * zoom);
        RectF viewport = new RectF(visibleLeft, visibleTop,
                visibleLeft + getWidth() / (density * zoom),
                visibleTop + getHeight() / (density * zoom));
        if (!RectF.intersects(content, viewport)) fitToContent();
    }

    private float dp(float value) { return value * density; }

    /**
     * Build a stable node index only when the graph's node identities/order change.
     * Rendering and hit-testing can then resolve edge endpoints in O(1), instead
     * of repeatedly scanning up to 500 nodes for every edge.
     */
    private void refreshNodeLookup() {
        long signature = 1469598103934665603L;
        for (GraphDocument.Node node : graph.nodes) {
            signature ^= node.id.hashCode();
            signature *= 1099511628211L;
            signature ^= System.identityHashCode(node);
            signature *= 1099511628211L;
        }
        if (signature == nodeLookupSignature && nodeLookup.size() == graph.nodes.size()) return;

        nodeLookup.clear();
        for (GraphDocument.Node node : graph.nodes) {
            if (!nodeLookup.containsKey(node.id)) nodeLookup.put(node.id, node);
        }
        nodeLookupSignature = signature;
    }

    private GraphDocument.Node findNodeFast(String id) {
        return id == null ? null : nodeLookup.get(id);
    }

    /**
     * Cache which outputs already have an edge. drawNode asks this for every
     * visible port, so scanning the entire edge list per port was unnecessarily
     * expensive on large graphs.
     */
    private void refreshEdgeLookup() {
        long signature = 1469598103934665603L;
        for (GraphDocument.Edge edge : graph.edges) {
            signature ^= edge.from.hashCode();
            signature *= 1099511628211L;
            signature ^= edge.output.hashCode();
            signature *= 1099511628211L;
        }
        if (signature == edgeLookupSignature) return;

        connectedOutputsByNode.clear();
        for (GraphDocument.Edge edge : graph.edges) {
            Set<String> outputs = connectedOutputsByNode.get(edge.from);
            if (outputs == null) {
                outputs = new HashSet<>();
                connectedOutputsByNode.put(edge.from, outputs);
            }
            outputs.add(edge.output);
        }
        edgeLookupSignature = signature;
    }

    private boolean isOutputConnected(String nodeId, String output) {
        Set<String> outputs = connectedOutputsByNode.get(nodeId);
        return outputs != null && outputs.contains(output);
    }

    @Override
    protected void onDraw(Canvas screen) {
        refreshNodeLookup();
        refreshEdgeLookup();
        super.onDraw(screen);
        screen.save();
        screen.translate(panX, panY);
        screen.scale(density * zoom, density * zoom);
        float left = -panX / (density * zoom);
        float top = -panY / (density * zoom);
        RectF viewport = new RectF(left - NODE_W, top - NODE_H,
                left + getWidth() / (density * zoom) + NODE_W,
                top + getHeight() / (density * zoom) + NODE_H);
        drawGrid(screen);
        drawEdges(screen, viewport);
        for (GraphDocument.Node node : graph.nodes) {
            if (node.x + NODE_W >= viewport.left && node.x <= viewport.right
                    && node.y + NODE_H >= viewport.top && node.y <= viewport.bottom) {
                drawNode(screen, node);
            }
        }
        drawConnectionPreview(screen);
        drawSelectionRectangle(screen);
        screen.restore();
    }
    private int backgroundGrid() { return darkMode ? 0xFF142234 : 0xFFE7EEF6; }
    private void drawGrid(Canvas canvas) {
        float visibleLeft = -panX / (density * zoom);
        float visibleTop = -panY / (density * zoom);
        float visibleRight = visibleLeft + getWidth() / (density * zoom);
        float visibleBottom = visibleTop + getHeight() / (density * zoom);

        // A restrained radial wash gives the canvas depth without competing with nodes.
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(new android.graphics.RadialGradient(
                (visibleLeft + visibleRight) * 0.52f,
                (visibleTop + visibleBottom) * 0.34f,
                Math.max(visibleRight - visibleLeft, visibleBottom - visibleTop) * 0.78f,
                darkMode ? new int[] {workspaceAccentWithAlpha(0x25), workspaceAccentWithAlpha(0x0B), 0x00080D17}
                        : new int[] {workspaceAccentWithAlpha(0x18), workspaceAccentWithAlpha(0x08), 0x00F2F6FB},
                null, android.graphics.Shader.TileMode.CLAMP));
        canvas.drawRect(visibleLeft, visibleTop, visibleRight, visibleBottom, paint);
        paint.setShader(null);

        // Keep the grid readable and bounded when zoomed far out.
        float gridStep = GRID;
        if (gridStep * zoom < 12f) {
            gridStep *= (float) Math.ceil(12f / (gridStep * zoom));
        }
        float startX = (float) Math.floor(visibleLeft / gridStep) * gridStep;
        float startY = (float) Math.floor(visibleTop / gridStep) * gridStep;
        paint.setStyle(Paint.Style.STROKE);
        for (float x = startX; x <= visibleRight + gridStep; x += gridStep) {
            boolean major = Math.round(x / gridStep) % 5 == 0;
            paint.setColor(major ? (darkMode ? 0xFF20384D : 0xFFD5E0EC) : backgroundGrid());
            paint.setStrokeWidth((major ? 0.95f : 0.5f) / zoom);
            canvas.drawLine(x, visibleTop, x, visibleBottom, paint);
        }
        for (float y = startY; y <= visibleBottom + gridStep; y += gridStep) {
            boolean major = Math.round(y / gridStep) % 5 == 0;
            paint.setColor(major ? (darkMode ? 0xFF20384D : 0xFFD5E0EC) : backgroundGrid());
            paint.setStrokeWidth((major ? 0.95f : 0.5f) / zoom);
            canvas.drawLine(visibleLeft, y, visibleRight, y, paint);
        }

        paint.setStyle(Paint.Style.FILL);
        paint.setColor(darkMode ? 0x664A819B : 0x557A93AA);
        float dotStep = gridStep * 5f;
        for (float x = startX; x <= visibleRight + dotStep; x += dotStep) {
            for (float y = startY; y <= visibleBottom + dotStep; y += dotStep) {
                canvas.drawCircle(x, y, 0.8f / zoom, paint);
            }
        }
        if (textureTile != null && !textureTile.isRecycled()) {
            paint.setShader(new BitmapShader(textureTile,
                    android.graphics.Shader.TileMode.REPEAT,
                    android.graphics.Shader.TileMode.REPEAT));
            paint.setColor(Color.WHITE);
            paint.setAlpha(darkMode ? 14 : 18);
            canvas.drawRect(visibleLeft, visibleTop, visibleRight, visibleBottom, paint);
            paint.setAlpha(255);
            paint.setShader(null);
        }
    }

    private String[] outputKeys(GraphDocument.Node node) {
        switch (node.kind) {
            case "logic.condition": return OUTPUT_TRUE_FALSE;
            case "group.check_admin": return OUTPUT_TRUE_FALSE;
            case "group.moderate_message": return OUTPUT_NEXT;
            case "group.slow_mode": return OUTPUT_ALLOWED_LIMITED;
            case "input.capture": return OUTPUT_CAPTURE;
            case "flow.repeat": return OUTPUT_BODY_DONE;
            case "flow.while": return OUTPUT_BODY_DONE;
            case "flow.once": return OUTPUT_PROCEED_SKIPPED;
            case "file.receive": return OUTPUT_SUCCESS_FAILED;
            case "file.project": return OUTPUT_SUCCESS_NOT_FOUND;
            case "file.send": return OUTPUT_SENT_FAILED;
            case "file.inspect": return OUTPUT_SUCCESS_NOT_FOUND;
            case "file.exists": return OUTPUT_EXISTS_MISSING;
            case "file.delete": return OUTPUT_DELETED_NOT_FOUND;
            case "file.list": return OUTPUT_SUCCESS_FAILED;
            case "support.ticket_lookup": return OUTPUT_FOUND_NOT_FOUND;
            case "support.ticket_update": return OUTPUT_UPDATED_NOT_FOUND;
            case "support.handoff": return OUTPUT_SENT_UNCONFIGURED;
            case "flow.end": return OUTPUT_NONE;
            default: return OUTPUT_NEXT;
        }
    }

    private float outputX(GraphDocument.Node node, String output) {
        String[] keys = outputKeys(node);
        for (int i = 0; i < keys.length; i++) {
            if (!keys[i].equals(output)) continue;
            float fraction = keys.length == 1 ? 0.5f
                    : (keys.length == 2 ? (i == 0 ? 0.30f : 0.70f)
                    : 0.14f + i * (0.72f / (keys.length - 1)));
            return node.x + NODE_W * fraction;
        }
        return node.x + NODE_W / 2f;
    }

    private String outputLabel(String output) {
        switch (output) {
            case "true": return "بله";
            case "false": return "خیر";
            case "captured": return "دریافت شد";
            case "waiting": return "انتظار";
            case "invalid": return "نامعتبر";
            case "exhausted": return "اتمام تلاش";
            case "body": return "بدنه";
            case "done": return "خروج";
            case "proceed": return "اجرا";
            case "skipped": return "رد شد";
            case "success": return "موفق";
            case "failed": return "ناموفق";
            case "exists": return "موجود";
            case "missing": return "ناموجود";
            case "deleted": return "حذف شد";
            case "found": return "پیدا شد";
            case "not_found": return "پیدا نشد";
            case "updated": return "به‌روز شد";
            case "sent": return "ارسال شد";
            case "unconfigured": return "بدون مقصد";
            default: return "ادامه";
        }
    }
    private void drawEdges(Canvas canvas, RectF viewport) {
        for (GraphDocument.Edge edge : graph.edges) {
            GraphDocument.Node from = findNodeFast(edge.from);
            GraphDocument.Node to = findNodeFast(edge.to);
            if (from == null || to == null) continue;
            float sx = outputX(from, edge.output);
            float sy = from.y + NODE_H;
            float tx = to.x + NODE_W / 2f;
            float ty = to.y;
            float curve = Math.max(46f, Math.abs(ty - sy) * 0.48f);

            // Cull by the full Bézier control bounds, not only endpoint blocks:
            // a long curved connection may cross the viewport while both nodes
            // are outside it.
            float minX = Math.min(sx, tx);
            float maxX = Math.max(sx, tx);
            float minY = Math.min(Math.min(sy, sy + curve), Math.min(ty - curve, ty));
            float maxY = Math.max(Math.max(sy, sy + curve), Math.max(ty - curve, ty));
            if (maxX < viewport.left || minX > viewport.right
                    || maxY < viewport.top || minY > viewport.bottom) continue;
            edgePath.reset();
            edgePath.moveTo(sx, sy);
            edgePath.cubicTo(sx, sy + curve, tx, ty - curve, tx, ty);

            boolean inverted = "logic.condition".equals(from.kind)
                    && from.config.optBoolean("editor_negate", false);
            boolean positive = ("true".equals(edge.output) || "captured".equals(edge.output)
                    || "found".equals(edge.output) || "updated".equals(edge.output)
                    || "sent".equals(edge.output));
            boolean negative = ("false".equals(edge.output) || "invalid".equals(edge.output)
                    || "not_found".equals(edge.output) || "unconfigured".equals(edge.output));
            if ("true".equals(edge.output) || "false".equals(edge.output))
                positive = ("true".equals(edge.output) != inverted);
            int edgeColor = positive ? 0xFF48DCCB
                    : (negative ? 0xFFFF8AAE : (darkMode ? 0xFF67C8EB : 0xFF5888A8));

            boolean selectedEdge = edge.from.equals(selectedEdgeFrom)
                    && edge.output.equals(selectedEdgeOutput)
                    && edge.to.equals(selectedEdgeTo);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeJoin(Paint.Join.ROUND);
            if (selectedEdge) {
                paint.setColor(darkMode ? 0x496ADCF2 : 0x33167FA8);
                paint.setStrokeWidth(17f);
                canvas.drawPath(edgePath, paint);
            }
            paint.setColor((edgeColor & 0x00FFFFFF) | (darkMode ? 0x25000000 : 0x1D000000));
            paint.setStrokeWidth(8f);
            canvas.drawPath(edgePath, paint);
            paint.setColor(edgeColor);
            paint.setStrokeWidth(selectedEdge ? 2.8f : 2.1f);
            canvas.drawPath(edgePath, paint);
            paint.setPathEffect(animatedEdgeDash);
            paint.setColor(darkMode ? 0xBFE7F6FF : 0xBFFFFFFF);
            paint.setStrokeWidth(0.9f);
            canvas.drawPath(edgePath, paint);
            paint.setPathEffect(null);
            paint.setStyle(Paint.Style.FILL);

            paint.setTextSize(9.5f);
            paint.setFakeBoldText(true);
            String label = outputLabel(edge.output);
            float labelWidth = paint.measureText(label);
            float chipWidth = labelWidth + 16f;
            edgeLabelScratch.set(sx - chipWidth / 2f, sy + 15f,
                    sx + chipWidth / 2f, sy + 34f);
            paint.setColor(darkMode ? 0xEE0D1928 : 0xEEF7FAFD);
            canvas.drawRoundRect(edgeLabelScratch, 8f, 8f, paint);
            paint.setColor(edgeColor);
            canvas.drawText(label, sx - labelWidth / 2f, sy + 28f, paint);
            paint.setFakeBoldText(false);
        }
    }
    private void drawNode(Canvas canvas, GraphDocument.Node node) {
        int accent = colorFor(node.kind);
        int fill = blendColor(darkMode ? 0xFF111B2A : 0xFFFBFCFF,
                accent, darkMode ? 0.17f : 0.075f);
        int textColor = darkMode ? 0xFFF0F7FF : 0xFF18283C;
        nodeBoundsScratch.set(node.x, node.y, node.x + NODE_W, node.y + NODE_H);
        RectF rect = nodeBoundsScratch;

        paint.setColor(darkMode ? 0x70000000 : 0x1C10243B);
        scratchRect.set(rect.left, rect.top + 7, rect.right, rect.bottom + 7);
        canvas.drawRoundRect(scratchRect, 18, 18, paint);

        paint.setShader(new android.graphics.LinearGradient(
                rect.left, rect.top, rect.right, rect.bottom,
                fill, shade(fill, darkMode ? 0.84f : 0.97f),
                android.graphics.Shader.TileMode.CLAMP));
        canvas.drawRoundRect(rect, 18, 18, paint);
        paint.setShader(null);

        paint.setColor(withAlpha(blendColor(accent, 0xFFFFFFFF, 0.16f),
                darkMode ? 0x32 : 0x1B));
        scratchRect.set(rect.left + 2, rect.top + 2, rect.right - 2, rect.top + 27);
        canvas.drawRoundRect(scratchRect, 16, 16, paint);

        paint.setColor(accent);
        scratchRect.set(rect.right - 3, rect.top + 13, rect.right - 1, rect.bottom - 13);
        canvas.drawRoundRect(scratchRect, 1.2f, 1.2f, paint);

        boolean unreachable = unreachableNodeIds.contains(node.id);
        paint.setStyle(Paint.Style.STROKE);
        boolean selectedInGroup = selectedNodeIds.contains(node.id);
        if (node == selected) {
            paint.setColor(workspaceAccentWithAlpha((int) (0x1C + selectionPulse * 0x28)));
            paint.setStrokeWidth(8f + selectionPulse * 2.5f);
            canvas.drawRoundRect(rect, 18, 18, paint);
            paint.setColor(workspaceAccent);
            paint.setStrokeWidth(2f + selectionPulse * 0.8f);
        } else if (selectedInGroup) {
            paint.setColor(workspaceAccent);
            paint.setStrokeWidth(2.0f);
        } else {
            paint.setColor(unreachable ? 0xFFFFB36D
                    : blendColor(darkMode ? accent : 0xFFB9C8D8, accent, darkMode ? 0.92f : 0.58f));
            paint.setStrokeWidth(unreachable ? 2.1f : 1.0f);
            if (unreachable) paint.setPathEffect(UNREACHABLE_DASH);
        }
        canvas.drawRoundRect(rect, 18, 18, paint);
        paint.setPathEffect(null);
        paint.setStyle(Paint.Style.FILL);

        paint.setColor(withAlpha(accent, darkMode ? 0x3A : 0x24));
        scratchRect.set(rect.left + 13, rect.top + 12, rect.left + 43, rect.top + 42);
        canvas.drawRoundRect(scratchRect, 10, 10, paint);
        drawNodeIcon(canvas, node, rect.left + 13, rect.top + 12, accent);

        paint.setColor(textColor);
        paint.setTextSize(15f);
        paint.setFakeBoldText(true);
        drawFarsiText(canvas, titleFor(node), node.x + 52, node.y + 14,
                NODE_W - 68, 15f, textColor, true, 1);
        paint.setFakeBoldText(false);
        paint.setTextSize(11.5f);
        String detail = detailFor(node);
        drawFarsiText(canvas, detail, node.x + 17, node.y + 40,
                NODE_W - 34, 11.5f, textColor, false, 2);

        paint.setTextSize(9.5f);
        int hintColor = darkMode ? 0xFF9BB0C3 : 0xFF718197;
        String hint = unreachable ? "جدا از مسیر شروع · در خروجی نیست"
                : (node == selected ? "انتخاب شده" : "برای تنظیم، دوبار لمس کن");
        paint.setFakeBoldText(unreachable || node == selected);
        drawFarsiText(canvas, hint, node.x + 17, node.y + 87,
                NODE_W - 34, 9.5f, unreachable ? 0xFFFFB36D : hintColor,
                unreachable || node == selected, 1);
        paint.setFakeBoldText(false);

        if (!"trigger.message".equals(node.kind)) drawPort(
                canvas, node.x + NODE_W / 2f, node.y, 0xFFEAF0FA);
        for (String output : outputKeys(node)) {
            int portColor;
            switch (output) {
                case "true":
                case "captured":
                case "found":
                case "updated":
                case "sent":
                    portColor = 0xFF35C18D;
                    break;
                case "false":
                case "invalid":
                case "not_found":
                case "unconfigured":
                    portColor = 0xFFFFB36D;
                    break;
                case "waiting":
                    portColor = 0xFF8EB5FF;
                    break;
                default:
                    portColor = 0xFFEAF0FA;
                    break;
            }
            if ("logic.condition".equals(node.kind)
                    && node.config.optBoolean("editor_negate", false)
                    && ("true".equals(output) || "false".equals(output)))
                portColor = "true".equals(output) ? 0xFFFFB36D : 0xFF35C18D;
            float portX = outputX(node, output);
            drawPort(canvas, portX, node.y + NODE_H, portColor);
            if (!isOutputConnected(node.id, output)) {
                String outputText = outputLabel(output);
                paint.setTextSize(9f);
                paint.setFakeBoldText(true);
                float textWidth = paint.measureText(outputText);
                float chipWidth = Math.max(34f, textWidth + 12f);
                scratchRect.set(portX - chipWidth / 2f, node.y + NODE_H + 7f,
                        portX + chipWidth / 2f, node.y + NODE_H + 24f);
                paint.setColor(darkMode ? 0xEE15263A : 0xEEF7FAFD);
                canvas.drawRoundRect(scratchRect, 7f, 7f, paint);
                paint.setColor(portColor);
                canvas.drawText(outputText, portX - textWidth / 2f,
                        node.y + NODE_H + 19f, paint);
                paint.setFakeBoldText(false);
            }
        }
    }

    /**
     * Compact Lucide-style vector glyphs for every supported graph block.
     * They are drawn directly on the canvas, so the icon library adds no runtime
     * dependency, bitmap atlas, or per-node resource decoding.
     */
    private void drawNodeIcon(Canvas canvas, GraphDocument.Node node, float x, float y, int accent) {
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(1.85f);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
        paint.setColor(darkMode ? blendColor(accent, 0xFFFFFFFF, 0.16f) : accent);
        // Avoid a permanent glow on every node; selection and workspace accents carry focus.
        Path path = iconPath;
        path.reset();

        switch (node.kind) {
            case "trigger.message":
                canvas.drawCircle(x + 15, y + 15, 7.2f, paint);
                canvas.drawCircle(x + 15, y + 15, 2.2f, paint);
                canvas.drawLine(x + 15, y + 1, x + 15, y + 4, paint);
                canvas.drawLine(x + 15, y + 26, x + 15, y + 29, paint);
                canvas.drawLine(x + 1, y + 15, x + 4, y + 15, paint);
                canvas.drawLine(x + 26, y + 15, x + 29, y + 15, paint);
                break;

            case "message.send_text":
                drawRoundRectScratch(canvas, x + 3, y + 4, x + 27, y + 22, 5, 5);
                path.moveTo(x + 8, y + 22); path.lineTo(x + 6, y + 28);
                path.lineTo(x + 15, y + 22); canvas.drawPath(path, paint);
                canvas.drawLine(x + 8, y + 10, x + 22, y + 10, paint);
                canvas.drawLine(x + 8, y + 15, x + 18, y + 15, paint);
                break;

            case "message.send_keypad":
                drawRoundRectScratch(canvas, x + 6, y + 2, x + 24, y + 28, 4, 4);
                canvas.drawLine(x + 10, y + 8, x + 20, y + 8, paint);
                for (int row = 0; row < 3; row++)
                    for (int col = 0; col < 2; col++)
                        canvas.drawCircle(x + 11 + col * 7, y + 13 + row * 5, 1.1f, paint);
                canvas.drawLine(x + 12, y + 25, x + 18, y + 25, paint);
                break;

            case "message.remove_keypad":
                drawRoundRectScratch(canvas, x + 6, y + 2, x + 24, y + 28, 4, 4);
                canvas.drawLine(x + 10, y + 8, x + 20, y + 8, paint);
                canvas.drawLine(x + 10, y + 13, x + 20, y + 13, paint);
                canvas.drawCircle(x + 12, y + 19, 1.1f, paint);
                canvas.drawCircle(x + 17, y + 19, 1.1f, paint);
                canvas.drawLine(x + 19, y + 24, x + 27, y + 24, paint);
                break;

            case "logic.condition":
                path.moveTo(x + 15, y + 2); path.lineTo(x + 28, y + 15);
                path.lineTo(x + 15, y + 28); path.lineTo(x + 2, y + 15);
                path.close(); canvas.drawPath(path, paint);
                canvas.drawLine(x + 15, y + 8, x + 15, y + 16, paint);
                canvas.drawCircle(x + 15, y + 21, 1, paint);
                break;

            case "template.customization":
                canvas.drawLine(x + 4, y + 7, x + 26, y + 7, paint);
                canvas.drawLine(x + 4, y + 15, x + 26, y + 15, paint);
                canvas.drawLine(x + 4, y + 23, x + 26, y + 23, paint);
                canvas.drawCircle(x + 11, y + 7, 2.7f, paint);
                canvas.drawCircle(x + 20, y + 15, 2.7f, paint);
                canvas.drawCircle(x + 9, y + 23, 2.7f, paint);
                break;

            case "template.form_field":
                // Form field: label plus an editable input underline and caret.
                canvas.drawCircle(x + 7, y + 8, 2, paint);
                canvas.drawLine(x + 12, y + 8, x + 25, y + 8, paint);
                canvas.drawLine(x + 5, y + 16, x + 25, y + 16, paint);
                canvas.drawLine(x + 5, y + 23, x + 20, y + 23, paint);
                canvas.drawLine(x + 23, y + 19, x + 23, y + 27, paint);
                break;

            case "template.output":
                drawRoundRectScratch(canvas, x + 3, y + 4, x + 22, y + 26, 4, 4);
                canvas.drawLine(x + 9, y + 11, x + 17, y + 11, paint);
                canvas.drawLine(x + 9, y + 16, x + 17, y + 16, paint);
                canvas.drawLine(x + 16, y + 21, x + 27, y + 21, paint);
                path.moveTo(x + 22, y + 16); path.lineTo(x + 27, y + 21);
                path.lineTo(x + 22, y + 26); canvas.drawPath(path, paint);
                break;

            case "data.set_variable":
                drawRoundRectScratch(canvas, x + 3, y + 4, x + 27, y + 26, 5, 5);
                paint.setStyle(Paint.Style.FILL); paint.setTextSize(15);
                paint.setFakeBoldText(true); canvas.drawText("x", x + 8, y + 20, paint);
                paint.setFakeBoldText(false); paint.setStyle(Paint.Style.STROKE);
                canvas.drawLine(x + 17, y + 11, x + 23, y + 11, paint);
                canvas.drawLine(x + 17, y + 17, x + 23, y + 17, paint);
                break;

            case "data.modify_variable":
                // Arithmetic operation: a paired plus/minus control, distinct from assignment.
                canvas.drawCircle(x + 10, y + 10, 6.2f, paint);
                canvas.drawLine(x + 7, y + 10, x + 13, y + 10, paint);
                canvas.drawLine(x + 10, y + 7, x + 10, y + 13, paint);
                canvas.drawCircle(x + 21, y + 21, 6.2f, paint);
                canvas.drawLine(x + 18, y + 21, x + 24, y + 21, paint);
                break;

            case "data.set_conversation":
                drawDatabaseIcon(canvas, x, y);
                canvas.drawLine(x + 22, y + 5, x + 28, y + 5, paint);
                canvas.drawLine(x + 25, y + 2, x + 25, y + 8, paint);
                break;

            case "data.delete_conversation":
                drawDatabaseIcon(canvas, x, y);
                canvas.drawLine(x + 21, y + 3, x + 28, y + 10, paint);
                canvas.drawLine(x + 28, y + 3, x + 21, y + 10, paint);
                break;

            case "data.record":
                path.moveTo(x + 6, y + 3); path.lineTo(x + 20, y + 3);
                path.lineTo(x + 25, y + 8); path.lineTo(x + 25, y + 27);
                path.lineTo(x + 6, y + 27); path.close(); canvas.drawPath(path, paint);
                canvas.drawLine(x + 10, y + 13, x + 21, y + 13, paint);
                canvas.drawLine(x + 10, y + 18, x + 18, y + 18, paint);
                canvas.drawCircle(x + 10, y + 23, 1.5f, paint);
                break;

            case "data.store":
                drawDatabaseIcon(canvas, x, y);
                canvas.drawLine(x + 8, y + 15, x + 22, y + 15, paint);
                break;

            case "time.now":
                drawClockIcon(canvas, x, y);
                break;

            case "time.format":
                drawRoundRectScratch(canvas, x + 3, y + 5, x + 27, y + 26, 4, 4);
                canvas.drawLine(x + 3, y + 11, x + 27, y + 11, paint);
                canvas.drawLine(x + 9, y + 2, x + 9, y + 8, paint);
                canvas.drawLine(x + 21, y + 2, x + 21, y + 8, paint);
                canvas.drawLine(x + 8, y + 16, x + 12, y + 16, paint);
                canvas.drawLine(x + 16, y + 16, x + 20, y + 16, paint);
                canvas.drawLine(x + 8, y + 21, x + 12, y + 21, paint);
                break;

            case "time.diff":
                canvas.drawCircle(x + 11, y + 15, 8, paint);
                canvas.drawCircle(x + 22, y + 15, 5, paint);
                canvas.drawLine(x + 11, y + 10, x + 11, y + 15, paint);
                canvas.drawLine(x + 11, y + 15, x + 14, y + 17, paint);
                canvas.drawLine(x + 18, y + 22, x + 27, y + 22, paint);
                break;

            case "value.generate":
                drawRoundRectScratch(canvas, x + 3, y + 3, x + 27, y + 27, 5, 5);
                canvas.drawCircle(x + 9, y + 9, 1.5f, paint);
                canvas.drawCircle(x + 21, y + 9, 1.5f, paint);
                canvas.drawCircle(x + 15, y + 15, 1.5f, paint);
                canvas.drawCircle(x + 9, y + 21, 1.5f, paint);
                canvas.drawCircle(x + 21, y + 21, 1.5f, paint);
                break;

            case "flow.delay":
                path.moveTo(x + 6, y + 4); path.lineTo(x + 24, y + 4);
                path.lineTo(x + 20, y + 12); path.lineTo(x + 10, y + 12);
                path.close(); canvas.drawPath(path, paint);
                path.reset(); path.moveTo(x + 10, y + 16); path.lineTo(x + 20, y + 16);
                path.lineTo(x + 24, y + 26); path.lineTo(x + 6, y + 26);
                path.close(); canvas.drawPath(path, paint);
                canvas.drawLine(x + 10, y + 13, x + 20, y + 13, paint);
                break;

            case "input.capture":
                // Incoming answer: a reply bubble with a visible input caret.
                drawRoundRectScratch(canvas, x + 3, y + 4, x + 27, y + 23, 5, 5);
                path.moveTo(x + 9, y + 23); path.lineTo(x + 6, y + 28);
                path.lineTo(x + 16, y + 23); canvas.drawPath(path, paint);
                canvas.drawLine(x + 9, y + 10, x + 9, y + 18, paint);
                canvas.drawLine(x + 9, y + 18, x + 22, y + 18, paint);
                canvas.drawLine(x + 22, y + 10, x + 22, y + 18, paint);
                canvas.drawLine(x + 16, y + 10, x + 16, y + 18, paint);
                break;

            case "flow.repeat":
                drawArcScratch(canvas, x + 4, y + 4, x + 26, y + 26, 35, 290, false);
                path.moveTo(x + 21, y + 3); path.lineTo(x + 28, y + 6);
                path.lineTo(x + 22, y + 11); canvas.drawPath(path, paint);
                break;

            case "flow.while":
                path.moveTo(x + 15, y + 2); path.lineTo(x + 28, y + 15);
                path.lineTo(x + 15, y + 28); path.lineTo(x + 2, y + 15);
                path.close(); canvas.drawPath(path, paint);
                drawArcScratch(canvas, x + 8, y + 8, x + 22, y + 22, 35, 270, false);
                break;

            case "flow.once":
                path.moveTo(x + 15, y + 2); path.lineTo(x + 26, y + 7);
                path.lineTo(x + 24, y + 20); path.lineTo(x + 15, y + 28);
                path.lineTo(x + 6, y + 20); path.lineTo(x + 4, y + 7);
                path.close(); canvas.drawPath(path, paint);
                path.reset(); path.moveTo(x + 9, y + 15); path.lineTo(x + 13, y + 19);
                path.lineTo(x + 21, y + 10); canvas.drawPath(path, paint);
                break;

            case "flow.end":
                drawRoundRectScratch(canvas, x + 5, y + 5, x + 25, y + 25, 4, 4);
                canvas.drawLine(x + 10, y + 15, x + 20, y + 15, paint);
                break;

            case "file.receive":
                drawFolderIcon(canvas, x, y);
                canvas.drawLine(x + 15, y + 4, x + 15, y + 17, paint);
                path.moveTo(x + 10, y + 13); path.lineTo(x + 15, y + 18);
                path.lineTo(x + 20, y + 13); canvas.drawPath(path, paint);
                break;

            case "file.project":
                drawFolderIcon(canvas, x, y);
                canvas.drawLine(x + 10, y + 15, x + 13, y + 18, paint);
                canvas.drawLine(x + 13, y + 18, x + 10, y + 21, paint);
                canvas.drawLine(x + 18, y + 21, x + 22, y + 21, paint);
                break;

            case "file.send":
                drawFolderIcon(canvas, x, y);
                canvas.drawLine(x + 15, y + 19, x + 15, y + 6, paint);
                path.moveTo(x + 10, y + 11); path.lineTo(x + 15, y + 6);
                path.lineTo(x + 20, y + 11); canvas.drawPath(path, paint);
                break;

            case "file.inspect":
                drawFileIcon(canvas, x, y);
                canvas.drawCircle(x + 18, y + 19, 5, paint);
                canvas.drawLine(x + 22, y + 23, x + 27, y + 28, paint);
                break;

            case "file.exists":
                drawFileIcon(canvas, x, y);
                path.moveTo(x + 10, y + 18); path.lineTo(x + 14, y + 22);
                path.lineTo(x + 22, y + 13); canvas.drawPath(path, paint);
                break;

            case "file.delete":
                drawFileIcon(canvas, x, y);
                canvas.drawLine(x + 12, y + 15, x + 22, y + 25, paint);
                canvas.drawLine(x + 22, y + 15, x + 12, y + 25, paint);
                break;

            case "file.list":
                drawFileIcon(canvas, x, y);
                canvas.drawCircle(x + 10, y + 12, 1, paint);
                canvas.drawCircle(x + 10, y + 17, 1, paint);
                canvas.drawCircle(x + 10, y + 22, 1, paint);
                canvas.drawLine(x + 14, y + 12, x + 22, y + 12, paint);
                canvas.drawLine(x + 14, y + 17, x + 22, y + 17, paint);
                canvas.drawLine(x + 14, y + 22, x + 22, y + 22, paint);
                break;

            case "support.ticket_create":
                drawTicketIcon(canvas, x, y);
                canvas.drawLine(x + 18, y + 15, x + 26, y + 15, paint);
                canvas.drawLine(x + 22, y + 11, x + 22, y + 19, paint);
                break;

            case "support.ticket_lookup":
                drawTicketIcon(canvas, x, y);
                canvas.drawCircle(x + 20, y + 18, 4, paint);
                canvas.drawLine(x + 23, y + 21, x + 27, y + 25, paint);
                break;

            case "support.ticket_update":
                drawTicketIcon(canvas, x, y);
                drawArcScratch(canvas, x + 15, y + 8, x + 27, y + 22, 35, 260, false);
                path.moveTo(x + 24, y + 7); path.lineTo(x + 28, y + 11);
                path.lineTo(x + 22, y + 12); canvas.drawPath(path, paint);
                break;

            case "support.handoff":
                drawArcScratch(canvas, x + 4, y + 3, x + 26, y + 26, 205, 130, false);
                drawRoundRectScratch(canvas, x + 2, y + 14, x + 7, y + 23, 2, 2);
                drawRoundRectScratch(canvas, x + 23, y + 14, x + 28, y + 23, 2, 2);
                canvas.drawLine(x + 8, y + 24, x + 18, y + 27, paint);
                break;

            case "group.moderate_message":
                drawShieldIcon(canvas, x, y);
                path.moveTo(x + 9, y + 15); path.lineTo(x + 13, y + 19);
                path.lineTo(x + 21, y + 10); canvas.drawPath(path, paint);
                break;

            case "group.slow_mode":
                drawGaugeIcon(canvas, x, y);
                break;

            case "group.check_admin":
                drawShieldIcon(canvas, x, y);
                path.moveTo(x + 15, y + 6); path.lineTo(x + 17, y + 11);
                path.lineTo(x + 23, y + 11); path.lineTo(x + 18, y + 15);
                path.lineTo(x + 20, y + 21); path.lineTo(x + 15, y + 17);
                path.lineTo(x + 10, y + 21); path.lineTo(x + 12, y + 15);
                path.lineTo(x + 7, y + 11); path.lineTo(x + 13, y + 11);
                path.close(); canvas.drawPath(path, paint);
                break;

            case "group.delete_message":
                drawRoundRectScratch(canvas, x + 3, y + 4, x + 27, y + 22, 5, 5);
                path.moveTo(x + 8, y + 22); path.lineTo(x + 6, y + 28);
                path.lineTo(x + 15, y + 22); canvas.drawPath(path, paint);
                canvas.drawLine(x + 17, y + 9, x + 23, y + 15, paint);
                canvas.drawLine(x + 23, y + 9, x + 17, y + 15, paint);
                break;

            case "group.ban_member":
                drawPersonIcon(canvas, x, y);
                canvas.drawLine(x + 3, y + 26, x + 27, y + 3, paint);
                break;

            case "group.unban_member":
                drawPersonIcon(canvas, x, y);
                path.moveTo(x + 17, y + 20); path.lineTo(x + 21, y + 24);
                path.lineTo(x + 28, y + 16); canvas.drawPath(path, paint);
                break;

            case "group.get_member":
                drawPersonIcon(canvas, x, y);
                break;

            case "group.member_count":
                canvas.drawCircle(x + 10, y + 9, 4, paint);
                canvas.drawCircle(x + 21, y + 9, 4, paint);
                drawArcScratch(canvas, x + 2, y + 12, x + 18, y + 28, 185, 170, false);
                drawArcScratch(canvas, x + 13, y + 12, x + 29, y + 28, 185, 170, false);
                break;

            case "group.get_administrators":
                canvas.drawCircle(x + 9, y + 13, 4, paint);
                canvas.drawCircle(x + 21, y + 13, 4, paint);
                drawArcScratch(canvas, x + 2, y + 15, x + 18, y + 29, 185, 170, false);
                drawArcScratch(canvas, x + 12, y + 15, x + 28, y + 29, 185, 170, false);
                path.moveTo(x + 8, y + 5); path.lineTo(x + 10, y + 1);
                path.lineTo(x + 13, y + 5); path.lineTo(x + 15, y + 1);
                path.lineTo(x + 18, y + 5); canvas.drawPath(path, paint);
                break;

            default:
                // Unknown extension blocks get a clear plug/connector glyph.
                canvas.drawCircle(x + 15, y + 15, 7, paint);
                canvas.drawLine(x + 15, y + 1, x + 15, y + 8, paint);
                canvas.drawLine(x + 15, y + 22, x + 15, y + 29, paint);
                canvas.drawLine(x + 1, y + 15, x + 8, y + 15, paint);
                canvas.drawLine(x + 22, y + 15, x + 29, y + 15, paint);
                break;
        }

        paint.clearShadowLayer();
        paint.setStyle(Paint.Style.FILL);
        paint.setFakeBoldText(false);
    }

    private void drawDatabaseIcon(Canvas canvas, float x, float y) {
        drawOvalScratch(canvas, x + 4, y + 3, x + 24, y + 10);
        canvas.drawLine(x + 4, y + 7, x + 4, y + 23, paint);
        canvas.drawLine(x + 24, y + 7, x + 24, y + 23, paint);
        drawArcScratch(canvas, x + 4, y + 16, x + 24, y + 24, 0, 180, false);
        drawArcScratch(canvas, x + 4, y + 10, x + 24, y + 17, 0, 180, false);
    }

    private void drawClockIcon(Canvas canvas, float x, float y) {
        canvas.drawCircle(x + 15, y + 15, 10, paint);
        canvas.drawLine(x + 15, y + 8, x + 15, y + 15, paint);
        canvas.drawLine(x + 15, y + 15, x + 21, y + 18, paint);
        canvas.drawCircle(x + 15, y + 15, 1.2f, paint);
    }

    private void drawFolderIcon(Canvas canvas, float x, float y) {
        Path path = iconPath;
        path.reset();
        path.moveTo(x + 3, y + 8); path.lineTo(x + 12, y + 8);
        path.lineTo(x + 15, y + 11); path.lineTo(x + 27, y + 11);
        path.lineTo(x + 25, y + 25); path.lineTo(x + 5, y + 25);
        path.close(); canvas.drawPath(path, paint);
    }

    private void drawFileIcon(Canvas canvas, float x, float y) {
        Path path = iconPath;
        path.reset();
        path.moveTo(x + 7, y + 3); path.lineTo(x + 19, y + 3);
        path.lineTo(x + 25, y + 9); path.lineTo(x + 25, y + 27);
        path.lineTo(x + 7, y + 27); path.close(); canvas.drawPath(path, paint);
        canvas.drawLine(x + 19, y + 3, x + 19, y + 9, paint);
        canvas.drawLine(x + 19, y + 9, x + 25, y + 9, paint);
    }

    private void drawTicketIcon(Canvas canvas, float x, float y) {
        drawRoundRectScratch(canvas, x + 3, y + 6, x + 27, y + 24, 4, 4);
        canvas.drawLine(x + 10, y + 7, x + 10, y + 23, paint);
        canvas.drawCircle(x + 10, y + 15, 1.1f, paint);
    }

    private void drawShieldIcon(Canvas canvas, float x, float y) {
        Path path = iconPath;
        path.reset();
        path.moveTo(x + 15, y + 2); path.lineTo(x + 26, y + 7);
        path.lineTo(x + 24, y + 20); path.lineTo(x + 15, y + 28);
        path.lineTo(x + 6, y + 20); path.lineTo(x + 4, y + 7);
        path.close(); canvas.drawPath(path, paint);
    }

    private void drawGaugeIcon(Canvas canvas, float x, float y) {
        drawArcScratch(canvas, x + 3, y + 5, x + 27, y + 28, 185, 170, false);
        canvas.drawLine(x + 15, y + 17, x + 22, y + 10, paint);
        canvas.drawCircle(x + 15, y + 17, 2, paint);
        canvas.drawLine(x + 7, y + 24, x + 23, y + 24, paint);
    }

    private void drawPersonIcon(Canvas canvas, float x, float y) {
        canvas.drawCircle(x + 15, y + 9, 5, paint);
        drawArcScratch(canvas, x + 4, y + 13, x + 26, y + 29, 185, 170, false);
    }

        private void drawFarsiText(Canvas canvas, String value, float x, float y,
                               float width, float size, int color, boolean bold, int maxLines) {
        if (value == null || value.length() == 0) return;
        int layoutWidth = Math.max(1, (int) width);
        String key = value + "\\u0001" + layoutWidth + "\\u0001" + size + "\\u0001"
                + color + "\\u0001" + bold + "\\u0001" + maxLines;
        StaticLayout layout = textLayoutCache.get(key);
        if (layout == null) {
            TextPaint textPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
            textPaint.setColor(color);
            textPaint.setTextSize(size);
            textPaint.setFakeBoldText(bold);
            layout = StaticLayout.Builder.obtain(value, 0, value.length(), textPaint, layoutWidth)
                    .setAlignment(Layout.Alignment.ALIGN_OPPOSITE)
                    .setTextDirection(TextDirectionHeuristics.RTL)
                    .setMaxLines(maxLines)
                    .setEllipsize(TextUtils.TruncateAt.END)
                    .setIncludePad(false)
                    .build();
            textLayoutCache.put(key, layout);
        }
        canvas.save();
        canvas.translate(x, y);
        layout.draw(canvas);
        canvas.restore();
    }
    private void drawWrappedText(Canvas canvas, String text, float x, float y,
                                 float maxWidth, float lineHeight, int maxLines) {
        if (text == null) text = "";
        String[] words = text.split("\\s+");
        String line = "";
        int lines = 0;
        for (String word : words) {
            String candidate = line.isEmpty() ? word : line + " " + word;
            if (paint.measureText(candidate) > maxWidth && !line.isEmpty()) {
                canvas.drawText(line, x, y + lines * lineHeight, paint);
                lines++;
                line = word;
                if (lines >= maxLines - 1) break;
            } else line = candidate;
        }
        if (lines < maxLines && !line.isEmpty()) {
            if (paint.measureText(line) > maxWidth) {
                while (line.length() > 2 && paint.measureText(line + "…") > maxWidth) {
                    line = line.substring(0, line.length() - 1);
                }
                line += "…";
            }
            canvas.drawText(line, x, y + lines * lineHeight, paint);
        }
    }

    private void drawRoundRectScratch(Canvas canvas, float left, float top,
                                      float right, float bottom, float rx, float ry) {
        scratchRect.set(left, top, right, bottom);
        canvas.drawRoundRect(scratchRect, rx, ry, paint);
    }

    private void drawOvalScratch(Canvas canvas, float left, float top,
                                 float right, float bottom) {
        scratchRect.set(left, top, right, bottom);
        canvas.drawOval(scratchRect, paint);
    }

    private void drawArcScratch(Canvas canvas, float left, float top,
                                float right, float bottom, float start, float sweep,
                                boolean useCenter) {
        scratchRect.set(left, top, right, bottom);
        canvas.drawArc(scratchRect, start, sweep, useCenter, paint);
    }

    private void drawPort(Canvas canvas, float x, float y, int color) {
        paint.setStyle(Paint.Style.FILL);
        paint.setColor((color & 0x00FFFFFF) | 0x22000000);
        canvas.drawCircle(x, y, PORT_R + 7, paint);
        paint.setColor(darkMode ? 0xFF0A1421 : 0xFFF7FBFF);
        canvas.drawCircle(x, y, PORT_R + 3, paint);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(1.7f);
        paint.setColor(color);
        canvas.drawCircle(x, y, PORT_R, paint);
        paint.setStyle(Paint.Style.FILL);
        canvas.drawCircle(x, y, 2.8f, paint);
    }

    private void drawSelectionRectangle(Canvas canvas) {
        if (selectionRect == null) return;
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(workspaceAccentWithAlpha(darkMode ? 0x26 : 0x22));
        canvas.drawRoundRect(selectionRect, 6f, 6f, paint);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(1.8f);
        paint.setPathEffect(SELECTION_DASH);
        paint.setColor(workspaceAccent);
        canvas.drawRoundRect(selectionRect, 6f, 6f, paint);
        paint.setPathEffect(null);
        paint.setStyle(Paint.Style.FILL);
    }

    private void drawConnectionPreview(Canvas canvas) {
        if (connectingFrom == null) return;
        GraphDocument.Node source = findNodeFast(connectingFrom);
        if (source == null) return;
        float sx = outputX(source, connectingOutput);
        float sy = source.y + NODE_H;
        float ex = (pointerX - panX) / (density * zoom);
        float ey = (pointerY - panY) / (density * zoom);
        connectionPreviewPath.reset();
        connectionPreviewPath.moveTo(sx, sy);
        connectionPreviewPath.cubicTo(sx, (sy + ey) / 2f, ex, (sy + ey) / 2f, ex, ey);
        paint.setColor(workspaceAccent);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(3.2f);
        canvas.drawPath(connectionPreviewPath, paint);
        paint.setStyle(Paint.Style.FILL);
    }

    private int shade(int color, float factor) {
        int a = (color >>> 24) & 0xFF;
        int r = Math.min(255, Math.max(0, Math.round(((color >>> 16) & 0xFF) * factor)));
        int g = Math.min(255, Math.max(0, Math.round(((color >>> 8) & 0xFF) * factor)));
        int b = Math.min(255, Math.max(0, Math.round((color & 0xFF) * factor)));
        return (a << 24) | (r << 16) | (g << 8) | b;
    }

    private int withAlpha(int color, int alpha) {
        return (color & 0x00FFFFFF) | ((alpha & 0xFF) << 24);
    }

    private int blendColor(int from, int to, float amount) {
        float t = Math.max(0f, Math.min(1f, amount));
        int a = Math.round(((from >>> 24) & 255) * (1f - t) + ((to >>> 24) & 255) * t);
        int r = Math.round(((from >>> 16) & 255) * (1f - t) + ((to >>> 16) & 255) * t);
        int g = Math.round(((from >>> 8) & 255) * (1f - t) + ((to >>> 8) & 255) * t);
        int b = Math.round((from & 255) * (1f - t) + (to & 255) * t);
        return (a << 24) | (r << 16) | (g << 8) | b;
    }

    private int colorFor(String kind) {
        int semantic;
        switch (kind) {
            case "trigger.message": semantic = 0xFF63E7FF; break;
            case "logic.condition": semantic = 0xFFC28CFF; break;
            case "template.customization": semantic = 0xFF52D6C7; break;
            case "template.form_field": semantic = 0xFF63B8FF; break;
            case "template.output": semantic = 0xFF55E6B5; break;
            case "message.send_text": semantic = 0xFF55E6B5; break;
            case "message.send_keypad": semantic = 0xFF64B9FF; break;
            case "message.remove_keypad": semantic = 0xFF8DA8BA; break;
            case "data.set_variable": semantic = 0xFFFFB85C; break;
            case "data.modify_variable": semantic = 0xFFBC91FF; break;
            case "data.set_conversation": semantic = 0xFF72CDA7; break;
            case "data.delete_conversation": semantic = 0xFFFF829C; break;
            case "data.record":
            case "data.store": semantic = 0xFFFFB85C; break;
            case "time.now":
            case "time.format":
            case "time.diff": semantic = 0xFF67D9EC; break;
            case "value.generate": semantic = 0xFFBC91FF; break;
            case "flow.delay": semantic = 0xFFA9B8CD; break;
            case "input.capture": semantic = 0xFF67D9EC; break;
            case "flow.repeat":
            case "flow.while": semantic = 0xFF9B8CFF; break;
            case "flow.once": semantic = 0xFF67D9EC; break;
            case "flow.end": semantic = 0xFFFF829C; break;
            case "file.receive":
            case "file.project":
            case "file.send":
            case "file.inspect":
            case "file.exists":
            case "file.list": semantic = 0xFF70C7FF; break;
            case "file.delete": semantic = 0xFFFF829C; break;
            case "support.ticket_create": semantic = 0xFFFFB86B; break;
            case "support.ticket_lookup": semantic = 0xFF99A8FF; break;
            case "support.ticket_update": semantic = 0xFFFF9A78; break;
            case "support.handoff": semantic = 0xFFFF87BD; break;
            case "group.moderate_message": semantic = 0xFFFFB86B; break;
            case "group.slow_mode": semantic = 0xFFFFB86B; break;
            case "group.check_admin": semantic = 0xFFB18CFF; break;
            case "group.delete_message": semantic = 0xFFFF829C; break;
            case "group.ban_member": semantic = 0xFFFF9A78; break;
            case "group.unban_member": semantic = 0xFF72CDA7; break;
            case "group.get_member":
            case "group.member_count":
            case "group.get_administrators": semantic = 0xFF70C7FF; break;
            default: semantic = workspaceAccent; break;
        }
        // Keep semantic distinctions, but pull every node toward its workspace palette.
        return blendColor(semantic, workspaceAccent, 0.34f);
    }

    private String titleFor(GraphDocument.Node node) {
        if ("logic.condition".equals(node.kind)
                && "permission".equals(node.config.optString("condition_type", "variable")))
            return "بررسی دسترسی";
        return titleFor(node.kind);
    }

    private String titleFor(String kind) {
        switch (kind) {
            case "trigger.message": return "شروع ربات";
            case "message.send_text": return "ارسال پیام";
            case "message.send_keypad": return "نمایش صفحه‌کلید روبیکا";
            case "message.remove_keypad": return "حذف صفحه‌کلید";
            case "logic.condition": return "بررسی شرط";
            case "template.customization": return "محفظهٔ شخصی‌سازی";
            case "template.form_field": return "فیلد فرم مالک";
            case "template.output": return "خروجی شخصی‌سازی";
            case "data.set_variable": return "تنظیم متغیر";
            case "data.modify_variable": return "عملیات متغیر";
            case "data.set_conversation": return "ذخیره در حافظه";
            case "data.delete_conversation": return "حذف از حافظه";
            case "data.record": return "بلوک قدیمی";
            case "data.store": return "ذخیره‌سازی اطلاعات";
            case "time.now": return "تاریخ و زمان فعلی";
            case "time.format": return "قالب‌بندی تاریخ و زمان";
            case "time.diff": return "اختلاف زمانی";
            case "value.generate": return "تولید شناسه یا مقدار";
            case "flow.delay": return "مکث";
            case "input.capture": return "دریافت پاسخ کاربر";
            case "flow.repeat": return "تکرار محدود";
            case "flow.while": return "حلقه شرطی";
            case "flow.once": return "اجرای یک‌باره";
            case "file.receive": return "دریافت و ذخیره فایل";
            case "file.project": return "انتخاب فایل پروژه";
            case "file.send": return "ارسال فایل";
            case "file.inspect": return "اطلاعات فایل";
            case "file.exists": return "بررسی فایل";
            case "file.delete": return "حذف فایل";
            case "file.list": return "فهرست فایل‌ها";
            case "support.ticket_create": return "ثبت درخواست پشتیبانی";
            case "support.ticket_lookup": return "پیگیری درخواست";
            case "support.ticket_update": return "تغییر وضعیت درخواست";
            case "support.handoff": return "ارجاع به پشتیبان انسانی";
            case "group.moderate_message": return "مدیریت خودکار پیام";
            case "group.slow_mode": return "محدودیت سرعت پیام";
            case "group.check_admin": return "بررسی مدیر گروه";
            case "group.delete_message": return "حذف پیام گروه";
            case "group.ban_member": return "مسدودسازی عضو";
            case "group.unban_member": return "آزادسازی عضو";
            case "group.get_member": return "اطلاعات عضو گروه";
            case "group.member_count": return "تعداد اعضای گروه";
            case "group.get_administrators": return "فهرست مدیران گروه";
            default: return "پایان مسیر";
        }
    }

    private String variableLabel(String variable) {
        switch (variable) {
            case "message_text": return "متن پیام";
            case "chat_id": return "شناسه گفتگو";
            case "sender_id": return "فرستنده";
            case "message_id": return "شناسه پیام";
            case "button_id": return "شناسه دکمه";
            default: return variable;
        }
    }

    private String operatorLabel(String op) {
        switch (op) {
            case "eq": return "برابر است با";
            case "ne": return "برابر نیست با";
            case "contains": return "شامل می‌شود";
            case "not_contains": return "شامل نمی‌شود";
            case "starts_with": return "شروع می‌شود با";
            case "ends_with": return "پایان می‌یابد با";
            case "is_empty": return "خالی است";
            case "not_empty": return "خالی نیست";
            case "gt": return "بزرگ‌تر از";
            case "gte": return "بزرگ‌تر یا برابر";
            case "lt": return "کوچک‌تر از";
            case "lte": return "کوچک‌تر یا برابر";
            default: return "بررسی مقدار";
        }
    }


    private String variableScopeLabel(String scope) {
        switch (scope) {
            case "conversation": return "گفتگو";
            case "user": return "کاربر";
            case "bot": return "ربات";
            default: return "اجرای جاری";
        }
    }

    private String detailFor(GraphDocument.Node node) {
        if ("trigger.message".equals(node.kind)) return "با دریافت پیام تازه فعال می‌شود.";
        if ("template.customization".equals(node.kind))
            return "ویرایشگر مستقل · فرم، شرط‌ها و خروجی‌های اختصاصی";
        if ("template.form_field".equals(node.kind))
            return node.config.optString("label", node.config.optString("key"));
        if ("template.output".equals(node.kind))
            return node.config.optString("key", "") + " ← " + node.config.optString("value", "");
        if ("message.send_text".equals(node.kind)) return node.config.optString("text", "");
        if ("message.send_keypad".equals(node.kind)) {
            org.json.JSONArray rows = node.config.optJSONArray("rows");
            int count = 0;
            if (rows != null) for (int i = 0; i < rows.length(); i++) {
                org.json.JSONArray row = rows.optJSONArray(i);
                if (row != null) count += row.length();
            }
            return count + " دکمه · " + (rows == null ? 0 : rows.length()) + " ردیف";
        }
        if ("message.remove_keypad".equals(node.kind)) return "جمع‌کردن صفحه‌کلید فعال";
        if ("logic.condition".equals(node.kind)) {
            if ("permission".equals(node.config.optString("condition_type", "variable")))
                return "مجوز: " + node.config.optString("permission", "");
            String op = node.config.optString("operator");
            String result = variableLabel(node.config.optString("variable")) + " " + operatorLabel(op);
            if (!"is_empty".equals(op) && !"not_empty".equals(op)
                    && !"is_true".equals(op) && !"is_false".equals(op))
                result += " «" + node.config.optString("value") + "»";
            if (node.config.optBoolean("editor_negate", false)) result = "نتیجه برعکس شده · " + result;
            return result;
        }
        if ("data.set_variable".equals(node.kind)) {
            String value = node.config.optString("value");
            if ("boolean".equals(node.config.optString("value_type", "text")))
                value = ("true".equalsIgnoreCase(value) || "1".equals(value)) ? "درست" : "نادرست";
            return node.config.optString("name") + " · مقداردهی " + value
                    + " · " + variableScopeLabel(node.config.optString("scope", "temporary"));
        }
        if ("data.modify_variable".equals(node.kind)) {
            String op = node.config.optString("operation");
            String label = "delete".equals(op) ? "حذف" :
                    ("increment".equals(op) ? "افزایش" :
                    ("decrement".equals(op) ? "کاهش" :
                    ("set".equals(op) ? "تنظیم" :
                    ("add".equals(op) ? "جمع" :
                    ("subtract".equals(op) ? "تفریق" :
                    ("multiply".equals(op) ? "ضرب" : "تقسیم"))))));
            return node.config.optString("name") + " · " + label
                    + ("delete".equals(op) ? "" : " " + node.config.optString("value"))
                    + " · " + variableScopeLabel(node.config.optString("scope", "temporary"));
        }
        if ("data.set_conversation".equals(node.kind))
            return node.config.optString("key") + " · نگهداری در گفتگو";
        if ("data.delete_conversation".equals(node.kind))
            return node.config.optString("key") + " · حذف از حافظه";
        if ("data.record".equals(node.kind))
            return "فقط برای سازگاری با پروژه‌های قدیمی نگه داشته شده است.";
        if ("data.store".equals(node.kind)) {
            String operation = node.config.optString("operation");
            String operationLabel = "create".equals(operation) ? "ساخت" :
                    ("get".equals(operation) ? "خواندن" : ("update".equals(operation) ? "ویرایش" :
                    ("delete".equals(operation) ? "حذف" : "فهرست")));
            return operationLabel + " · مجموعه " + node.config.optString("collection")
                    + " · " + variableScopeLabel(node.config.optString("scope", "conversation"));
        }
        if ("time.now".equals(node.kind)) {
            String calendar = "jalali".equals(node.config.optString("calendar", "gregorian")) ? "شمسی" : "میلادی";
            return calendar + " · " + node.config.optString("timezone", "Asia/Tehran")
                    + " → " + node.config.optString("result_variable");
        }
        if ("time.format".equals(node.kind))
            return node.config.optString("format") + " → " + node.config.optString("result_variable");
        if ("time.diff".equals(node.kind))
            return node.config.optString("unit") + " · " + node.config.optString("result_variable");
        if ("value.generate".equals(node.kind)) {
            String mode = node.config.optString("mode");
            String modeLabel = "uuid".equals(mode) ? "شناسه یکتا" :
                    ("random_integer".equals(mode) ? "عدد صحیح تصادفی" : "عدد اعشاری تصادفی");
            return modeLabel + " → " + node.config.optString("result_variable");
        }
        if ("flow.delay".equals(node.kind)) return node.config.optString("seconds") + " ثانیه مکث";
        if ("flow.repeat".equals(node.kind))
            return node.config.optInt("iterations", 1) + " بار · بدنه را به ورودی حلقه برگردان";
        if ("flow.while".equals(node.kind)) {
            String operator = node.config.optString("operator");
            String condition = variableLabel(node.config.optString("variable")) + " " + operatorLabel(operator);
            if (!"is_empty".equals(operator) && !"not_empty".equals(operator)
                    && !"is_true".equals(operator) && !"is_false".equals(operator))
                condition += " «" + node.config.optString("value") + "»";
            return condition + " · سقف " + node.config.optInt("max_iterations", 1) + " تکرار";
        }
        if ("flow.once".equals(node.kind)) {
            int seconds = node.config.optInt("interval_seconds", 0);
            String interval = seconds == 0 ? "فقط یک‌بار" :
                    (seconds == 3600 ? "هر ساعت" :
                    (seconds == 86400 ? "هر روز" :
                    (seconds == 604800 ? "هر هفته" : "هر " + seconds + " ثانیه")));
            return variableScopeLabel(node.config.optString("scope", "user")) + " · " + interval;
        }
        if ("input.capture".equals(node.kind))
            return node.config.optString("prompt", "دریافت ورودی کاربر");
        if ("file.receive".equals(node.kind))
            return node.config.optString("variable") + " · " + variableScopeLabel(node.config.optString("scope"))
                    + " · حداکثر " + (node.config.optInt("max_bytes", 0) / 1048576f) + " مگابایت";
        if ("file.project".equals(node.kind)) {
            String filename = "فایل پروژه";
            String assetId = node.config.optString("asset_id");
            for (int i = 0; i < graph.projectFiles.length(); i++) {
                org.json.JSONObject asset = graph.projectFiles.optJSONObject(i);
                if (asset != null && assetId.equals(asset.optString("assetId"))) {
                    filename = asset.optString("filename", filename);
                    break;
                }
            }
            return filename + " → " + node.config.optString("variable");
        }
        if ("file.send".equals(node.kind)) return "ارسال فایل از متغیر «" + node.config.optString("file_variable") + "»";
        if ("file.inspect".equals(node.kind))
            return "مشخصات «" + node.config.optString("file_variable") + "» → " + node.config.optString("result_variable");
        if ("file.exists".equals(node.kind)) return "بررسی وجود «" + node.config.optString("file_variable") + "»";
        if ("file.delete".equals(node.kind)) return "حذف فایل «" + node.config.optString("file_variable") + "»";
        if ("file.list".equals(node.kind))
            return "فهرست " + variableScopeLabel(node.config.optString("scope")) + " → " + node.config.optString("result_variable");
        if ("support.ticket_create".equals(node.kind))
            return "عنوان: " + node.config.optString("subject", node.config.optString("subject_variable"))
                    + " · شرح: " + node.config.optString("description_variable");
        if ("support.ticket_lookup".equals(node.kind))
            return "شناسه: " + node.config.optString("ticket_id_variable");
        if ("support.ticket_update".equals(node.kind)) {
            String status = node.config.optString("status");
            String statusLabel = "open".equals(status) ? "باز" :
                    ("waiting_operator".equals(status) ? "در انتظار اپراتور" :
                    ("in_progress".equals(status) ? "در حال بررسی" :
                    ("resolved".equals(status) ? "حل‌شده" : "بسته")));
            return "وضعیت جدید: " + statusLabel;
        }
        if ("support.handoff".equals(node.kind)) {
            String chatId = node.config.optString("operator_chat_id");
            String senderId = node.config.optString("operator_sender_id");
            return chatId.isEmpty() || senderId.isEmpty()
                    ? "مقصد یا اپراتور هنوز تنظیم نشده است."
                    : "گفتگو: " + chatId + " · اپراتور مجاز: " + senderId;
        }
        if ("flow.end".equals(node.kind)) return "این شاخه در اینجا تمام می‌شود.";
        return "";
    }

    private GraphDocument.Node hitNode(float x, float y) {
        for (int i = graph.nodes.size() - 1; i >= 0; i--) {
            GraphDocument.Node node = graph.nodes.get(i);
            if (x >= node.x && x <= node.x + NODE_W
                    && y >= node.y && y <= node.y + NODE_H) return node;
        }
        return null;
    }

    /**
     * Connection targets use the whole block as a drop zone. The input socket
     * remains visible as a visual guide, but developers no longer need to land
     * on a tiny circle to complete a connection.
     */
    private GraphDocument.Node hitConnectionTarget(float x, float y, String sourceId) {
        for (int i = graph.nodes.size() - 1; i >= 0; i--) {
            GraphDocument.Node node = graph.nodes.get(i);
            if (node.id.equals(sourceId) || "trigger.message".equals(node.kind)) continue;
            if (x >= node.x && x <= node.x + NODE_W
                    && y >= node.y && y <= node.y + NODE_H) return node;
        }
        return null;
    }

    private GraphDocument.Node hitOutput(float x, float y, String[] output) {
        GraphDocument.Node bestNode = null;
        String bestOutput = null;
        float bestDistance = Float.MAX_VALUE;
        float baseTouchRadius = Math.max(4f, 18f / Math.max(0.18f, zoom));

        for (int i = graph.nodes.size() - 1; i >= 0; i--) {
            GraphDocument.Node node = graph.nodes.get(i);
            if ("flow.end".equals(node.kind)) continue;
            String[] options = outputKeys(node);
            // Branch targets may overlap at low zoom; the nearest handle wins
            // instead of always selecting the first branch in the list.
            float touchRadius = baseTouchRadius;

            for (String key : options) {
                float distance = (float) Math.hypot(
                        x - outputX(node, key), y - (node.y + NODE_H));
                if (distance <= touchRadius && distance < bestDistance) {
                    bestDistance = distance;
                    bestNode = node;
                    bestOutput = key;
                }
            }
        }
        if (bestNode != null) output[0] = bestOutput;
        return bestNode;
    }

    private GraphDocument.Edge hitEdge(float x, float y) {
        GraphDocument.Edge best = null;
        float bestDistance = Float.MAX_VALUE;
        // Keep edge selection comfortably touchable at every zoom level (screen dp).
        float tolerance = 20f / Math.max(0.18f, zoom);

        for (int i = graph.edges.size() - 1; i >= 0; i--) {
            GraphDocument.Edge edge = graph.edges.get(i);
            GraphDocument.Node from = findNodeFast(edge.from);
            GraphDocument.Node to = findNodeFast(edge.to);
            if (from == null || to == null) continue;

            float x0 = outputX(from, edge.output);
            float y0 = from.y + NODE_H;
            float x3 = to.x + NODE_W / 2f;
            float y3 = to.y;
            float curve = Math.max(46f, Math.abs(y3 - y0) * 0.48f);
            float x1 = x0;
            float y1 = y0 + curve;
            float x2 = x3;
            float y2 = y3 - curve;

            // A cubic Bézier curve remains inside its control-point bounds.
            // Skip the 24-segment distance test when the touch is clearly outside.
            float minX = Math.min(Math.min(x0, x1), Math.min(x2, x3)) - tolerance;
            float maxX = Math.max(Math.max(x0, x1), Math.max(x2, x3)) + tolerance;
            float minY = Math.min(Math.min(y0, y1), Math.min(y2, y3)) - tolerance;
            float maxY = Math.max(Math.max(y0, y1), Math.max(y2, y3)) + tolerance;
            if (x < minX || x > maxX || y < minY || y > maxY) continue;

            float previousX = x0;
            float previousY = y0;
            for (int sample = 1; sample <= 24; sample++) {
                float t = sample / 24f;
                float inverse = 1f - t;
                float currentX = inverse * inverse * inverse * x0
                        + 3f * inverse * inverse * t * x1
                        + 3f * inverse * t * t * x2
                        + t * t * t * x3;
                float currentY = inverse * inverse * inverse * y0
                        + 3f * inverse * inverse * t * y1
                        + 3f * inverse * t * t * y2
                        + t * t * t * y3;
                float distance = distanceToSegment(
                        x, y, previousX, previousY, currentX, currentY);
                if (distance < bestDistance) {
                    bestDistance = distance;
                    best = edge;
                }
                previousX = currentX;
                previousY = currentY;
            }
        }
        return bestDistance <= tolerance ? best : null;
    }

    private float distanceToSegment(float px, float py,
                                    float ax, float ay, float bx, float by) {
        float dx = bx - ax;
        float dy = by - ay;
        float lengthSquared = dx * dx + dy * dy;
        if (lengthSquared <= 0.0001f) return (float) Math.hypot(px - ax, py - ay);
        float t = ((px - ax) * dx + (py - ay) * dy) / lengthSquared;
        t = Math.max(0f, Math.min(1f, t));
        float nearestX = ax + t * dx;
        float nearestY = ay + t * dy;
        return (float) Math.hypot(px - nearestX, py - nearestY);
    }

    private boolean isDoubleTapOnBlank(MotionEvent event) {
        long eventTime = event.getEventTime();
        float screenX = event.getX();
        float screenY = event.getY();
        boolean doubleTap = lastBlankTapTime > 0 && eventTime - lastBlankTapTime < ViewConfiguration.getDoubleTapTimeout()
                && Math.hypot(screenX - lastBlankTapX, screenY - lastBlankTapY) < doubleTapSlop;
        lastBlankTapTime = doubleTap ? 0 : eventTime;
        lastBlankTapX = screenX;
        lastBlankTapY = screenY;
        return doubleTap;
    }

    private boolean isDoubleTap(GraphDocument.Node node, long eventTime, float x, float y) {
        boolean doubleTap = node != null && node.id.equals(lastTapNodeId)
                && lastTapTime > 0 && eventTime - lastTapTime < ViewConfiguration.getDoubleTapTimeout()
                && Math.hypot(x - lastTapX, y - lastTapY) < doubleTapSlop;
        lastTapTime = doubleTap ? 0 : eventTime;
        lastTapNodeId = doubleTap || node == null ? null : node.id;
        lastTapX = x;
        lastTapY = y;
        return doubleTap;
    }

    private void snapActiveDragToGrid() {
        if (selected == null) return;
        float snappedX = Math.round(selected.x / GRID) * GRID;
        float snappedY = Math.round(selected.y / GRID) * GRID;
        float shiftX = snappedX - selected.x;
        float shiftY = snappedY - selected.y;
        if (!dragStartPositions.isEmpty()) {
            // Snap the active node, then translate the whole group by the same
            // delta so relative spacing between selected nodes is preserved.
            for (String id : dragStartPositions.keySet()) {
                GraphDocument.Node member = findNodeFast(id);
                if (member == null) continue;
                member.x += shiftX;
                member.y += shiftY;
            }
        } else {
            selected.x = snappedX;
            selected.y = snappedY;
        }
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN && cameraAnimator != null) {
            cameraAnimator.cancel();
            cameraAnimator = null;
        }
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN)
            refreshNodeLookup();
        scaleDetector.onTouchEvent(event);
        gestureDetector.onTouchEvent(event);

        if (event.getActionMasked() == MotionEvent.ACTION_POINTER_DOWN) {
            if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(true);
            // A second finger can arrive while a node/group is being dragged.
            // Commit the visible move before handing the gesture to pinch/zoom.
            boolean commitNodeMove = draggingNode && moved && selected != null;
            if (commitNodeMove && snapToGridEnabled) snapActiveDragToGrid();
            draggingNode = false;
            dragStartPositions.clear();
            if (commitNodeMove && graphChangedListener != null)
                graphChangedListener.onGraphChanged();

            multiTouch = true;
            suppressClickAfterMultitouch = true;
            selectingRegion = false;
            longPressSelecting = false;
            selectionRect = null;
            panning = false;
            connectingFrom = null;
            connectingOutput = null;
            pendingEdgeSelection = null;
            clearSelectedEdge();
            lastBlankTapTime = 0;
            lastTapTime = 0;
            lastTapNodeId = null;
            moved = true;
            invalidate();
            return true;
        }

        if (multiTouch || event.getPointerCount() > 1) {
            if (action == MotionEvent.ACTION_POINTER_UP) {
                int remainingPointers = event.getPointerCount() - 1;
                if (remainingPointers == 1) {
                    int remainingIndex = event.getActionIndex() == 0 ? 1 : 0;
                    downX = event.getX(remainingIndex);
                    downY = event.getY(remainingIndex);
                    touchStartX = downX;
                    touchStartY = downY;
                    multiTouch = false;
                    panning = true;
                    // Continue with one-finger canvas panning, never reinterpret it as a tap.
                    moved = true;
                }
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                multiTouch = false;
                hasScaleFocus = false;
                panning = false;
                suppressClickAfterMultitouch = false;
                if (action == MotionEvent.ACTION_CANCEL) {
                    connectingFrom = null;
                    connectingOutput = null;
                    pendingEdgeSelection = null;
                    selectionRect = null;
                    selectingRegion = false;
                    longPressSelecting = false;
                    draggingNode = false;
                    dragStartPositions.clear();
                    clearSelectedEdge();
                }
                if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(false);
            }
            invalidate();
            return true;
        }

        float x = (event.getX() - panX) / (density * zoom);
        float y = (event.getY() - panY) / (density * zoom);

        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN: {
                if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(true);
                downX = event.getX();
                downY = event.getY();
                touchStartX = downX;
                touchStartY = downY;
                moved = false;
                suppressClickAfterMultitouch = false;
                longPressSelecting = false;
                String[] output = new String[1];
                GraphDocument.Node source = hitOutput(x, y, output);
                if (source != null) {
                    lastBlankTapTime = 0;
                    lastTapTime = 0;
                    lastTapNodeId = null;
                    selectedNodeIds.clear();
                    dragStartPositions.clear();
                    notifyMultiSelectionChanged();
                    pendingEdgeSelection = null;
                    clearSelectedEdge();
                    connectingFrom = source.id;
                    connectingOutput = output[0];
                    pointerX = event.getX();
                    pointerY = event.getY();
                    setSelectedNode(source);
                    draggingNode = false;
                    panning = false;
                } else {
                    GraphDocument.Edge edge = hitEdge(x, y);
                    if (edge != null) {
                        lastBlankTapTime = 0;
                        lastTapTime = 0;
                        lastTapNodeId = null;
                        selectedNodeIds.clear();
                        dragStartPositions.clear();
                        notifyMultiSelectionChanged();
                        pendingEdgeSelection = edge;
                        setSelectedEdge(edge);
                        setSelectedNode(null);
                        draggingNode = false;
                        selectingRegion = false;
                        selectionRect = null;
                        panning = true;
                    } else {
                        pendingEdgeSelection = null;
                        clearSelectedEdge();
                        GraphDocument.Node hit = hitNode(x, y);
                        if (hit != null) lastBlankTapTime = 0;
                        else {
                            lastTapTime = 0;
                            lastTapNodeId = null;
                        }
                        if (hit == null && (selectionModeEnabled || isDoubleTapOnBlank(event))) {
                            selectionAnchorX = x;
                            selectionAnchorY = y;
                            selectionRect = new RectF(x, y, x, y);
                            selectingRegion = true;
                            draggingNode = false;
                            panning = false;
                            dragStartPositions.clear();
                            selectedNodeIds.clear();
                            notifyMultiSelectionChanged();
                            setSelectedNode(null);
                        } else {
                            if (hit == null || !selectedNodeIds.contains(hit.id)) {
                                selectedNodeIds.clear();
                                notifyMultiSelectionChanged();
                            }
                            setSelectedNode(hit);
                            draggingNode = selected != null;
                            selectingRegion = false;
                            selectionRect = null;
                            panning = selected == null;
                            dragStartPositions.clear();
                            if (draggingNode) {
                                nodeStartX = selected.x;
                                nodeStartY = selected.y;
                                if (selectedNodeIds.contains(selected.id) && selectedNodeIds.size() > 1) {
                                    for (String id : selectedNodeIds) {
                                        GraphDocument.Node member = findNodeFast(id);
                                        if (member != null)
                                            dragStartPositions.put(id, new float[] {member.x, member.y});
                                    }
                                }
                            }
                        }
                    }
                }
                invalidate();
                return true;
            }
            case MotionEvent.ACTION_MOVE: {
                float dx = event.getX() - downX;
                float dy = event.getY() - downY;
                // Measure the threshold from the original down point; panning uses incremental deltas.
                if (!moved && Math.hypot(event.getX() - touchStartX,
                        event.getY() - touchStartY) > touchSlop) {
                    moved = true;
                    // A drag/pan is not a tap and must not become half of a later double-tap action.
                    lastBlankTapTime = 0;
                    lastTapTime = 0;
                    lastTapNodeId = null;
                    if (pendingEdgeSelection != null) {
                        pendingEdgeSelection = null;
                        clearSelectedEdge();
                    }
                }
                if (selectingRegion && selectionRect != null) {
                    selectionRect.set(Math.min(selectionAnchorX, x), Math.min(selectionAnchorY, y),
                            Math.max(selectionAnchorX, x), Math.max(selectionAnchorY, y));
                } else if (connectingFrom != null) {
                    pointerX = event.getX();
                    pointerY = event.getY();
                } else if (draggingNode && selected != null && moved) {
                    float worldDx = dx / (density * zoom);
                    float worldDy = dy / (density * zoom);
                    if (!dragStartPositions.isEmpty()) {
                        for (Map.Entry<String, float[]> item : dragStartPositions.entrySet()) {
                            GraphDocument.Node member = findNodeFast(item.getKey());
                            if (member == null) continue;
                            member.x = item.getValue()[0] + worldDx;
                            member.y = item.getValue()[1] + worldDy;
                        }
                    } else {
                        selected.x = nodeStartX + worldDx;
                        selected.y = nodeStartY + worldDy;
                    }
                } else if (panning && moved) {
                    panX += dx;
                    panY += dy;
                    downX = event.getX();
                    downY = event.getY();
                }
                invalidate();
                return true;
            }
            case MotionEvent.ACTION_UP: {
                if (draggingNode && moved && snapToGridEnabled) snapActiveDragToGrid();
                boolean nodePositionChanged = draggingNode && moved;
                if (selectingRegion) {
                    if (moved && selectionRect != null) {
                        selectedNodeIds.clear();
                        for (GraphDocument.Node node : graph.nodes) {
                            RectF bounds = new RectF(node.x, node.y,
                                    node.x + NODE_W, node.y + NODE_H);
                            if (RectF.intersects(selectionRect, bounds))
                                selectedNodeIds.add(node.id);
                        }
                    } else if (!longPressSelecting) {
                        selectedNodeIds.clear();
                    }
                    String focusId = selectedNodeIds.isEmpty()
                            ? null : selectedNodeIds.iterator().next();
                    setSelectedNode(focusId == null ? null : findNodeFast(focusId));
                    selectionRect = null;
                    selectingRegion = false;
                    notifyMultiSelectionChanged();
                } else if (connectingFrom != null) {
                    GraphDocument.Node target = hitConnectionTarget(x, y, connectingFrom);
                    try {
                        if (target != null) {
                            graph.reconnect(connectingFrom, connectingOutput, target.id);
                            if (connectionListener != null)
                                connectionListener.onConnectionResult(true, "اتصال با موفقیت انجام شد.");
                        } else if (!moved) {
                            GraphDocument.Node source = findNodeFast(connectingFrom);
                            if (source != null && outputSelectionListener != null)
                                outputSelectionListener.onOutputSelected(source, connectingOutput);
                            else if (connectionListener != null)
                                connectionListener.onConnectionResult(false, "انتخاب خروجی در دسترس نیست.");
                        } else {
                            boolean disconnected = graph.disconnectOutput(connectingFrom, connectingOutput);
                            if (connectionListener != null)
                                connectionListener.onConnectionResult(disconnected,
                                        disconnected
                                                ? "اتصال خروجی قطع شد؛ بلوک‌های جداشده به‌صورت پیش‌نویس باقی ماندند."
                                                : "این خروجی در حال حاضر اتصالی ندارد.");
                        }
                    } catch (RuntimeException error) {
                        if (connectionListener != null)
                            connectionListener.onConnectionResult(false, error.getMessage());
                    }
                    connectingFrom = null;
                    connectingOutput = null;
                } else if (pendingEdgeSelection != null && !moved) {
                    GraphDocument.Edge edge = pendingEdgeSelection;
                    GraphDocument.Node source = findNodeFast(edge.from);
                    GraphDocument.Node target = findNodeFast(edge.to);
                    if (source != null && target != null && edgeSelectionListener != null) {
                        edgeSelectionListener.onEdgeSelected(source, edge.output, target);
                    }
                } else if (selected != null && !moved) {
                    if (selectionListener != null) selectionListener.onSelected(selected);
                    if (isDoubleTap(selected, event.getEventTime(), event.getX(), event.getY())
                            && nodeActionListener != null)
                        nodeActionListener.onNodeAction(selected);
                }
                pendingEdgeSelection = null;
                longPressSelecting = false;
                draggingNode = false;
                panning = false;
                dragStartPositions.clear();
                if (nodePositionChanged && graphChangedListener != null)
                    graphChangedListener.onGraphChanged();
                if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(false);
                if (!moved && !suppressClickAfterMultitouch) performClick();
                suppressClickAfterMultitouch = false;
                invalidate();
                return true;
            }
            case MotionEvent.ACTION_CANCEL:
                // Android may cancel a gesture when a parent takes over the touch
                // stream. Revert an uncommitted node or group drag.
                if (draggingNode && selected != null) {
                    if (!dragStartPositions.isEmpty()) {
                        for (Map.Entry<String, float[]> item : dragStartPositions.entrySet()) {
                            GraphDocument.Node member = findNodeFast(item.getKey());
                            if (member == null) continue;
                            member.x = item.getValue()[0];
                            member.y = item.getValue()[1];
                        }
                    } else {
                        selected.x = nodeStartX;
                        selected.y = nodeStartY;
                    }
                }
                connectingFrom = null;
                connectingOutput = null;
                pendingEdgeSelection = null;
                selectionRect = null;
                selectingRegion = false;
                dragStartPositions.clear();
                clearSelectedEdge();
                draggingNode = false;
                panning = false;
                multiTouch = false;
                longPressSelecting = false;
                hasScaleFocus = false;
                suppressClickAfterMultitouch = false;
                String focusId = selectedNodeIds.isEmpty()
                        ? null : selectedNodeIds.iterator().next();
                setSelectedNode(focusId == null ? null : findNodeFast(focusId));
                if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(false);
                invalidate();
                return true;
        }
        return true;
    }

    @Override public boolean performClick() {
        super.performClick();
        return true;
    }
}