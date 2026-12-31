package com.huanmu.control.api;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.List;
import java.util.regex.Pattern;

/**
 * P2 多用户权限（可选，默认关闭）：
 *  - 关闭（未设 HUANMU_AUTH_ENABLED=true）：完全沿用一期行为，无认证，测试与本地 mock 不变。
 *  - 开启：所有 /api/** 请求必须带 X-API-Key（或 Authorization: Bearer），
 *    键→用户从 app_user 表解析，项目归属用 project.owner_id；非本人项目拒绝访问（403）。
 *
 * 首个管理员通过「bootstrap」环境变量 HUANMU_BOOTSTRAP_KEY 引导：启动时若表空则建 admin 用户。
 */
@Component
public class AuthFilter extends OncePerRequestFilter {

    public static final String ATTR_USER = "huanmu.userId";
    private static final Pattern BEARER = Pattern.compile("^Bearer\\s+(.+)$", Pattern.CASE_INSENSITIVE);

    private final JdbcTemplate jdbc;

    public AuthFilter(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
        bootstrap();
    }

    public static boolean enabled() {
        return "true".equalsIgnoreCase(System.getenv("HUANMU_AUTH_ENABLED"));
    }

    /** 首次启动且表空：用 HUANMU_BOOTSTRAP_KEY 建 admin；表或键为空则跳过。 */
    private void bootstrap() {
        try {
            Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM app_user", Integer.class);
            String key = System.getenv("HUANMU_BOOTSTRAP_KEY");
            if ((n == null || n == 0) && key != null && !key.isBlank()) {
                jdbc.update("INSERT INTO app_user (username, api_key, role) VALUES (?,?,?)", "admin", key, "ADMIN");
            }
        } catch (Exception ignored) {
            // 旧库尚未迁移 app_user 表时忽略，迁移在 init-db 完成
        }
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !enabled() || !request.getRequestURI().startsWith("/api/");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
        throws ServletException, IOException {
        response.setHeader("Cache-Control", "private, no-store");
        String key = request.getHeader("X-API-Key");
        if (key == null || key.isBlank()) {
            String auth = request.getHeader("Authorization");
            if (auth != null) {
                var m = BEARER.matcher(auth);
                if (m.matches()) key = m.group(1);
            }
        }
        if (key == null || key.isBlank()) {
            var session = request.getSession(false);
            if (session != null && session.getAttribute(ATTR_USER) instanceof Long uid
                    && !"POST /api/session".equals(request.getMethod() + " " + request.getRequestURI())
                    && jdbc.queryForList("SELECT id FROM app_user WHERE id=? AND is_deleted=0", Long.class, uid).size() == 1) {
                if (!java.util.Set.of("GET", "HEAD").contains(request.getMethod())
                        && !"studio".equals(request.getHeader("X-Huanmu-Client"))) {
                    deny(response, 403, "缺少工作台请求标识");
                    return;
                }
                request.setAttribute(ATTR_USER, uid);
                chain.doFilter(request, response);
                return;
            }
            deny(response, 401, "缺少 API Key（X-API-Key 或 Authorization: Bearer）");
            return;
        }
        List<Long> ids;
        try {
            ids = jdbc.queryForList("SELECT id FROM app_user WHERE api_key=? AND is_deleted=0", Long.class, key);
        } catch (Exception e) {
            deny(response, 500, "app_user 表不可用（先跑 init-db 迁移）");
            return;
        }
        if (ids.isEmpty()) {
            deny(response, 401, "API Key 无效");
            return;
        }
        request.setAttribute(ATTR_USER, ids.get(0));
        chain.doFilter(request, response);
    }

    private static void deny(HttpServletResponse response, int status, String msg) throws IOException {
        response.setStatus(status);
        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().write("{\"code\":" + status + ",\"msg\":\"" + msg + "\",\"data\":null}");
    }

    /** 当前请求用户（未启用认证/未注入时为 null）。 */
    public static Long currentUserId(HttpServletRequest request) {
        Object v = request.getAttribute(ATTR_USER);
        return v instanceof Long l ? l : null;
    }
}
