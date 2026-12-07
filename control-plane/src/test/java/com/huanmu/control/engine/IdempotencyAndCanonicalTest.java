package com.huanmu.control.engine;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import static org.junit.jupiter.api.Assertions.*;

/** 幂等键派生 + canonical JSON 跨语言对齐（期望值由 Python 口径算出，见 contracts/artifact-ref.md）。 */
class IdempotencyAndCanonicalTest {

    // Python: json.dumps({"b":1,"a":{"y":[1,2],"x":"中文"}}, sort_keys=True, separators=(",",":"), ensure_ascii=False)
    private static final String PY_CANON = "{\"a\":{\"x\":\"中文\",\"y\":[1,2]},\"b\":1}";
    private static final String PY_FP = "aff5e566636351ae82cb7e23386bf466ca7c97a33b26cccdf18dea8311c5efb7";
    private static final String PY_EMPTY_UP = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
    private static final String PY_KEY = "33b1196fd70d61b5f2dfccc99befaab128a9caa318ebd6cbd65f26a8613609c4";

    @Test
    void canonicalMatchesPython() throws Exception {
        Map<String, Object> obj = new TreeMap<>(Map.of(
            "b", 1,
            "a", new TreeMap<>(Map.of("y", List.of(1, 2), "x", "中文"))));
        assertEquals(PY_CANON, CanonicalJson.write(obj));
        assertEquals(PY_FP, CanonicalJson.fp(obj));
        // JsonNode 路径（结果信封指纹走这里）也必须同口径
        var node = new ObjectMapper().readTree("{\"b\":1,\"a\":{\"y\":[1,2],\"x\":\"中文\"}}");
        assertEquals(PY_FP, CanonicalJson.fp(node));
    }

    @Test
    void canonicalNoAsciiEscape() {
        assertTrue(CanonicalJson.write(Map.of("k", "中文")).contains("中文"));
    }

    @Test
    void keyDerivationMatchesPython() {
        String up = IdempotencyKeys.upstreamFp(List.of());
        assertEquals(PY_EMPTY_UP, up);
        String key = IdempotencyKeys.derive("R20261208-0001", "market.report", 0, up);
        assertEquals(PY_KEY, key);
        assertEquals("t-" + PY_KEY.substring(0, 12), IdempotencyKeys.taskId(key));
    }

    @Test
    void keyStableOnRetryChangesOnRevisionOrUpstream() {
        String up = IdempotencyKeys.upstreamFp(List.of());
        String k1 = IdempotencyKeys.derive("R1", "story.script", 0, up);
        String k2 = IdempotencyKeys.derive("R1", "story.script", 0, up);
        assertEquals(k1, k2);                                            // 重试同键
        assertNotEquals(k1, IdempotencyKeys.derive("R1", "story.script", 1, up));   // 修订变键
        assertNotEquals(k1, IdempotencyKeys.derive("R1", "story.script", 0,
            IdempotencyKeys.upstreamFp(List.of("f".repeat(64)))));       // 上游变键
    }
}