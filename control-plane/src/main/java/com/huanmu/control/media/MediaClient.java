package com.huanmu.control.media;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.huanmu.control.agent.HuanmuProperties;
import org.springframework.stereotype.Component;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

/** media-gateway HTTP 客户端（控制面 → 网关；账本/预算仍由控制面写）。 */
@Component
public class MediaClient {

    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();
    private final ObjectMapper mapper = new ObjectMapper();
    private final String base;

    public MediaClient(HuanmuProperties props) {
        this.base = props.media().gatewayUrl();
    }

    public JsonNode health() { return post("/health", null); }

    public JsonNode post(String path, Object body) {
        try {
            String json = mapper.writeValueAsString(body);
            var builder = HttpRequest.newBuilder(URI.create(base + path))
                .timeout(Duration.ofSeconds(180))
                .header("Content-Type", "application/json")
                ;
            HttpRequest req = (body == null ? builder.GET() :
                builder.POST(HttpRequest.BodyPublishers.ofString(json, java.nio.charset.StandardCharsets.UTF_8))).build();
            HttpResponse<String> resp = http.send(req, HttpResponse.BodyHandlers.ofString());
            if (resp.statusCode() / 100 != 2) {
                throw new IllegalStateException("media-gateway " + path + " HTTP " + resp.statusCode() + ": " + resp.body());
            }
            return mapper.readTree(resp.body());
        } catch (java.io.IOException e) {
            throw new IllegalStateException("media-gateway 不可达: " + e.getMessage(), e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("media-gateway 调用被中断", e);
        }
    }
}