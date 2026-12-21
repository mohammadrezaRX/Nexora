package com.azrael.nexora.graph;

import org.json.JSONArray;
import java.util.Set;
import java.util.TreeSet;

/** Derives the management modules required by a graph without owning their data. */
public final class GraphCapabilityRegistry {
    private GraphCapabilityRegistry() { }

    public static JSONArray detect(Iterable<GraphDocument.Node> nodes, Set<String> includedNodeIds) {
        TreeSet<String> capabilities = new TreeSet<>();
        if (nodes == null) return new JSONArray();
        for (GraphDocument.Node node : nodes) {
            if (node == null || (includedNodeIds != null && !includedNodeIds.contains(node.id)))
                continue;
            switch (node.kind) {
                case "logic.condition":
                    if ("permission".equals(node.config.optString("condition_type", "variable")))
                        capabilities.add("access_control");
                    break;
                case "group.moderate_message":
                case "group.slow_mode":
                case "group.check_admin":
                case "group.delete_message":
                case "group.ban_member":
                case "group.unban_member":
                case "group.get_member":
                case "group.member_count":
                case "group.get_administrators":
                    capabilities.add("group_moderation");
                    break;
                case "data.store":
                case "data.record":
                    capabilities.add("data_records");
                    break;
                case "support.ticket_create":
                case "support.ticket_lookup":
                case "support.ticket_update":
                    capabilities.add("support_tickets");
                    break;
                case "file.receive":
                case "file.project":
                case "file.send":
                case "file.inspect":
                case "file.exists":
                case "file.delete":
                case "file.list":
                    capabilities.add("files");
                    break;
                default:
                    break;
            }
        }
        JSONArray result = new JSONArray();
        for (String capability : capabilities) result.put(capability);
        return result;
    }

    public static String titleFor(String capability) {
        switch (capability) {
            case "access_control": return "اکانت‌ها و دسترسی‌ها";
            case "data_records": return "داده‌های ربات";
            case "support_tickets": return "درخواست‌های پشتیبانی";
            case "files": return "فایل‌های ربات";
            case "group_moderation": return "مدیریت گروه";
            default: return "قابلیت‌های ربات";
        }
    }
}
