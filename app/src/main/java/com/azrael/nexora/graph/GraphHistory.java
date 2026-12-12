package com.azrael.nexora.graph;

import java.util.ArrayDeque;
import java.util.Deque;

/**
 * Bounded snapshot history for graph editing.
 *
 * The current snapshot is the only state recorded here. The editor remains
 * responsible for validating and applying a snapshot before completing
 * an undo/redo operation.
 */
public final class GraphHistory {
    private final int capacity;
    private final Deque<String> undo = new ArrayDeque<>();
    private final Deque<String> redo = new ArrayDeque<>();
    private String currentSnapshot;

    public GraphHistory() {
        this(50);
    }

    public GraphHistory(int capacity) {
        if (capacity < 1) throw new IllegalArgumentException("History capacity must be positive.");
        this.capacity = capacity;
    }

    public void reset(String snapshot) {
        undo.clear();
        redo.clear();
        currentSnapshot = snapshot;
    }

    public void record(String snapshot) {
        if (snapshot == null) return;
        if (currentSnapshot == null) {
            currentSnapshot = snapshot;
            return;
        }
        if (currentSnapshot.equals(snapshot)) return;
        undo.push(currentSnapshot);
        trim(undo);
        redo.clear();
        currentSnapshot = snapshot;
    }

    public boolean canUndo() {
        return !undo.isEmpty();
    }

    public boolean canRedo() {
        return !redo.isEmpty();
    }

    public String peekUndo() {
        return undo.peek();
    }

    public String peekRedo() {
        return redo.peek();
    }

    public void completeUndo(String currentState) {
        if (undo.isEmpty()) return;
        String restored = undo.pop();
        if (currentState != null && !currentState.equals(restored)) {
            redo.push(currentState);
            trim(redo);
        }
        currentSnapshot = restored;
    }

    public void completeRedo(String currentState) {
        if (redo.isEmpty()) return;
        String restored = redo.pop();
        if (currentState != null && !currentState.equals(restored)) {
            undo.push(currentState);
            trim(undo);
        }
        currentSnapshot = restored;
    }

    public String currentSnapshot() {
        return currentSnapshot;
    }

    public void setCurrentSnapshot(String snapshot) {
        currentSnapshot = snapshot;
    }

    public void clear() {
        undo.clear();
        redo.clear();
        currentSnapshot = null;
    }

    private void trim(Deque<String> stack) {
        while (stack.size() > capacity) stack.removeLast();
    }
}
