package com.azrael.nexora;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * The small, graph-free data model edited by Fast Editor.
 * Fast projects are adapted to the shared Nexora project/engine contract
 * only when they are saved, previewed, or opened in Professional.
 */
public final class FastProject {
    public static final class ButtonReply {
        public final String label;
        public final String response;

        public ButtonReply(String label, String response) {
            this.label = label == null ? "" : label;
            this.response = response == null ? "" : response;
        }
    }

    public final String projectName;
    public final String welcomeText;
    public final String fallbackText;
    public final List<ButtonReply> buttons;

    public FastProject(String projectName, String welcomeText, String fallbackText,
                       List<ButtonReply> buttons) {
        this.projectName = projectName == null ? "" : projectName;
        this.welcomeText = welcomeText == null ? "" : welcomeText;
        this.fallbackText = fallbackText == null ? "" : fallbackText;
        this.buttons = Collections.unmodifiableList(
                new ArrayList<>(buttons == null ? Collections.emptyList() : buttons));
    }
}
