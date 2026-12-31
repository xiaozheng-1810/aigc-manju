package com.huanmu.control.api;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * P2 行级访问控制（默认关闭）：认证开启时，按 project.owner_id 校验当前用户对项目的访问权。
 * owner_id 为空视为公共模板项目（任何人可读，与一期种子项目一致）。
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

    /** 校验当前用户对项目的访问权；不通过抛 IllegalArgumentException（400/403 语义由调用方给定）。 */
    public void requireProject(long projectId, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT owner_id FROM project WHERE id=? AND is_deleted=0", Long.class, projectId);
        if (owners.isEmpty()) throw new IllegalArgumentException("项目不存在: " + projectId);
        Long owner = owners.get(0);
        if (owner != null && !owner.equals(uid)) {
            throw new IllegalArgumentException("无权访问该项目（归属其他用户）: " + projectId);
        }
    }

    /** 校验运行归属：沿 wf_run.project_id → project.owner_id。 */
    public void requireRun(String runNo, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT p.owner_id FROM wf_run w JOIN project p ON p.id=w.project_id WHERE w.run_no=? AND w.is_deleted=0",
            Long.class, runNo);
        if (owners.isEmpty()) throw new IllegalArgumentException("运行不存在: " + runNo);
        Long owner = owners.get(0);
        if (owner != null && !owner.equals(uid)) {
            throw new IllegalArgumentException("无权访问该运行（归属其他用户）: " + runNo);
        }
    }

    /** 校验分镜归属：沿 storyboard.run_id → wf_run.project_id → project.owner_id。 */
    public void requireStoryboard(long storyboardId, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT p.owner_id FROM storyboard s JOIN wf_run w ON w.id=s.run_id JOIN project p ON p.id=w.project_id " +
            "WHERE s.id=? AND s.is_deleted=0", Long.class, storyboardId);
        if (owners.isEmpty()) throw new IllegalArgumentException("分镜不存在: " + storyboardId);
        Long owner = owners.get(0);
        if (owner != null && !owner.equals(uid)) {
            throw new IllegalArgumentException("无权访问该分镜（归属其他用户）: " + storyboardId);
        }
    }

    /** 校验镜头归属：沿 shot_spec.storyboard_id → storyboard → project。 */
    public void requireShot(long shotId, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT p.owner_id FROM shot_spec ss JOIN storyboard s ON s.id=ss.storyboard_id " +
            "JOIN wf_run w ON w.id=s.run_id JOIN project p ON p.id=w.project_id WHERE ss.id=?", Long.class, shotId);
        if (owners.isEmpty()) throw new IllegalArgumentException("镜头不存在: " + shotId);
        Long owner = owners.get(0);
        if (owner != null && !owner.equals(uid)) {
            throw new IllegalArgumentException("无权访问该镜头（归属其他用户）: " + shotId);
        }
    }

    /** 校验锚点归属：沿 asset_anchor.project_id → project.owner_id。 */
    public void requireAnchor(long anchorId, HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<Long> owners = jdbc.queryForList(
            "SELECT p.owner_id FROM asset_anchor a JOIN project p ON p.id=a.project_id WHERE a.id=? AND a.is_deleted=0", Long.class, anchorId);
        if (owners.isEmpty()) throw new IllegalArgumentException("锚点不存在: " + anchorId);
        Long owner = owners.get(0);
        if (owner != null && !owner.equals(uid)) {
            throw new IllegalArgumentException("无权访问该锚点（归属其他用户）: " + anchorId);
        }
    }

    /** 校验评测等全局资源的角色：仅 ADMIN 可写（认证开启时）。 */
    public void requireAdmin(HttpServletRequest request) {
        Long uid = userId(request);
        if (uid == null) return;
        List<String> roles = jdbc.queryForList("SELECT role FROM app_user WHERE id=? AND is_deleted=0", String.class, uid);
        if (roles.isEmpty() || !"ADMIN".equals(roles.get(0))) {
            throw new IllegalArgumentException("需要管理员权限");
        }
    }
}
