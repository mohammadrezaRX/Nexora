from pathlib import Path
p=Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\graph\GraphDocument.java")
s=p.read_text(encoding="utf-8-sig")
s=s.replace("import java.util.UUID;","import java.util.UUID;\nimport java.security.MessageDigest;\nimport java.util.Locale;\nimport android.util.Base64;",1)
s=s.replace('''    public final List<Edge> edges = new ArrayList<>();
    public final String entryNodeId = "trigger_message";''','''    public final List<Edge> edges = new ArrayList<>();
    public final JSONArray projectFiles = new JSONArray();
    public final String entryNodeId = "trigger_message";''',1)
# Add project asset API after copyConfig.
anchor='''    private static String id(String prefix) {
'''
methods='''    private static String sha256(byte[] bytes) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder out = new StringBuilder(64);
        for (byte value : digest) out.append(String.format(Locale.ROOT, "%02x", value & 0xff));
        return out.toString();
    }

    public JSONObject addProjectFile(String filename, String mimeType, byte[] bytes) throws Exception {
        if (bytes == null || bytes.length == 0 || bytes.length > 256 * 1024)
            throw new IllegalArgumentException("هر فایل پروژه باید بین ۱ بایت تا ۲۵۶ کیلوبایت باشد.");
        String safeName = filename == null ? "file.bin" : filename.replace('\\\\', '/');
        int slash = safeName.lastIndexOf('/');
        if (slash >= 0) safeName = safeName.substring(slash + 1);
        safeName = safeName.replaceAll("[^A-Za-z0-9._ -]", "_").trim();
        if (safeName.isEmpty()) safeName = "file.bin";
        if (safeName.length() > 120) safeName = safeName.substring(0, 120);
        String hash = sha256(bytes);
        long total = 0;
        for (int i = 0; i < projectFiles.length(); i++) {
            JSONObject old = projectFiles.optJSONObject(i);
            if (old == null) continue;
            total += old.optLong("size", 0);
            if (hash.equals(old.optString("assetId"))) return old;
        }
        if (projectFiles.length() >= 32 || total + bytes.length > 512 * 1024)
            throw new IllegalArgumentException("حداکثر ۳۲ فایل و مجموعاً ۵۱۲ کیلوبایت برای فایل‌های پروژه مجاز است.");
        JSONObject asset = new JSONObject();
        asset.put("assetId", hash);
        asset.put("filename", safeName);
        asset.put("mimeType", mimeType == null || mimeType.isEmpty()
                ? "application/octet-stream" : mimeType.substring(0, Math.min(128, mimeType.length())));
        asset.put("size", bytes.length);
        asset.put("sha256", hash);
        asset.put("dataBase64", Base64.encodeToString(bytes, Base64.NO_WRAP));
        projectFiles.put(asset);
        return asset;
    }

    public void removeProjectFile(String assetId) {
        for (int i = projectFiles.length() - 1; i >= 0; i--) {
            JSONObject item = projectFiles.optJSONObject(i);
            if (item != null && assetId.equals(item.optString("assetId"))) {
                JSONArray replacement = new JSONArray();
                for (int j = 0; j < projectFiles.length(); j++)
                    if (j != i) replacement.put(projectFiles.opt(j));
                while (projectFiles.length() > 0) projectFiles.remove(projectFiles.length() - 1);
                for (int j = 0; j < replacement.length(); j++) projectFiles.put(replacement.opt(j));
                return;
            }
        }
    }

    private void loadProjectFiles(JSONArray rawFiles) throws Exception {
        if (rawFiles == null) return;
        if (rawFiles.length() > 32) throw new IllegalArgumentException("تعداد فایل‌های پروژه بیشتر از حد مجاز است.");
        long total = 0;
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < rawFiles.length(); i++) {
            JSONObject item = rawFiles.optJSONObject(i);
            if (item == null) throw new IllegalArgumentException("تعریف یکی از فایل‌های پروژه معتبر نیست.");
            String assetId = item.optString("assetId");
            String filename = item.optString("filename");
            String sha = item.optString("sha256");
            String encoded = item.optString("dataBase64");
            if (!assetId.matches("[a-f0-9]{64}") || !sha.equals(assetId) || !seen.add(assetId)
                    || filename.isEmpty() || filename.length() > 120 || encoded.isEmpty())
                throw new IllegalArgumentException("شناسه یا نام فایل پروژه معتبر نیست.");
            byte[] bytes;
            try { bytes = Base64.decode(encoded, Base64.NO_WRAP); }
            catch (IllegalArgumentException error) { throw new IllegalArgumentException("محتوای فایل پروژه خراب است."); }
            if (bytes.length == 0 || bytes.length > 256 * 1024 || !sha256(bytes).equals(sha))
                throw new IllegalArgumentException("اندازه یا checksum فایل پروژه معتبر نیست.");
            total += bytes.length;
            if (total > 512 * 1024) throw new IllegalArgumentException("مجموع فایل‌های پروژه از ۵۱۲ کیلوبایت بیشتر است.");
            projectFiles.put(new JSONObject(item.toString()));
        }
    }

'''
assert anchor in s
s=s.replace(anchor,methods+anchor,1)
# Load files from projects after edges and before validation.
anchor='''        GraphValidator.validate(graph);
        return graph;
    }

    public JSONObject toProjectJson() throws Exception {'''
replacement='''        graph.loadProjectFiles(root.optJSONArray("projectFiles"));
        GraphValidator.validate(graph);
        return graph;
    }

    public JSONObject toProjectJson() throws Exception {'''
assert anchor in s
s=s.replace(anchor,replacement,1)
# Serialize the project assets in both project and package documents.
anchor='''        root.put("edges", edgeArray);
        root.put("layout", layoutArray);
        return root;'''
replacement='''        root.put("edges", edgeArray);
        root.put("layout", layoutArray);
        root.put("projectFiles", new JSONArray(projectFiles.toString()));
        return root;'''
assert anchor in s
s=s.replace(anchor,replacement,1)
p.write_text(s,encoding="utf-8")
print("GRAPH_PROJECT_FILE_STORAGE_OK")
