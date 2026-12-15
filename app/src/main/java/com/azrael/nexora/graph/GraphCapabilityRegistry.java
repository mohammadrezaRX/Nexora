package com.azrael.nexora.graph;

import org.json.JSONArray;
import org.json.JSONObject;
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
                case "trigger.message":
                    JSONObject admin = node.config.optJSONObject("admin");
                    if (admin != null && admin.optBoolean("enabled", false)) {
                        capabilities.add("admin_panel");
                        JSONArray features = admin.optJSONArray("features");
                        if (features != null) {
                            for (int i = 0; i < features.length(); i++) {
                                String feature = features.optString(i);
                                if ("accounts".equals(feature) || "permissions".equals(feature))
                                    capabilities.add("access_control");
                                if ("owner_transfer".equals(feature))
                                    capabilities.add("owner_management");
                            }
                        }
                    }
                    break;
                case "logic.condition":
                    if ("permission".equals(node.config.optString("condition_type", "variable")))
                        capabilities.add("access_control");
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
            case "admin_panel": return "پنل مدیریت مخفی";
            case "owner_management": return "مدیریت مالکیت";
            case "data_records": return "داده‌های ربات";
            case "support_tickets": return "درخواست‌های پشتیبانی";
            case "files": return "فایل‌های ربات";
            default: return "قابلیت‌های ربات";
        }
    }
}
