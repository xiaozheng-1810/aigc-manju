package com.huanmu.control.api;

import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

/**
 * P2 行级访问控制：认证关闭（无 userId）全部放行；开启后非本人项目/运行/分镜/镜头/锚点被拒。
 */
class AccessGuardTest {

    private MockHttpServletRequest authed(long userId) {
        MockHttpServletRequest req = new MockHttpServletRequest("GET", "/api/runs");
        req.setAttribute(AuthFilter.ATTR_USER, userId);
        return req;
    }

    @Test
    void authDisabledAllowsEverything() {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        AccessGuard g = new AccessGuard(jdbc);
        MockHttpServletRequest anon = new MockHttpServletRequest("GET", "/api/runs");
        assertDoesNotThrow(() -> g.requireProject(1001, anon));
        assertDoesNotThrow(() -> g.requireRun("R20261231-0001", anon));
        assertDoesNotThrow(() -> g.requireStoryboard(1, anon));
        assertDoesNotThrow(() -> g.requireShot(1, anon));
        assertDoesNotThrow(() -> g.requireAnchor(1, anon));
        assertDoesNotThrow(() -> g.requireAdmin(anon));
        verifyNoInteractions(jdbc);
    }

    @Test
    void foreignProjectRejectedOwnerAllowed() {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        when(jdbc.queryForList(contains("owner_id FROM project"), eq(Long.class), eq(1001L)))
            .thenReturn(List.of(7L));
        AccessGuard g = new AccessGuard(jdbc);
        assertDoesNotThrow(() -> g.requireProject(1001, authed(7)));
        assertThrows(IllegalArgumentException.class, () -> g.requireProject(1001, authed(8)));
    }

    @Test
    void onlySeedProjectIsReadableWhenUnowned() {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        // queryForList 返回含 null 的列表（public 模板项目 owner_id NULL）
        when(jdbc.queryForList(contains("owner_id FROM project"), eq(Long.class), eq(1001L)))
            .thenReturn(java.util.Arrays.asList((Long) null));
        AccessGuard g = new AccessGuard(jdbc);
        assertDoesNotThrow(() -> g.requireProject(1001, authed(8)));
        var post = authed(8);
        post.setMethod("POST");
        assertThrows(AccessDeniedException.class, () -> g.requireProject(1001, post));
        when(jdbc.queryForList(contains("owner_id FROM project"), eq(Long.class), eq(1002L)))
            .thenReturn(java.util.Arrays.asList((Long) null));
        assertThrows(AccessDeniedException.class, () -> g.requireProject(1002, authed(8)));
    }

    @Test
    void foreignRunStoryboardShotAnchorRejected() {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        when(jdbc.queryForList(contains("p.owner_id FROM wf_run"), eq(Long.class), eq("R-X"))).thenReturn(List.of(7L));
        when(jdbc.queryForList(contains("p.owner_id FROM storyboard"), eq(Long.class), eq(5L))).thenReturn(List.of(7L));
        when(jdbc.queryForList(contains("p.owner_id FROM shot_spec"), eq(Long.class), eq(9L))).thenReturn(List.of(7L));
        when(jdbc.queryForList(contains("p.owner_id FROM asset_anchor"), eq(Long.class), eq(3L))).thenReturn(List.of(7L));
        AccessGuard g = new AccessGuard(jdbc);
        MockHttpServletRequest other = authed(8);
        assertThrows(IllegalArgumentException.class, () -> g.requireRun("R-X", other));
        assertThrows(IllegalArgumentException.class, () -> g.requireStoryboard(5, other));
        assertThrows(IllegalArgumentException.class, () -> g.requireShot(9, other));
        assertThrows(IllegalArgumentException.class, () -> g.requireAnchor(3, other));
        assertDoesNotThrow(() -> g.requireRun("R-X", authed(7)));
    }

    @Test
    void adminRoleRequiredWhenEnabled() {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        when(jdbc.queryForList(contains("role FROM app_user"), eq(String.class), eq(8L))).thenReturn(List.of("USER"));
        when(jdbc.queryForList(contains("role FROM app_user"), eq(String.class), eq(7L))).thenReturn(List.of("ADMIN"));
        AccessGuard g = new AccessGuard(jdbc);
        assertThrows(IllegalArgumentException.class, () -> g.requireAdmin(authed(8)));
        assertDoesNotThrow(() -> g.requireAdmin(authed(7)));
    }
}
