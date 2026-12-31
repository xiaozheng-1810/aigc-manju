package com.huanmu.control.api;

import jakarta.servlet.FilterChain;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

/**
 * P2 多用户权限（可选认证）：默认关闭时不拦截；
 * 开启后缺 key → 401；无效 key → 401；有效 key → 放行并注入 userId。
 */
class AuthFilterTest {

    private AuthFilter filter(JdbcTemplate jdbc) {
        // 通过反射式构造：bootstrap 会先查 app_user；默认 mock 返回 0 行
        when(jdbc.queryForObject(anyString(), eq(Integer.class))).thenReturn(0);
        return new AuthFilter(jdbc);
    }

    @Test
    void disabledByDefaultDoesNotFilterApi() {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        AuthFilter f = filter(jdbc);
        assertFalse(AuthFilter.enabled(), "默认应关闭认证（未设 HUANMU_AUTH_ENABLED）");
        MockHttpServletRequest req = new MockHttpServletRequest("GET", "/api/runs");
        // shouldNotFilter 是 protected；用过滤器行为验证：关闭时即使无 key 也不写 401
        MockHttpServletResponse resp = new MockHttpServletResponse();
        try {
            f.doFilter(req, resp, mock(FilterChain.class));
        } catch (Exception ignored) {
        }
        assertNotEquals(401, resp.getStatus());
        verify(jdbc, atLeast(0)).queryForObject(anyString(), eq(Integer.class));
    }

    @Test
    void missingKeyRejectedWhenFilterActive() throws Exception {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        AuthFilter f = filter(jdbc);
        // 直接调用 doFilterInternal（不依赖于环境变量开关）
        MockHttpServletRequest req = new MockHttpServletRequest("GET", "/api/runs");
        MockHttpServletResponse resp = new MockHttpServletResponse();
        FilterChain chain = mock(FilterChain.class);
        f.doFilterInternal(req, resp, chain);
        assertEquals(401, resp.getStatus());
        verifyNoInteractions(chain);
    }

    @Test
    void invalidKeyRejected() throws Exception {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        when(jdbc.queryForList(contains("app_user"), eq(Long.class), eq("bad-key"))).thenReturn(List.of());
        AuthFilter f = filter(jdbc);
        MockHttpServletRequest req = new MockHttpServletRequest("GET", "/api/runs");
        req.addHeader("X-API-Key", "bad-key");
        MockHttpServletResponse resp = new MockHttpServletResponse();
        FilterChain chain = mock(FilterChain.class);
        f.doFilterInternal(req, resp, chain);
        assertEquals(401, resp.getStatus());
        verifyNoInteractions(chain);
    }

    @Test
    void validKeyPassesAndInjectsUser() throws Exception {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        when(jdbc.queryForObject(anyString(), eq(Integer.class))).thenReturn(1);
        when(jdbc.queryForList(contains("app_user"), eq(Long.class), eq("good-key"))).thenReturn(List.of(7L));
        AuthFilter f = filter(jdbc);
        MockHttpServletRequest req = new MockHttpServletRequest("GET", "/api/runs");
        req.addHeader("Authorization", "Bearer good-key");
        MockHttpServletResponse resp = new MockHttpServletResponse();
        FilterChain chain = mock(FilterChain.class);
        f.doFilterInternal(req, resp, chain);
        verify(chain).doFilter(req, resp);
        assertEquals(7L, AuthFilter.currentUserId(req));
    }
}
