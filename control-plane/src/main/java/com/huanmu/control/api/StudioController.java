package com.huanmu.control.api;

import com.huanmu.control.agent.HuanmuProperties;
import com.huanmu.control.media.MediaClient;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class StudioController {
    private static final com.fasterxml.jackson.databind.ObjectMapper JSON = new com.fasterxml.jackson.databind.ObjectMapper();
    private final MediaClient gateway;
    private final Path runs;

    public StudioController(MediaClient gateway, HuanmuProperties props) {
        this.gateway = gateway;
        runs = Path.of(props.contracts().dir()).toAbsolutePath().getParent().resolve("data/runs");
    }

    @GetMapping("/session")
    public Map<String, Object> session() {
        return ApiResponse.ok(Map.of("authenticated", AuthFilter.enabled()));
    }

    @PostMapping("/session")
    public Map<String, Object> login(HttpServletRequest request) {
        if (AuthFilter.enabled()) {
            var old = request.getSession(false);
            if (old != null) old.invalidate();
            var session = request.getSession(true);
            session.setMaxInactiveInterval(1800);
            session.setAttribute(AuthFilter.ATTR_USER, AuthFilter.currentUserId(request));
        }
        return session();
    }

    @PostMapping("/session/logout")
    public Map<String, Object> logout(HttpServletRequest request) {
        var session = request.getSession(false);
        if (session != null) session.invalidate();
        return ApiResponse.ok(true);
    }

    @GetMapping("/studio/health")
    public Object health() { return JSON.convertValue(gateway.health(), Map.class); }

    @PostMapping("/studio/estimate")
    public Object estimate(@RequestBody Map<String, Object> body) {
        return JSON.convertValue(gateway.post("/media/estimate", body), Map.class);
    }

    // 预览只读账本，避免触发网关 /media/query 的悬挂任务恢复。
    @GetMapping("/runs/{runNo}/preview")
    public Object tasks(@PathVariable String runNo) throws java.io.IOException {
        if (!runNo.matches("[A-Za-z0-9_-]+")) throw new IllegalArgumentException("运行编号格式错误");
        Path path = runs.resolve(runNo).resolve("media/tasks.json");
        var tasks = new java.util.ArrayList<Object>();
        if (Files.isRegularFile(path) && path.toRealPath().equals(runs.toRealPath().resolve(runs.relativize(path)))) {
            var book = JSON.readTree(path.toFile());
            for (var row : book) tasks.add(JSON.convertValue(row, Map.class));
        }
        return Map.of("tasks", tasks);
    }

    // RowAccessInterceptor 校验运行归属。读取共享卷，Spring Resource 原生处理 Range。
    @GetMapping("/runs/{runNo}/preview/{name}")
    public ResponseEntity<Resource> preview(@PathVariable String runNo, @PathVariable String name)
            throws java.io.IOException {
        if (!runNo.matches("[A-Za-z0-9_-]+") || !name.matches("[A-Za-z0-9_-]+[.](mp4|png|jpg|wav)"))
            return ResponseEntity.notFound().build();
        Path path = runs.resolve(runNo).resolve("media").resolve(name);
        if (!Files.isRegularFile(path) || !path.toRealPath().equals(runs.toRealPath().resolve(runs.relativize(path))))
            return ResponseEntity.notFound().build();
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
            .contentType(MediaTypeFactory.getMediaType(name).orElse(MediaType.APPLICATION_OCTET_STREAM))
            .body(new FileSystemResource(path));
    }
}
