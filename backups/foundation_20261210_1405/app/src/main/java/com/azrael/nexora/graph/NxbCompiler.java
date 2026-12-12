package com.azrael.nexora.graph;

import org.json.JSONObject;

import java.io.DataOutputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

public final class NxbCompiler {
    private static final byte[] MAGIC = new byte[] {'N', 'X', 'B', '1'};
    private static final int SCHEMA_VERSION = 1;
    private static final int MAX_PAYLOAD_BYTES = 2 * 1024 * 1024;

    private NxbCompiler() { }

    public static void write(GraphDocument graph, OutputStream output) throws Exception {
        GraphValidator.validate(graph);
        byte[] payload = graph.toPackageJson().toString().getBytes(StandardCharsets.UTF_8);
        if (payload.length > MAX_PAYLOAD_BYTES) {
            throw new IllegalStateException("حجم بسته از محدودیت NXB بیشتر است.");
        }
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(payload);

        DataOutputStream data = new DataOutputStream(output);
        data.write(MAGIC);
        data.writeShort(SCHEMA_VERSION);
        data.writeInt(payload.length);
        data.write(digest);
        data.write(payload);
        data.flush();
    }
}
