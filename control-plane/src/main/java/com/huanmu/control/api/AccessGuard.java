package com.huanmu.control.api;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * P2 行级访问控制（默认关闭）：认证开启时，按 project.owner_id 校验当前用户对项目的访问权。
 * 无主项目默认隔离，1001 仅允许读取种子项目简介。
 * 认证未开启（currentUserId == null）→ 全部放行，保持一期行为不变。
 */
@Component
public class AccessGuard {

    private final JdbcTemplate jdbc;

    public AccessGuard(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    /** 当前请求用户；未启用认证或未注入时返回 null。 */
    public static Long userId(HttpServletRequest request) {
        return request == null ? null : AuthFilter.currentUserId(request);
    }

    /** 仅拼接服务端固定列名以及由认证过滤器从数据库取得的 Long。 */
    static String scope(String column) {
        var attrs = org.springframework.web.context.request.RequestContextHolder.getRequestAttributes();
        Long uid = attrs instanceof org.springframework.web.context.request.ServletRequestAttributes a
            ? userId(a.getRequest()) : null;
        if (uid == null) {
            if (AuthFilter.enabled()) throw new AccessDeniedException("缺少用户身份");
            return "";
        }
        return " AND " + column + " IN (SELECT id FROM project WHERE is_deleted=0 AND owner_id=" + uid + ")";
    }

    /** 校验当前用户对项目的访问权；不存在 400，越权 403。 */
    public void requireProject(long projectId, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT owner_id FROM project WHERE id=? AND is_deleted=0", Long.class, projectId);
        if (owners.isEmpty()) throw new IllegalArgumentException("项目不存在: " + projectId);
        Long owner = owners.get(0);
        if (owner == null && projectId == 1001 && "GET".equals(request.getMethod())) return;
        if (!uid.equals(owner)) {
            throw new AccessDeniedException("无权访问该项目（归属其他用户）: " + projectId);
        }
    }

    /** 校验运行归属：沿 wf_run.project_id → project.owner_id。 */
    public void requireRun(String runNo, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT p.owner_id FROM wf_run w JOIN project p ON p.id=w.project_id WHERE w.run_no=? AND w.is_deleted=0 AND p.is_deleted=0",
            Long.class, runNo);
        if (owners.isEmpty()) throw new IllegalArgumentException("运行不存在: " + runNo);
        Long owner = owners.get(0);
        if (!uid.equals(owner)) {
            throw new AccessDeniedException("无权访问该运行（归属其他用户）: " + runNo);
        }
    }

    /** 校验分镜归属：沿 storyboard.run_id → wf_run.project_id → project.owner_id。 */
    public void requireStoryboard(long storyboardId, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT p.owner_id FROM storyboard s JOIN wf_run w ON w.id=s.run_id JOIN project p ON p.id=w.project_id " +
            "WHERE p.is_deleted=0 AND s.id=? AND s.is_deleted=0", Long.class, storyboardId);
        if (owners.isEmpty()) throw new IllegalArgumentException("分镜不存在: " + storyboardId);
        Long owner = owners.get(0);
        if (!uid.equals(owner)) {
            throw new AccessDeniedException("无权访问该分镜（归属其他用户）: " + storyboardId);
        }
    }

    /** 校验镜头归属：沿 shot_spec.storyboard_id → storyboard → project。 */
    public void requireShot(long shotId, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT p.owner_id FROM shot_spec ss JOIN storyboard s ON s.id=ss.storyboard_id " +
            "JOIN wf_run w ON w.id=s.run_id JOIN project p ON p.id=w.project_id WHERE p.is_deleted=0 AND ss.id=?", Long.class, shotId);
        if (owners.isEmpty()) throw new IllegalArgumentException("镜头不存在: " + shotId);
        Long owner = owners.get(0);
        if (!uid.equals(owner)) {
            throw new AccessDeniedException("无权访问该镜头（归属其他用户）: " + shotId);
        }
    }

    /** 校验锚点归属：沿 asset_anchor.project_id → project.owner_id。 */
    public void requireAnchor(long anchorId, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT p.owner_id FROM asset_anchor a JOIN project p ON p.id=a.project_id WHERE p.is_deleted=0 AND a.id=? AND a.is_deleted=0", Long.class, anchorId);
        if (owners.isEmpty()) throw new IllegalArgumentException("锚点不存在: " + anchorId);
        Long owner = owners.get(0);
        if (!uid.equals(owner)) {
            throw new AccessDeniedException("无权访问该锚点（归属其他用户）: " + anchorId);
        }
    }

    /** 校验评测等全局资源的角色：仅 ADMIN 可写（认证开启时）。 */
    public void requireAdmin(HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<String> roles = jdbc.queryForList("SELECT role FROM app_user WHERE id=? AND is_deleted=0", String.class, uid);
        if (roles.isEmpty() || !"ADMIN".equals(roles.get(0))) {
            throw new AccessDeniedException("需要管理员权限");
        }
    }
}
