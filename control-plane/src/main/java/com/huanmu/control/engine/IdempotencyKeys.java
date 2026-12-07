package com.huanmu.control.engine;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;

/**
 * 幂等键派生（contracts/artifact-ref.md 口径，Java 侧唯一实现）：
 *   idempotencyKey = sha256_hex(runNo|stepKey|revisionNo|upstreamFp)
 *   upstreamFp     = sha256_hex(join(",", 上游 content_fp 按 refUri 排序))，无上游为空串的 sha256
 *   taskId         = "t-" + key[0:12]
 */
public final class IdempotencyKeys {

    private IdempotencyKeys() {}

    public static String sha256Hex(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            return HexFormat.of().formatHex(md.digest(s.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    public static String upstreamFp(List<String> sortedContentFps) {
        return sha256Hex(String.join(",", sortedContentFps));
    }

    public static String derive(String runNo, String stepKey, int revisionNo, String upstreamFp) {
        return sha256Hex(runNo + "|" + stepKey + "|" + revisionNo + "|" + upstreamFp);
    }

    public static String taskId(String idempotencyKey) {
        return "t-" + idempotencyKey.substring(0, 12);
    }
}