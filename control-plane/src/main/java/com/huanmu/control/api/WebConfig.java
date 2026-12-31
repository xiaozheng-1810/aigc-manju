package com.huanmu.control.api;

import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

import java.util.Map;

@Configuration
public class WebConfig implements WebMvcConfigurer {

    private final RowAccessInterceptor rowAccess;

    public WebConfig(RowAccessInterceptor rowAccess) {
        this.rowAccess = rowAccess;
    }

    /** P2：认证开启时按路径资源编号做项目归属校验；关闭时拦截器内部直接放行。 */
    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(rowAccess).addPathPatterns("/api/**");
    }

    /** 本机联调：原型跑在 5173 / file://，开发期放开跨域。 */
    @Override
    public void addCorsMappings(CorsRegistry registry) {
        if (AuthFilter.enabled()) return;
        registry.addMapping("/api/**").allowedOriginPatterns("*")
            .allowedMethods("GET", "POST", "PUT", "DELETE", "OPTIONS").allowedHeaders("*");
    }

    @RestControllerAdvice
    static class Errors {
        /** P2：越权/权限不足 → 403（须排在 IllegalArgumentException 之前，按最具体异常匹配）。 */
        @ExceptionHandler(AccessDeniedException.class)
        @ResponseStatus(HttpStatus.FORBIDDEN)
        Map<String, Object> forbidden(AccessDeniedException e) {
            return ApiResponse.error(403, e.getMessage());
        }

        @ExceptionHandler(IllegalArgumentException.class)
        @ResponseStatus(HttpStatus.BAD_REQUEST)
        Map<String, Object> badRequest(IllegalArgumentException e) {
            return ApiResponse.error(400, e.getMessage());
        }

        @ExceptionHandler(IllegalStateException.class)
        @ResponseStatus(HttpStatus.CONFLICT)
        Map<String, Object> conflict(IllegalStateException e) {
            return ApiResponse.error(409, e.getMessage());
        }
    }
}
