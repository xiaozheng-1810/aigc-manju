package com.huanmu.control.api;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

import org.springframework.web.servlet.HandlerMapping;
import java.util.Map;

/**
 * P2 行级访问控制统一拦截器：认证开启时，对 /api 下携带资源编号的只读/治理端点
 * 统一按 project.owner_id 校验归属（补 GovernanceController 等 90+ 端点的缺口）。
 * 认证关闭时直接放行，保持一期行为。
 */
@Component
public class RowAccessInterceptor implements HandlerInterceptor {

    // 无归属筛选的全局治理查询只供管理员使用。
    private static final java.util.regex.Pattern GLOBAL = java.util.regex.Pattern.compile(
        "/api/(users|audit|events|shot-specs|judge-results|judge/(summary|failed)|" +
        "assets/(refs|search|anchor-count|types)|props/ledger|budget/(summary|braked|tokens/.+)|" +
        "media/(tasks|channels)|skills/assembly-logs)(/.*)?");

    private final AccessGuard access;

    public RowAccessInterceptor(AccessGuard access) {
        this.access = access;
    }

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        if (!AuthFilter.enabled()) return true;
        if (AuthFilter.currentUserId(request) == null) throw new AccessDeniedException("缺少用户身份");
        String route = (String) request.getAttribute(HandlerMapping.BEST_MATCHING_PATTERN_ATTRIBUTE);
        if (route == null) throw new AccessDeniedException("未知路由");
        if (GLOBAL.matcher(route).matches()) access.requireAdmin(request);

        // 使用 Spring 解析后的路由变量，与控制器绑定保持一致。
        @SuppressWarnings("unchecked")
        Map<String, String> vars = (Map<String, String>) request.getAttribute(HandlerMapping.URI_TEMPLATE_VARIABLES_ATTRIBUTE);
        if (vars != null) {
            if (vars.containsKey("runNo")) access.requireRun(vars.get("runNo"), request);
            if (vars.containsKey("projectId")) {
                long id = Long.parseLong(vars.get("projectId"));
                access.requireProject(id, request);
                if (id == 1001 && !route.equals("/api/projects/{projectId}"))
                    throw new AccessDeniedException("模板只允许读取项目简介");
            }
            if (vars.containsKey("storyboardId")) access.requireStoryboard(Long.parseLong(vars.get("storyboardId")), request);
            if (vars.containsKey("shotId")) access.requireShot(Long.parseLong(vars.get("shotId")), request);
            if (vars.containsKey("anchorId")) access.requireAnchor(Long.parseLong(vars.get("anchorId")), request);
        }
        if (request.getParameter("projectId") != null)
            access.requireProject(Long.parseLong(request.getParameter("projectId")), request);
        if (request.getParameter("runNo") != null) access.requireRun(request.getParameter("runNo"), request);
        return true;
    }
}
