package com.huanmu.control.api;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * P2 行级访问控制统一拦截器：认证开启时，对 /api 下携带资源编号的只读/治理端点
 * 统一按 project.owner_id 校验归属（补 GovernanceController 等 90+ 端点的缺口）。
 * 认证关闭或未识别用户时直接放行，保持一期行为。
 */
@Component
public class RowAccessInterceptor implements HandlerInterceptor {

    private static final Pattern RUN = Pattern.compile("^/api/runs/([^/]+)(?:/.*)?$");
    private static final Pattern PROJECT = Pattern.compile("^/api/projects/(\\d+)(?:/.*)?$");
    private static final Pattern STORYBOARD = Pattern.compile("^/api/storyboards/(\\d+)(?:/.*)?$");
    private static final Pattern SHOT = Pattern.compile("^/api/shots/(\\d+)(?:/.*)?$");
    private static final Pattern ANCHOR = Pattern.compile("^/api/assets/anchors/(\\d+)(?:/.*)?$");
    private static final java.util.Set<String> RUN_LITERALS = java.util.Set.of("recent", "status-summary");

    private final AccessGuard access;

    public RowAccessInterceptor(AccessGuard access) {
        this.access = access;
    }

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        if (!AuthFilter.enabled()) return true;
        if (AuthFilter.currentUserId(request) == null) return true;
        String path = request.getRequestURI();
        String ctx = request.getContextPath();
        if (ctx != null && !ctx.isEmpty() && path.startsWith(ctx)) path = path.substring(ctx.length());

        Matcher m = RUN.matcher(path);
        if (m.matches()) {
            String runNo = m.group(1);
            if (!RUN_LITERALS.contains(runNo)) access.requireRun(runNo, request);
            return true;
        }
        m = PROJECT.matcher(path);
        if (m.matches()) {
            access.requireProject(Long.parseLong(m.group(1)), request);
            return true;
        }
        m = STORYBOARD.matcher(path);
        if (m.matches()) {
            access.requireStoryboard(Long.parseLong(m.group(1)), request);
            return true;
        }
        m = SHOT.matcher(path);
        if (m.matches()) {
            access.requireShot(Long.parseLong(m.group(1)), request);
            return true;
        }
        m = ANCHOR.matcher(path);
        if (m.matches()) {
            access.requireAnchor(Long.parseLong(m.group(1)), request);
            return true;
        }
        return true;
    }
}
